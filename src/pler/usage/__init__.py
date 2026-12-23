"""pler report: what your AI coding agents used, read from their own local logs.

No model call is made and nothing leaves the computer. Claude Code (~/.claude/projects,
~/.config/claude/projects or CLAUDE_CONFIG_DIR) and Codex (~/.codex/sessions and archived_sessions, or
CODEX_HOME) are read. Only numbers and metadata are kept; see records.py.
"""
import argparse
import heapq
from datetime import datetime, timedelta, timezone
import json
import os
import sys
import threading
import time

from . import claude_code, codex, records, unzstd, xxh64, zstd, accounting, reconcile, edit_paths, period_usage, checks
from ..i18n import LANGUAGES, big, count, decimal, language, moment, say, window
from ..paths import network
from ..runtime import ScanCancelled
from ..statusline import samples as claude_quota
from .cache import FileCache, version
from .forecast import outlook
from .quota_scope import source_groups
from . import input_limits, cache as cache_rules
from .insights import insights
from .projects import assign, label, labels
from .pricing import PRICES_AS_OF
from . import plans as plan_rules
from .records import total
from .reedit import analyze as subsequent_edits, insight as edit_insight
from .summary import summarize
from ..reporting import provenance,quality

AGENTS = {'claude-code': 'Claude Code', 'codex': 'Codex'}


# The readers now merge and store logs differently, but take the same rows from them: what 0.9.32 to 0.9.35 stored
# (LF sources, as in the released packages) stays current. Each key is the exact fingerprint of the sources, so
# any further reader edit is a miss until its rows were compared too.
_COMPATIBLE_PROJECTIONS = {
    'b46ee00d93997464': '35a98963784ab403',  # Claude Code
    'fc8f2d81beb387c2': 'f4b0bf9c6a7883aa',  # Codex
}


class Finished:
    """What a Rescan keeps of its last finished scan for the next one."""
    def __init__(self, scope, whole, archive, caches, merges, samples):
        self.scope, self.whole = scope, whole     # reader versions and folders; when everything was last read
        self.archive, self.caches = archive, caches
        self.merges, self.samples = merges, samples


class Rescan:
    """scan() for a long-running page. A refresh whose inputs are all unchanged returns the previous sessions
    instead of merging every log again: the same found log files (path, size, modification time, file
    identity), the same discovery issues and reader versions, and Roodof's own cache, archive and retention files
    as the previous scan left them. A result is reused for at most MAX_AGE seconds.

    After any other change only the logs that belong together with a changed one are read (incremental.py);
    everything is read again after WHOLE_AGE seconds, when the readers, the folders or the retention choice changed,
    and after a scan that failed. What the scans store is written at most every `delay` seconds; flush() writes the
    rest. Until then it only repeats logs that are still in place (Archive.finish)."""
    MAX_AGE = 3600
    ERROR_MAX_AGE = 5
    WHOLE_AGE = 86400

    def __init__(self, delay=0):
        self.kept = None
        self.last = None
        self.delay, self.saved_at = delay, None
        self._retry = False
        self._lock = threading.RLock()
        self._watched = ()
        self._older = ()
        self._cursor = 0
        self._directories = ()

    @staticmethod
    def _signature(path):
        try:
            info = os.stat(path, follow_symlinks=False)
            return info.st_size, info.st_mtime_ns, info.st_ino
        except OSError:
            return None

    def recent_changes(self):
        """Bounded hint only. The normal scan remains authoritative for discovery."""
        if any(self._signature(path) != saved for path, saved in self._watched):
            return True
        # A long-running agent can resume an older conversation. Check a
        # rotating batch as well as the hot set, without walking all sources.
        start = self._cursor
        if self._older:
            batch = self._older[start:start+32]
            self._cursor = (start + len(batch)) % len(self._older)
            if any(self._signature(path) != saved for path, saved in batch):
                return True
        for path, stamp in self._directories:
            current = self._signature(path)
            if (current[1] if current else None) != stamp:
                return True
        return False

    def __call__(self):
        with self._lock:
            try:
                return scan(memo=self)
            except ScanCancelled:
                raise  # only a finished scan replaces what is kept
            except BaseException:
                if self.last is not None: self.last.merges = {}
                raise

    def wait(self):
        """Seconds until the next scan or flush should write."""
        passed = self.delay if self.saved_at is None else time.monotonic() - self.saved_at
        return self.delay - passed if 0 <= passed < self.delay else 0

    def merges(self, scope, archive):
        """The parts of the last merge that this scan may build on."""
        last = self.last
        if (last is None or last.scope != scope or last.archive.scan_generation != archive.scan_generation
                or last.archive.enabled != archive.enabled or not 0 <= time.monotonic() - last.whole < self.WHOLE_AGE):
            return {}
        return last.merges

    def unsaved(self):
        with self._lock:
            last = self.last
            return last is not None and (bool(last.archive.unsaved())
                                         or any(cached.unsaved() for cached in last.caches.values()))

    def flush(self, timeout=-1):
        """Write what earlier scans left in memory, unless a scan is still running after `timeout` seconds.
        Returns whether anything was left to write."""
        if not self._lock.acquire(timeout=timeout): return False
        try:
            if not self.unsaved(): return False
            untouched = self.kept is not None and self.kept[1] == self.own_files()
            for cached in self.last.caches.values(): cached.save()
            if self.last.archive.finish()['stale_snapshot']: self.last = None
            self.saved_at = time.monotonic()
            if untouched: self.kept = (self.kept[0], self.own_files(), *self.kept[2:])
            return True
        finally: self._lock.release()

    @staticmethod
    def own_files():
        from . import archive, preferences, identities, sources
        from ..paths import cache_file
        names = ('claude.json', 'codex.json', archive.FILENAME, archive.LEGACY, archive.GENERATION, preferences.FILENAME,
                 identities.FILENAME, sources.FILENAME)
        signatures = []
        for name in names:
            path = cache_file(name)
            try:
                info = os.stat(str(path)) if path is not None else None
                signatures.append(None if info is None else (info.st_size, info.st_mtime_ns, info.st_ino))
            except OSError:
                signatures.append(None)
        return signatures

    @staticmethod
    def inputs(files, skipped, keys):
        found = []
        for path in files:
            input_limits.checkpoint()
            try:
                info = os.stat(str(path))
                found.append((str(path), info.st_size, info.st_mtime_ns, info.st_ino))
            except OSError as error:
                found.append((str(path), type(error).__name__))
        return keys, found, [(str(path), reason) for path, reason in skipped]

    def reuse(self, inputs):
        kept = self.kept
        if kept is None or kept[0] != inputs:
            return None
        maximum=self.ERROR_MAX_AGE if self._retry else self.MAX_AGE
        if not 0 <= time.monotonic() - kept[2] < maximum:
            return None
        return kept[3:] if kept[1] == self.own_files() else None

    def keep(self, inputs, sessions, details, retry=False):
        """`retry`: reading again may give more although no input changes, so the result is soon out of date."""
        self._retry = retry or bool((details.get('archive') or {}).get('errors'))
        self.kept = (inputs, self.own_files(), time.monotonic(), sessions, details)

    def _watch_recent(self, inputs, *manifests, statusline=True):
        # Never wake WSL or probe UNC roots on the fast timer. Keep the original
        # pre-read signatures so an append during a slow scan isn't missed.
        local = [row for row in inputs[1] if len(row) == 4 and not network(row[0])]
        recent = heapq.nlargest(32, local, key=lambda row: row[2])
        watched = {row[0]: row[1:] for row in recent}
        directories = {}
        candidates = {os.path.dirname(path) for path in watched}
        for manifest in manifests:
            directories.update(manifest.local_roots)
            for _, path in manifest.recent_dirs:
                # The next day/month is created beside the previous one. Its
                # parent may no longer be among the 16 newest directories.
                for _ in range(3):
                    if not path or path in manifest.local_roots:
                        break
                    candidates.add(path)
                    path = os.path.dirname(path)
        # On Windows the parent's directory listing may hold an older child
        # timestamp. Use it for ranking only, never as the polling baseline.
        for parent in candidates:
            if parent and parent not in directories:
                info = self._signature(parent)
                directories[parent] = info[1] if info else None
        self._older = tuple((row[0], row[1:]) for row in local if row[0] not in watched)
        if self._cursor >= len(self._older):
            self._cursor = 0
        if statusline:
            from ..paths import cache_file
            from ..statusline import FILE
            journal = cache_file(FILE)
            if journal is not None:
                watched[str(journal)] = self._signature(journal)
        self._watched = tuple(watched.items())
        self._directories = tuple(directories.items())


def _read_changed(memo, scope, inputs, claude_files, codex_files, archive, caches, access, skipped, remember_identity):
    """Like reading every log, for a page that has read them before: (sessions, identity samples taken before and
    after the read, the two parts)."""
    from . import identities, incremental
    stamps = {row[0]: row[1:] for row in inputs[1] if len(row) == 4}
    merges, places = memo.merges(scope, archive), incremental.Places()
    parts = [incremental.Part(agent, files, stamps, archive, caches.get(agent), places, merges.get(agent))
             for agent, files in (('codex', codex_files), ('claude-code', claude_files))]
    known = memo.last.samples if merges else {}
    def samples():
        """A log that is not read again is still the file object of its last read."""
        if not remember_identity: return {}
        unread = {str(path) for part in parts for path in part.unread}
        paths = [path for path in (*claude_files, *codex_files) if str(path) in unread or str(path) not in known]
        found = {name: value for name, value in known.items() if name in stamps and name not in unread}
        found.update(identities.sample(paths))
        return found
    before = samples()  # also of a log that joins during the read: it was still unchanged when the scan began
    def rollouts(live, stored, witness):
        return codex.read(live, caches.get('codex'), access, archive, replay=stored, witness=witness, places=places)
    def transcripts(live, stored, witness):
        issues = []
        return claude_code.read(live, issues, cache=caches.get('claude-code'), access=access, archive=archive,
                                replay=stored, witness=witness), issues
    codex_sessions, issues = parts[0].read(rollouts)
    claude_sessions, more = parts[1].read(transcripts)
    for path, reason in (*issues, *more): records.note_file_issue(skipped, path, reason)
    return claude_sessions + codex_sessions, before, samples(), parts


@input_limits.scoped
def scan(claude_folders=None, codex_folders=None, retain=False, memo=None):
    """Sessions from the agents' log folders. Both readers' metadata extracts are cached (cache.py), so
    unchanged logs are not decompressed and parsed again; explicitly given folders are always read. With the
    default folders, the Claude Code quota samples of Roodof's status line come along in sources['claude_quota'].
    Metadata of default (or environment-selected) folders is kept in Roodof's archive after a source disappears;
    explicitly given folders only with `retain`. `memo` (a Rescan) returns its previous result while every
    input is unchanged."""
    observed_at=datetime.now(timezone.utc).isoformat()
    skipped=[]
    access=claude_code.discovery.WslRoots()
    from . import archive as archive_rules
    from .discovery import Manifest
    claude_manifest,codex_manifest=Manifest(track_changes=memo is not None),Manifest(track_changes=memo is not None)
    from .sources import Store as SourceStore
    from ..paths import cache_folder
    # An explicitly disabled/unsafe cache cannot supply preferences. Keep the existing
    # cache-free reader usable, without probing or silently rerouting that location.
    extra = SourceStore().read() if (claude_folders is None or codex_folders is None) and cache_folder() is not None else []
    claude_files = claude_code.files(claude_folders,skipped,access,claude_manifest,
                                   extra=[r['path'] for r in extra if r['agent']=='claude-code'])
    codex_files = codex.files(codex_folders,skipped,access,codex_manifest,
                             extra=[r['path'] for r in extra if r['agent']=='codex'])
    codex_key=version(codex,records,zstd,unzstd,xxh64,accounting,reconcile,edit_paths,period_usage,archive_rules,input_limits,checks,cache_rules)
    claude_key=version(claude_code,records,accounting,edit_paths,period_usage,archive_rules,input_limits,checks,cache_rules)
    codex_key = _COMPATIBLE_PROJECTIONS.get(codex_key, codex_key)
    claude_key = _COMPATIBLE_PROJECTIONS.get(claude_key, claude_key)
    if memo is not None:
        inputs=memo.inputs([*claude_files,*codex_files],skipped,
                           (codex_key,claude_key,claude_folders,codex_folders,retain,len(claude_files)))
        # Capture before parsing so new logs arriving mid-scan trigger another
        # check. Refresh directory timestamps even on a memo hit, not its TTL.
        memo._watch_recent(inputs,claude_manifest,codex_manifest,statusline=claude_folders is None)
        reused=memo.reuse(inputs)
        if reused is not None:
            sessions,details=reused
            return sessions,dict(details,skipped=list(details.get('skipped',())),observed_at=observed_at,
                                 claude_quota=claude_quota() if claude_folders is None else [])
    from . import identities
    remember_identity = retain or claude_folders is None or codex_folders is None
    identity_before = identities.sample([*claude_files, *codex_files]) if remember_identity and memo is None else {}
    last = memo.last if memo is not None else None
    archive=archive_rules.Archive(enabled=retain or claude_folders is None or codex_folders is None,previous=last and last.archive)
    caches = {agent: FileCache(name, key, last and last.caches.get(agent)) for agent, name, key, folders in
              (('codex', 'codex', codex_key, codex_folders), ('claude-code', 'claude', claude_key, claude_folders)) if folders is None}
    codex_cache, claude_cache = caches.get('codex'), caches.get('claude-code')
    # Both before either is read: what the archive can keep depends on every log that is still in place.
    archive.prepare('codex',codex_files,codex_manifest,codex_key,codex_cache,persistent=retain or codex_folders is None)
    archive.prepare('claude-code',claude_files,claude_manifest,claude_key,claude_cache,persistent=retain or claude_folders is None)
    if memo is None:
        codex_sessions, codex_skipped = codex.read(codex_files, codex_cache,access,archive)
        skipped.extend(codex_skipped)
        sessions = claude_code.read(claude_files, skipped, cache=claude_cache,access=access,archive=archive) + codex_sessions
    else:
        scope = codex_key, claude_key, claude_folders, codex_folders, retain
        sessions, identity_before, identity_after, parts = _read_changed(
            memo, scope, inputs, claude_files, codex_files, archive, caches, access, skipped, remember_identity)
    assign(sessions)
    write = memo is None or not memo.wait()
    for cached in caches.values(): cached.save(archive.scan_generation, write)
    quota_groups=source_groups(claude_manifest,codex_manifest,
        [*claude_files,*(path for agent,path in archive.used if agent=='claude-code')],
        [*codex_files,*(path for agent,path in archive.used if agent=='codex')])
    details=dict(claude_files=len(claude_files), codex_files=len(codex_files), skipped=skipped,archive=archive.finish(write),observed_at=observed_at,
                 claude_quota=claude_quota() if claude_folders is None else [],quota_source_groups=quota_groups)
    if (details['archive'] or {}).get('stale_snapshot'):
        if memo is not None: memo.last = None
        return sessions,details
    if remember_identity:
        details['identity'] = identities.bind(sessions, identity_before,
            identities.sample([*claude_files, *codex_files]) if memo is None else identity_after)
    if memo is not None:
        now = time.monotonic()
        partial = any(part.kept for part in parts)
        memo.last = Finished(scope, last.whole if partial else now, archive, caches,
                             {part.agent: part.merge for part in parts} if all(part.merge for part in parts) else {}, identity_after)
        if write: memo.saved_at = now
        memo.keep(inputs,sessions,dict(details,skipped=list(skipped)),any(part.unsettled for part in parts))
    return sessions,details


def _local(iso, lang):
    return moment(datetime.fromisoformat(iso), lang)


def _usd(value, lang):
    text = '{:,.2f}'.format(value)
    return text.replace(',', ' ').replace('.', ',').replace(' ', '.') if lang == 'tr' else text


def _plan_lines(rows, lang):
    """The plan check (plans.advise rows) as terminal lines."""
    lines = [say(lang, 'report.plans', date=plan_rules.PRICES_AS_OF)]
    for row in rows:
        if row['plan'] == 'api':
            plan = say(lang, 'report.plan_api_key')
        elif row['plan']:
            name = row['plan'].capitalize()
            plan = say(lang, 'report.plan_named', name=name, price=row['price_usd']) if row['price_usd'] else name
        else:
            plan = say(lang, 'report.plan_unchosen' if row['agent'] == 'claude-code' else 'report.plan_unlogged')
        amount='$'+_usd(row['api_usd'],lang) if row['api_priced_share'] else say(lang,'unknown')
        lines.append(say(lang, 'report.plan_row', agent=AGENTS[row['agent']], plan=plan, amount=amount,
                         partial=say(lang, 'report.plan_partial') if row['usage_partial'] else ''))
        meter = {value['window_minutes']: value for value in row['meter']}
        five, week = meter.get(plan_rules.FIVE_HOURS), meter.get(plan_rules.WEEK)
        if five or week:
            lines.append(say(lang, 'report.plan_meter', five=five['full'] if five else 0, five_total=five['periods'] if five else 0,
                             week=week['full'] if week else 0, week_total=week['periods'] if week else 0))
        lower = row.get('lower_plan_comparison')
        for reason in row.get('limitations',()):
            key='report.plan_limit_'+reason
            lines.append(say(lang,key))
        for finding in row['findings']:
            if finding in ('lower_observed', 'lower_weekly_observed'):
                lines.append(say(lang, 'report.' + finding, peak=_pct(lower['peak'] / 100, lang), share=_pct(lower['share'], lang),
                                 current=lower['assumed_plan'].capitalize(),smaller=lower['plan'].capitalize(),smaller_price=lower['usd']))
            elif finding == 'api_below_list_price':
                lines.append(say(lang, 'report.api_below_list_price', usd=_usd(row['api_usd'], lang), price=row['price_usd']))
            elif finding == 'no_meter' and row['agent']=='codex':
                lines.append(say(lang,'report.no_meter_codex'))
            elif finding != 'limits_reached':
                lines.append(say(lang, 'report.' + finding))
    if rows and rows[0].get('since') and rows[0].get('until'):
        lines.append(say(lang,'report.plan_range',since=rows[0]['since'],until=rows[0]['until']))
    lines.append(say(lang,'report.plan_payment_unknown'))
    return lines


def _pct(share, lang):
    if share is None:
        return '—'
    return ('%%%d' if lang == 'tr' else '%d%%') % round(share * 100)


def render(summary, sources, notes=(), windows=(), lang='en'):
    """The terminal summary, in the given language (i18n.py)."""
    lines, n = [], lambda value: big(value, lang)
    project = lambda path: sources.get('_project_names',{}).get(path) or label(path, lang=lang) or say(lang, 'unknown_project')
    lines.append((say(lang, 'report.period', sources['days']) if sources.get('days') else say(lang, 'report.all'))
                 + say(lang, 'report.header'))
    if sources.get('days'):
        lines.append(say(lang, 'scope'))
    totals = summary['totals']
    lines.append('')
    lines.append(say(lang, 'report.total', tokens=n(totals['total_tokens']), sessions=count(lang, totals['sessions'], 'session'),
                     calls=count(lang, totals['calls'], 'model_call', n(totals['calls'])),
                     prompts=count(lang, totals['prompts'], 'request', n(totals['prompts']))))
    if totals['total_tokens']:
        cached = totals['tokens']['cache_read']
        lines.append(say(lang, 'report.cache', share=_pct(cached / totals['total_tokens'], lang), tokens=n(totals['total_tokens'] - cached)))
    for agent, row in summary['agents'].items():
        lines.append(say(lang, 'report.agent', agent=AGENTS.get(agent, agent), tokens=n(row['total_tokens']),
                         sessions=count(lang, row['sessions'], 'session'), share=_pct(row['cache_read_share'], lang),
                         errors=count(lang, row['errors'], 'error'), aborted=count(lang, row['aborted'], 'interrupted')))
    totals = summary['totals']
    if totals.get('api_priced_tokens'):
        usd = '{:,.2f}'.format(totals['api_usd'])
        lines.append(say(lang, 'report.api', date=PRICES_AS_OF, share=_pct(totals['api_priced_share'], lang),
                         usd=usd.replace(',', ' ').replace('.', ',').replace(' ', '.') if lang == 'tr' else usd))
    judged=sources.get('_verdicts')
    if judged and (judged['useful']['sessions'] or judged['wasted']['sessions']):
        lines.append(say(lang,'report.verdicts',useful=count(lang,judged['useful']['sessions'],'session'),
                         useful_tokens=n(judged['useful']['total_tokens']),wasted=count(lang,judged['wasted']['sessions'],'session'),
                         wasted_tokens=n(judged['wasted']['total_tokens']),none=count(lang,judged['none']['sessions'],'session')))
    if sources.get('_plans'):
        lines.extend(_plan_lines(sources['_plans'], lang))
    dated=sources.get('_dated_usage')
    if dated is not None and dated['retained_usage_fully_dated']:  # same rule as the page
        lines.append(say(lang,'report.dated_usage',tokens=n(dated['total_tokens']),calls=dated['response_calls'],
                         eligible=dated['eligible_sessions'],selected=dated['selected_sessions'],unallocated=dated['unallocated_sessions']))
        lines.append(say(lang,'report.dated_limit'))
    if notes:
        lines.append('')
        lines.append(say(lang, 'report.notes'))
        for note in notes:
            lines.append('  • %s — %s' % (note['title'], note['detail']))
    if summary['models']:
        lines.append('')
        lines.append(say(lang, 'report.models'))
        for row in summary['models'][:6]:
            lines.append(say(lang, 'report.model', agent=AGENTS.get(row['agent'], row['agent']), model=row['model'],
                             tokens=n(row['total_tokens']), calls=count(lang, row['calls'], 'call', n(row['calls']))))
    if summary['projects']:
        lines.append('')
        lines.append(say(lang, 'report.projects'))
        for row in summary['projects'][:5]:
            lines.append(say(lang, 'report.project', tokens=n(row['total_tokens']), sessions=count(lang, row['sessions'], 'session'),
                             project=project(row['project'])))
    if summary['largest_sessions']:
        lines.append('')
        lines.append(say(lang, 'report.largest'))
        for row in summary['largest_sessions']:
            burn = row['quota_burn_percent']
            used = ', '.join(say(lang, 'report.burn_item', window=window(w, lang), times=decimal(v / 100, lang, 2))
                             for w, v in sorted(burn.items()) if v) if burn else ''
            lines.append(say(lang, 'report.session', tokens=n(row['total_tokens']), agent=AGENTS.get(row['agent'], row['agent']),
                             date=_local(row['started'], lang)[:10] if row['started'] else '?', project=project(row['project'])))
            if used:
                lines.append(say(lang, 'report.burn') + used)
    quota = summary['quota']
    if quota['latest']:
        lines.append('')
        lines.append(say(lang, 'report.codex_quota', plan=say(lang, 'report.plan', quota['plan']) if quota['plan'] else '',
                         at=_local(quota['latest'][-1]['at'], lang)))
        for row in quota['latest']:
            current = next((item for item in windows if item.get('agent') == 'codex'
                            and item['window_minutes'] == row['window_minutes']), None)
            state = current['state'] if current else row.get('state')
            if state=='ambiguous':
                reason=(current or row).get('reason')
                lines.append(say(lang,'report.quota_scope' if reason=='multiple_source_groups' else 'report.quota_ambiguous',window=window(row['window_minutes'],lang)))
                continue
            key = 'report.reset' if state == 'reset' else 'report.stale' if state == 'stale' else 'report.quota_line'
            lines.append(say(lang, key, window=window(row['window_minutes'], lang), used=decimal(row['used_percent'], lang)))
        changed = next((item['plan_changed_at'] for item in windows if item.get('agent') == 'codex' and item.get('plan_changed_at')), None)
        if changed:
            lines.append(say(lang, 'report.quota_plan_changed', at=_local(changed, lang)))
    claude = [row for row in windows if row.get('agent') == 'claude-code']
    if claude:
        lines.append('')
        lines.append(say(lang, 'report.claude_quota', at=_local(max(row['at'] for row in claude), lang)))
        for row in claude:
            if row['state']=='ambiguous':
                lines.append(say(lang,'report.quota_scope' if row.get('reason')=='multiple_source_groups' else 'report.quota_ambiguous',window=window(row['window_minutes'],lang)))
                continue
            key = 'report.reset' if row['state'] == 'reset' else 'report.stale' if row['state'] == 'stale' else 'report.quota_line'
            lines.append(say(lang, key, window=window(row['window_minutes'], lang), used=decimal(row['used_percent'], lang)))
    rejected = summary['claude_limit_events'].get('rejected')
    if rejected:
        lines.append(say(lang, 'report.limit_hits', count(lang, rejected, 'time')))
    if not claude and 'claude-code' in summary['agents']:
        from ..statusline import setup_command
        lines.append(say(lang, 'report.statusline_hint', command=(setup_command() or dict(command='pler statusline --install'))['command']))
    lines.append('')
    lines.append(say(lang, 'report.read', claude=count(lang, sources['claude_files'], 'claude_file'),
                     codex=count(lang, sources['codex_files'], 'codex_file')))
    archive=sources.get('archive')
    if archive is not None:
        archived=sum(row.get('source_state','live')!='live' for row in summary.get('largest_sessions',()))
        # Counts are already scoped by scan roots; the report period still selects whole sessions.
        if archive.get('archive_files'): lines.append(say(lang,'archive.coverage',n=archive['archive_files']))
        elif not archive.get('enabled'):
            lines.append(say(lang,'archive.retention_off' if archive.get('available') and not archive.get('retention_enabled') else 'archive.disabled'))
    if sources['skipped']:
        lines.append(say(lang, 'report.unreadable', count=count(lang, len(sources['skipped']), 'log_file'),
                         reasons=', '.join(sorted({reason for _, reason in sources['skipped']}))))
    return '\n'.join(lines) + '\n'


def main(argv=None):
    parser = argparse.ArgumentParser(prog='pler report', description=__doc__.split('\n')[0])
    parser.add_argument('--days', type=int, default=30, help='Last N days (0 = everything); default 30')
    parser.add_argument('--json', action='store_true', help='Structured output')
    parser.add_argument('--sessions', action='store_true', help='With --json: include one row per session')
    parser.add_argument('--claude-dir', action='append', help='Claude Code projects folder (repeatable)')
    parser.add_argument('--codex-dir', action='append', help='Codex sessions folder (repeatable)')
    parser.add_argument('--lang', choices=LANGUAGES, help='en or tr; default: PLER_LANG, else the system language')
    args = parser.parse_args(argv)
    if args.days < 0:
        parser.error('--days must be 0 or more')
    # A folder named on the command line is a one-off selection: read it, never keep it for a year.
    sessions, sources = scan(args.claude_dir, args.codex_dir)
    now = datetime.now(timezone.utc)
    since = now - timedelta(days=args.days) if args.days else None
    summary = summarize(sessions, since)
    rows = [s for s in sessions if since is None or (s.ended and s.ended >= since)]
    windows = outlook(sessions, now, sources['claude_quota'],sources.get('quota_source_groups'))
    for row in summary['quota']['latest']:
        current=next((value for value in windows if value['agent']=='codex' and value['window_minutes']==row['window_minutes']),None)
        row['state']=current['state'] if current else 'historical'
        mixed=(sources.get('quota_source_groups') or {}).get('codex',0)>1
        if current and current['state']=='ambiguous' or mixed:
            row.update(used_percent=None,state='ambiguous',reason=current.get('reason') if current else 'multiple_source_groups')
    lang = args.lang or language()
    trust=quality(rows,sources,lang)
    notes = insights(rows, windows, since, lang=lang,usage_complete=trust['tokens_complete'] and trust['attribution_complete'])
    reedit = subsequent_edits(sessions, rows, records.timestamp(sources.get('observed_at')) or now)
    notes += edit_insight(reedit, lang)
    from .insights import tests as test_insight
    from .checks import summary as check_summary
    notes += test_insight(rows, lang)
    observed=records.timestamp(sources.get('observed_at')) or now
    dated=period_usage.analyze(sessions,observed-timedelta(days=args.days) if args.days else None,observed)
    sources['_dated_usage']=dated
    sources['days'] = args.days
    project_names=labels([s.project for s in sessions],lang=lang)
    sources['_project_names']=project_names
    from .verdicts import Folder, session_code, summary as verdict_summary
    try: saved=Folder().read()
    except (OSError,ValueError,TypeError,UnicodeError): saved=None
    sources['_verdicts']=verdict_summary([dict(id=session_code(s),total_tokens=records.total(s.tokens),api_usd=s.api_usd)
                                          for s in rows],saved or {})
    try: claude_plan=plan_rules.Choice().read()
    except (OSError,ValueError,TypeError,UnicodeError): claude_plan=None
    # A plan is the account's: every session, whatever --days selects.
    sources['_plans']=plan_rules.advise(sessions,sources['claude_quota'],observed,claude_plan,sources.get('quota_source_groups'),sources=sources)
    if hasattr(sys.stdout, 'reconfigure'):
        # JSON is UTF-8 by definition; a redirected Windows console would otherwise use the ANSI code page.
        sys.stdout.reconfigure(encoding='utf-8')
    if args.json:
        # The terminal and page share one allowlist for session metadata.
        from ..dashboard import session_view
        summary.pop('reported_cost_usd', None)  # a partial agent process figure is not a bill or a usage estimate
        summary.pop('days', None)  # whole-session totals are not a daily spending series
        summary['period']['mode'] = 'active_sessions_full_totals'
        for row in summary['projects']:
            raw=None if row['project']=='unknown' else row['project']
            row['project']=project_names.get(raw,label(raw,lang=lang) or say(lang,'unknown_project'))
        for row in summary['largest_sessions']:
            row['project']=project_names.get(row['project'],label(row['project'],lang=lang) or say(lang,'unknown_project'))
        value = dict(summary,**provenance(archived=any(s.source_state!='live' for s in rows)),quality=trust,generated_at=now.isoformat(),api_prices=dict(as_of=PRICES_AS_OF,tier='standard'),outlook=windows,insights=notes,reedit=reedit,dated_usage=dated,
                     verdicts=dict(sources['_verdicts'],readable=saved is not None),checks=check_summary(rows),
                     plans=dict(rows=sources['_plans'],prices_as_of=plan_rules.PRICES_AS_OF),
                     sources=dict(claude_files=sources['claude_files'],codex_files=sources['codex_files'],days=args.days,
                                  skipped=[dict(reason=r) for _, r in sources['skipped']],claude_quota=len(sources['claude_quota']),
                                  archive={key:value for key,value in sources.get('archive',{}).items() if key!='clear_generation'}))
        if args.sessions:
            value['sessions'] = [session_view(s,lang,project_names=project_names,verdicts=saved) for s in rows]
        print(json.dumps(value, ensure_ascii=False, indent=2))
    else:
        sys.stdout.write(render(summary, sources, notes, windows, lang))
        if trust['issues']:
            sys.stdout.write(say(lang,'quality.header')+'\n'+'\n'.join('  '+item['detail'] for item in trust['issues'])+'\n')
