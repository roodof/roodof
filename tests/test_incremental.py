"""A refresh that reads only what changed gives exactly what reading everything gives.

Invented logs only, in temporary folders. Two histories of the same folders are kept side by side, each with its own
cache: one page that refreshes, and a plain scan() that reads every log. Random steps change the logs the way agents,
users and other Roodof versions do; after each step both must agree on everything, private evidence and order included.
"""
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import random
import shutil
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from pler import paths
from pler.dashboard import UsageDashboard
from pler.runtime import ScanCancelled
from pler.usage import (Rescan, archive, claude_code, codex, discovery, identities, input_limits, projects, scan,
                        session_titles)
from pler.usage.records import total
from pler.usage.verdicts import session_code
from test_logs import USAGE, claude_reply, codex_rows, write_jsonl

START = datetime(2026, 10, 20, 9, tzinfo=timezone.utc)


def quick(original=paths.local_path):
    """These temporary folders hold no links. Looking at every folder above every log, in both histories and at
    every step, would take most of the time here; once per folder is enough."""
    checked = {}
    def local(value):
        path = Path(os.path.abspath(value))
        if path.parent not in checked:
            checked[path.parent] = original(path.parent) is not None
        return path if checked[path.parent] else original(value)
    return local


def plain(value):
    """Order-preserving form of everything a session holds."""
    if isinstance(value, dict):
        return [(plain(key), plain(item)) for key, item in value.items()]
    if isinstance(value, (set, frozenset)):
        return ['set', *sorted(map(repr, value))]
    if isinstance(value, (list, tuple)):
        return [plain(item) for item in value]
    return repr(value)


def described(result, full=False, repeated=False):
    """`full`: the archive has no room for everything. Which logs that are still in place it has a copy of then
    depends on the order of the reads; the rows of deleted logs do not. `repeated`: nothing changed, so that the
    page did not look again. A second look is what confirms the identity of a replaced file."""
    sessions, details = result
    left_out = 'stored_bytes', 'clear_generation', 'scan_generation', *(('stored_files',) if full else ())
    archived = {key: value for key, value in details['archive'].items() if key not in left_out}
    values = [{name: plain(value) for name, value in sorted(vars(session).items())} for session in sessions]
    if repeated:
        for value in values: value.pop('_pler_identity_state', None)
    return dict(sessions=values, skipped=sorted(details['skipped']), archive=archived, groups=details['quota_source_groups'],
                identity=None if repeated else details.get('identity'), files=(details['claude_files'], details['codex_files']))


class World:
    """Invented logs of both agents that change in random, realistic ways."""

    def __init__(self, root, seed):
        self.random, self.root, self.clock, self.serial = random.Random(seed), root, START, 0
        self.claude, self.codex = root / 'claude' / 'projects', root / 'codex' / 'sessions'
        self.moved = root / 'codex' / 'archived_sessions'
        for folder in (self.claude, self.codex, self.moved):
            folder.mkdir(parents=True)
        self.folders = [root / 'work' / name for name in ('shop', 'panel', 'panel/admin', 'site')]
        for folder in self.folders:
            folder.mkdir(parents=True, exist_ok=True)
        self.logs = {}      # path -> the rows it was written with
        self.removed = {}
        self.version = 0
        self.long = 5000    # of a damaged line; more than MAX_LINE_BYTES in Comparison.read()
        self.retained = True
        self.failing = set()
        self.now = START.timestamp() + 90 * 86400

    def next(self, prefix):
        self.serial += 1
        return '%s-%d' % (prefix, self.serial)

    def at(self):
        self.clock += timedelta(seconds=self.random.choice((1, 5, 60, 4000)))
        return self.clock.isoformat().replace('+00:00', 'Z')

    def cwd(self):
        return str(self.random.choice(self.folders))

    # --- rows -----------------------------------------------------------------------------------------------------
    def claude_turn(self, session):
        pick, rows, cwd, tool = self.random, [], self.cwd(), None
        if pick.random() < .8:
            rows.append(dict(type='user', sessionId=session, uuid=self.next('prompt') if pick.random() < .9 else None, timestamp=self.at(),
                             cwd=cwd, version='2.1.%d' % pick.randrange(3), message=dict(role='user', content='question')))
        for _ in range(pick.randrange(1, 3)):
            message, request = self.next('msg'), self.next('req')
            if pick.random() < .05: message = request = None
            usage = dict(input_tokens=pick.randrange(50), cache_read_input_tokens=pick.randrange(500),
                         cache_creation_input_tokens=pick.randrange(90), output_tokens=pick.randrange(20, 90),
                         output_tokens_details=dict(thinking_tokens=pick.randrange(20)))
            blocks = [dict(type='text', text='answer')]
            if pick.random() < .5:
                tool = self.next('tool')
                blocks.append(dict(type='tool_use', id=tool, name=pick.choice(('Bash', 'Edit', 'Read')),
                                   input=dict(command='pytest -q', file_path='src/%d.py' % pick.randrange(4))))
            for block in blocks:
                rows.append(claude_reply(session, message, request, usage, [block], self.at(), effort=pick.choice(('high', None))))
                rows[-1]['cwd'] = cwd
                rows[-1]['message']['model'] = pick.choice(('claude-opus-5-5', 'invented-model'))
            if pick.random() < .1:  # a later copy that lost its counts
                rows.append(json.loads(json.dumps(rows[-1])))
                rows[-1]['message']['usage'] = dict(input_tokens=0, cache_read_input_tokens=0, cache_creation_input_tokens=0, output_tokens=0,
                                                    output_tokens_details=dict(thinking_tokens=pick.choice((7, usage['output_tokens_details']['thinking_tokens'] or 7))))
            if tool and pick.random() < .7:
                rows.append(dict(type='user', sessionId=session, uuid=self.next('answer'), timestamp=self.at(), message=dict(role='user',
                                 content=[dict(type='tool_result', tool_use_id=tool, is_error=pick.random() < .3, content='output')])))
        if pick.random() < .2:
            rows.append(dict(type='cost-state', sessionId=session, totalCostUSD=pick.random() * 10))
        return rows

    def codex_turn(self, session, total_usage):
        pick, turn = self.random, self.next('turn') if self.random.random() < .8 else None
        def event(kind, **payload): return dict(type='event_msg', timestamp=self.at(), payload=dict(type=kind, **payload))
        rows = [dict(type='turn_context', timestamp=self.at(), payload=dict(cwd=self.cwd(), model=pick.choice(('gpt-6.1-sol', 'invented')), effort='high')),
                event('task_started', turn_id=turn)]
        for _ in range(pick.randrange(1, 4)):
            usage = dict(input_tokens=pick.randrange(100, 900), cached_input_tokens=pick.randrange(100), output_tokens=pick.randrange(10, 99),
                         reasoning_output_tokens=pick.randrange(10))
            if pick.random() < .8:
                rows.append(dict(type='token_usage_record', timestamp=self.at(),
                                 payload=dict(response_id=self.next('resp') if pick.random() < .95 else None, usage=usage)))
            for name in usage: total_usage[name] = total_usage.get(name, 0) + usage[name]
            if pick.random() < .7:
                rows.append(event('token_count', info=dict(total_token_usage=dict(total_usage)),
                                  rate_limits=dict(primary=dict(used_percent=pick.randrange(100), window_minutes=300, resets_at=1793440800), plan_type='plus')))
            if pick.random() < .4:
                rows.append(dict(type='response_item', timestamp=self.at(), payload=dict(type='function_call', name='exec', call_id=self.next('call'),
                                                                                       arguments='{}')))
            if pick.random() < .3:
                rows.append(event('item_completed', item=dict(type='CommandExecution', id=self.next('item'), command='pytest -q',
                                                              exit_code=pick.randrange(2), status='completed')))
        if pick.random() < .1:
            rows.append(dict(type='compacted', timestamp=self.at(), payload=dict(compaction_response_id=self.next('compact'))))
        rows.append(event(pick.choice(('task_complete', 'turn_aborted')), turn_id=turn, duration_ms=pick.randrange(9000)))
        return rows

    # --- steps ----------------------------------------------------------------------------------------------------
    def write(self, path, rows):
        write_jsonl(path, rows)
        self.logs[path] = rows

    def some(self, agent=None):
        paths = sorted((path for path in self.logs if agent is None or (agent == 'claude') == (self.claude in path.parents)), key=str)
        return self.random.choice(paths) if paths else None

    def new_claude(self):
        session = self.next('claude')
        self.write(self.claude / self.random.choice(('shop', 'panel')) / (session + '.jsonl'),
                   [row for _ in range(self.random.randrange(1, 4)) for row in self.claude_turn(session)])

    def new_codex(self, parent=None):
        thread = self.next('thread')
        meta = dict(id=thread, cwd=self.cwd(), cli_version='0.9%d.0' % self.random.randrange(3))
        if parent: meta.update(parent_thread_id=parent, **(dict(session_id=parent) if self.random.random() < .5 else {}))
        rows = [dict(type='session_meta', timestamp=self.at(), payload=meta)] if self.random.random() < .95 else []
        usage = {}
        for _ in range(self.random.randrange(1, 4)): rows += self.codex_turn(thread, usage)
        self.write(self.codex / '2026' / '10' / ('%02d' % self.random.randrange(1, 4)) / ('rollout-%s.jsonl' % thread), rows)

    def grow(self):
        path = self.some()
        if path is None: return
        rows = self.logs[path]
        if self.claude in path.parents:
            more = self.claude_turn(next((row['sessionId'] for row in rows if row.get('sessionId')), 'none'))
        else:
            more = self.codex_turn(None, {})
        with path.open('a', encoding='utf-8') as stream:
            stream.write(''.join(json.dumps(row) + '\n' for row in more))
        self.logs[path] = rows + more

    def resume_claude(self):
        """A later conversation that starts with rows of an older one, under the old or a new session id."""
        path = self.some('claude')
        if path is None: return
        rows = json.loads(json.dumps(self.logs[path]))
        rows = rows[:self.random.randrange(1, len(rows) + 1)]
        session = self.next('claude') if self.random.random() < .6 else rows[0]['sessionId']
        for row in rows: row['sessionId'] = session
        self.write(path.with_name(self.next('resumed') + '.jsonl'), rows + self.claude_turn(session))

    def subagent(self):
        path = self.some('claude')
        if path is None: return
        session = self.logs[path][0].get('sessionId')
        self.write(path.parent / path.stem / 'subagents' / ('agent-%s.jsonl' % self.next('a')), self.claude_turn(session))

    def fork_codex(self):
        path = self.some('codex')
        if path is None: return
        meta = next((row['payload'] for row in self.logs[path] if row['type'] == 'session_meta'), {})
        if self.random.random() < .5:
            return self.new_codex(parent=meta.get('id') or 'absent')
        rows = json.loads(json.dumps(self.logs[path]))
        rows = rows[:self.random.randrange(1, len(rows) + 1)]
        thread = self.next('thread')
        if self.random.random() < .5 and rows[0]['type'] == 'session_meta': rows[0]['payload'].update(id=thread, parent_thread_id=meta.get('id'))
        self.write(self.codex / '2026' / '10' / '04' / ('rollout-%s.jsonl' % thread), rows + self.codex_turn(thread, {}))

    def delete(self):
        path = self.some()
        if path is None: return
        path.unlink()
        self.removed[path] = self.logs.pop(path)

    def restore(self):
        if self.removed:
            path = self.random.choice(sorted(self.removed, key=str))
            self.write(path, self.removed.pop(path))

    def move(self):
        path = self.some('codex')
        if path is None: return
        target = self.moved / path.name
        if target.exists() or path == target: return
        os.replace(str(path), str(target))
        self.logs[target] = self.logs.pop(path)

    def damage(self):
        path = self.some()
        if path is None: return
        def odd():
            """One of the log's rows in which one field, at any depth, holds something else than it should."""
            row = json.loads(json.dumps(self.random.choice(self.logs[path])))
            place = row
            while True:
                name = self.random.choice(sorted(place) if isinstance(place, dict) else range(len(place)))
                if place[name] and isinstance(place[name], (dict, list)) and self.random.random() < .8: place = place[name]
                else: break
            place[name] = self.random.choice(({'a': 1}, [3], 7, -1, 1.5, None, True, '', 'odd'))
            return json.dumps(row) + '\n'
        with path.open('a', encoding='utf-8') as stream:
            stream.write(self.random.choice(('{"unfinished":\n', '[]\n', '{"half', 'x' * self.long + '\n',
                                             odd() + odd(), odd() + odd(), odd() + odd(), odd() + odd())))

    def rewrite(self):
        """The same path with other content, as after an editor or a sync tool."""
        path = self.some()
        if path is None: return
        rows = self.logs[path]
        self.write(path, rows[:max(1, len(rows) // 2)])

    def repository(self):
        marker = self.random.choice(self.folders) / '.git'
        if marker.exists(): shutil.rmtree(str(marker))
        else: marker.mkdir()

    def reader_version(self): self.version += 1

    def unreadable(self):
        path = self.some()
        self.failing = {str(path)} if path is not None and not self.failing else set()

    def nothing(self): pass

    # Settings of the page; Comparison.settings() applies them to both histories.
    def reset(self): return archive.reset_cache
    def clear(self): return archive.clear_archive
    def retention(self):
        self.retained = not self.retained
        return lambda: archive.set_retention(self.retained)

    STEPS = dict(new_claude=3, new_codex=3, grow=10, resume_claude=3, subagent=2, fork_codex=3, delete=3, restore=2, move=2,
                 damage=2, rewrite=1, repository=2, reader_version=1, unreadable=1, nothing=1, reset=.5, clear=.3, retention=.6)

    def step(self):
        names, weights = zip(*self.STEPS.items())
        name = self.random.choices(names, weights)[0]
        setting = getattr(self, name)()
        self.now += self.random.choices((1, 40, 4000, 90000, 100 * 86400), (10, 5, 2, 2, .3))[0]
        return name, setting


class Comparison:
    """The page and the reference over one World."""

    def __init__(self, root, seed, delay=0):
        self.world, self.root = World(root, seed), root
        self.page, self.last = Rescan(delay=delay), None
        self.local = quick()

    def environment(self, name):
        return patch.dict(os.environ, PLER_CACHE_DIR=str(self.root / name), CLAUDE_CONFIG_DIR=str(self.world.claude.parent),
                          CODEX_HOME=str(self.world.codex.parent))

    def read(self, name, reader):
        """One read in this history's own cache folder; damaged access and the reader version apply to both."""
        world = self.world
        def failing(original):
            def rows(path, *args, **kwargs):
                if str(path) in world.failing: raise PermissionError('invented')
                return original(path, *args, **kwargs)
            return rows
        version = lambda *modules: 'reader-%d-%d' % (world.version, len(modules))
        with self.environment(name), patch.object(time, 'time', lambda: world.now), patch.object(time, 'monotonic', lambda: world.now), \
                patch.object(claude_code, '_rows', failing(claude_code._rows)), \
                patch.object(codex, '_rows', failing(codex._rows)), patch('pler.usage.version', version), \
                patch.object(input_limits, 'MAX_LINE_BYTES', 4000), patch.object(discovery, '_local_path', self.local), \
                patch.object(projects, '_local_path', self.local), patch.object(paths, 'local_path', self.local), \
                patch.object(identities, '_volume', lambda path, known: 'volume'):
            return reader()

    def step(self):
        name, setting = self.world.step()
        if setting is not None:
            if name == 'retention': self.read('page', self.page.flush)  # as UsageDashboard.set_retention() does
            for history in ('page', 'whole'): self.read(history, setting)
        if name in ('repository', 'unreadable'):
            self.page.kept = None  # no log changed: the page looks again after MAX_AGE or ERROR_MAX_AGE
        return name

    def both(self, full=False):
        page, whole = self.read('page', self.page), self.read('whole', scan)
        repeated, self.last = page[0] is self.last, page[0]
        return described(page, full, repeated), described(whole, full, repeated)


class HistoryTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def follow(self, seed, steps, delay=0, archive_limits=None, scan_limits=None):
        root = self.root / str(seed)
        with patch.multiple(archive, **(archive_limits or dict(MAX_FILES=archive.MAX_FILES))), \
                patch.multiple(input_limits, **(scan_limits or dict(MAX_SCAN_ROWS=input_limits.MAX_SCAN_ROWS))):
            history, compared = [], Comparison(root, seed, delay)
            if archive_limits is not None:
                # A log that cannot be read, or not to its end, is replaced by its copy if the full archive has one.
                compared.world.STEPS, compared.world.long = dict(World.STEPS, unreadable=0), 100
            for _ in range(3): compared.world.new_claude(); compared.world.new_codex()
            for number in range(steps):
                page, whole = compared.both(full=archive_limits is not None)
                if page != whole:
                    for key in whole:
                        self.assertEqual(page[key], whole[key], 'seed %s after %s' % (seed, history))
                history.append(compared.step())
        return compared

    def test_a_random_history_agrees_with_reading_everything(self):
        self.follow(7, 24)

    def test_so_does_one_that_is_written_to_disk_late(self):
        self.follow(208, 24, delay=10**6)

    def test_so_does_one_that_reaches_the_limit_of_a_scan(self):
        self.follow(3, 20, scan_limits=dict(MAX_SCAN_ROWS=230))

    def test_so_does_one_with_more_logs_than_the_archive_takes(self):
        self.follow(4, 20, archive_limits=dict(MAX_FILES=6))

    def test_so_does_one_with_more_rows_than_the_archive_takes(self):
        self.follow(5, 20, archive_limits=dict(MAX_BYTES=9000))


class PageTests(unittest.TestCase):
    """One page over a few invented logs, in its own temporary folders."""

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.cache, self.claude, self.codex = self.root / 'cache', self.root / 'claude', self.root / 'codex'
        environment = patch.dict(os.environ, PLER_CACHE_DIR=str(self.cache), CLAUDE_CONFIG_DIR=str(self.claude), CODEX_HOME=str(self.codex))
        environment.start()
        self.addCleanup(environment.stop)
        self.a, self.b, self.c = (self.claude / 'projects' / 'shop' / (name + '.jsonl') for name in 'abc')
        for number, path in enumerate((self.a, self.b, self.c)):
            write_jsonl(path, [self.reply(path.stem, number)])
        self.rollout = self.codex / 'sessions' / '2026' / '10' / '20' / 'rollout-one.jsonl'
        write_jsonl(self.rollout, codex_rows())

    @staticmethod
    def reply(session, number, message=None):
        return claude_reply(session, message or 'm-%s-%d' % (session, number), 'r-%s-%d' % (session, number), USAGE,
                            [dict(type='text', text='x')], '2026-10-20T10:%02d:00Z' % number)

    def grow(self, path, *rows):
        with path.open('a', encoding='utf-8') as stream:
            stream.write(''.join(json.dumps(row) + '\n' for row in rows))

    def read(self, page):
        """(the page's answer, the logs whose rows it needed)."""
        needed, originals = [], (claude_code.read, codex.read)
        def spying(original):
            def reading(live, *args, **kwargs):
                needed.append({Path(path).stem for path in live})
                return original(live, *args, **kwargs)
            return reading
        with patch.object(claude_code, 'read', spying(originals[0])), patch.object(codex, 'read', spying(originals[1])):
            result = page()
        return result, needed

    def same(self, result):
        """The answer of a page is that of a first look at the same logs, whatever the page has stored."""
        with patch.dict(os.environ, PLER_CACHE_DIR=str(self.root / 'other')):
            fresh = scan()
        self.assertEqual(described(result, repeated=True)['sessions'], described(fresh, repeated=True)['sessions'])
        self.assertEqual(sorted(result[1]['skipped']), sorted(fresh[1]['skipped']))


class RefreshTests(PageTests):
    def test_only_what_changed_is_read_and_what_shares_records_with_it(self):
        page = Rescan()
        self.assertEqual(self.read(page)[1], [{'rollout-one'}, {'a', 'b', 'c'}])
        self.grow(self.b, self.reply('b', 5))
        result, needed = self.read(page)
        self.assertEqual(needed, [set(), {'b'}])
        self.same(result)
        # A resumed conversation repeats a reply of `a` and one of `c`: the three are compared again, `b` is not.
        write_jsonl(self.a.with_name('d.jsonl'), [self.reply('d', 7), self.reply('a', 0), self.reply('c', 2)])
        result, needed = self.read(page)
        self.assertEqual(needed, [set(), {'d'}, {'a', 'c', 'd'}])
        self.same(result)
        self.grow(self.c, self.reply('c', 8))  # they belong together from now on
        result, needed = self.read(page)
        self.assertEqual(needed, [set(), {'a', 'c', 'd'}])
        self.same(result)
        self.a.with_name('d.jsonl').unlink()  # its stored rows still repeat them
        result, needed = self.read(page)
        self.assertEqual(needed, [set(), {'a', 'c'}])
        self.assertEqual(sorted(s.session_id for s in result[0] if s.agent == 'claude-code'), ['a', 'b', 'c', 'd'])

    def test_a_failed_scan_is_followed_by_a_whole_one_and_a_cancelled_one_is_not(self):
        page = Rescan()
        page()
        self.grow(self.a, self.reply('a', 5))
        with patch.object(claude_code, 'read', side_effect=ScanCancelled()), self.assertRaises(ScanCancelled):
            page()
        result, needed = self.read(page)
        self.assertEqual(needed, [set(), {'a'}])
        self.same(result)
        self.grow(self.a, self.reply('a', 6))
        with patch.object(claude_code, 'read', side_effect=RuntimeError('invented')), self.assertRaises(RuntimeError):
            page()
        result, needed = self.read(page)
        self.assertEqual(needed, [{'rollout-one'}, {'a', 'b', 'c'}])
        self.same(result)

    def test_everything_is_read_again_after_a_day(self):
        with patch('pler.usage.time.monotonic') as clock:
            clock.return_value = 1000
            page = Rescan()
            page()
            clock.return_value += Rescan.WHOLE_AGE - 1
            self.assertEqual(self.read(page)[1], [set(), set()])
            clock.return_value += Rescan.MAX_AGE
            self.assertEqual(self.read(page)[1], [{'rollout-one'}, {'a', 'b', 'c'}])

    def test_a_log_that_could_not_be_read_is_tried_again_soon_and_a_damaged_one_only_after_a_change(self):
        with self.a.open('a', encoding='utf-8') as stream: stream.write('{"unfinished":\n')
        with patch('pler.usage.time.monotonic') as clock:
            clock.return_value = 1000
            page = Rescan()
            self.assertEqual(page()[1]['skipped'], [(str(self.a), 'MalformedRows')])
            clock.return_value += Rescan.ERROR_MAX_AGE
            self.assertEqual(self.read(page)[1], [])
            self.grow(self.b, self.reply('b', 5))
            original = claude_code._rows
            def refused(path, *args, **kwargs):
                if Path(path) == self.b: raise PermissionError('invented')
                return original(path, *args, **kwargs)
            with patch.object(claude_code, '_rows', refused):
                self.assertIn((str(self.b), 'PermissionError'), page()[1]['skipped'])
            clock.return_value += Rescan.ERROR_MAX_AGE - 1
            self.assertEqual(self.read(page)[1], [])
            clock.return_value += 1
            result, needed = self.read(page)
            self.assertEqual(needed, [set(), {'b'}])
            self.assertEqual(result[1]['skipped'], [(str(self.a), 'MalformedRows')])

    def test_a_new_repository_changes_the_project_of_logs_that_did_not_change(self):
        folder = self.root / 'work' / 'shop'
        folder.mkdir(parents=True)
        write_jsonl(self.rollout, [dict(row, payload=dict(row['payload'], cwd=str(folder / 'app'))) if row.get('type') in ('session_meta', 'turn_context')
                                   else row for row in codex_rows()])
        (folder / 'app').mkdir()
        page = Rescan()
        before = page()
        (folder / '.git').mkdir()
        page.kept = None
        result, needed = self.read(page)
        self.assertEqual(needed, [{'rollout-one'}, set()])
        self.assertNotEqual([s.project for s in before[0] if s.agent == 'codex'], [str(folder)])
        self.assertEqual([s.project for s in result[0] if s.agent == 'codex'], [str(folder)])
        self.same(result)

    def test_showing_sessions_never_changes_what_the_next_refresh_builds_on(self):
        dashboard = UsageDashboard(work_items=None)
        self.addCleanup(dashboard.close)
        def kept():
            return [plain(sorted(vars(session).items())) for merge in dashboard.reader.last.merges.values()
                    for sessions in merge.sessions.values() for session in sessions]
        dashboard._scan()
        before = kept()
        self.assertEqual(len(before), 4)
        for options in (dict(days=0), dict(days=30, lang='tr'), dict(agent='codex')):
            self.assertEqual(dashboard.view(**options)['state'], 'ready')
        for session in dashboard.sessions: self.assertIsNotNone(dashboard.session(session_code(session)))
        self.assertEqual(kept(), before)
        self.grow(self.b, self.reply('b', 5))
        dashboard._scan()
        self.assertEqual(len([value for value in kept() if value not in before]), 1)


class SavingTests(PageTests):
    NAMES = 'claude.json', 'codex.json', archive.FILENAME

    def files(self):
        return {name: (self.cache / name).read_bytes() if (self.cache / name).exists() else None for name in self.NAMES}

    def test_growth_is_written_late_and_a_deleted_log_at_once(self):
        page = Rescan(delay=600)
        page()
        first = self.files()
        self.assertNotIn(None, first.values())
        self.grow(self.a, self.reply('a', 5))
        self.same(page())
        self.assertEqual(self.files(), first)
        self.assertTrue(page.unsaved())
        self.assertEqual(Rescan()()[0][0].session_id, 'a')  # another process reads the log itself
        self.a.unlink()
        sessions = page()[0]
        self.assertNotEqual(self.files()[archive.FILENAME], first[archive.FILENAME])
        # A later start finds both replies of the deleted log, although nothing else was written.
        stored = scan()[0]
        for found in (sessions, stored):
            self.assertEqual([(s.calls, s.source_state) for s in found if s.session_id == 'a'], [(2, 'archive')])

    def test_what_is_due_or_flushed_is_what_a_new_start_reads(self):
        with patch('pler.usage.time.monotonic') as clock:
            clock.return_value = 1000
            page = Rescan(delay=600)
            page()
            first = self.files()
            self.assertFalse(page.flush())
            self.grow(self.a, self.reply('a', 5))
            page()
            self.assertEqual(page.wait(), 600)
            self.assertTrue(page.flush())
            second = self.files()
            self.assertNotEqual(second['claude.json'], first['claude.json'])
            self.assertFalse(page.unsaved())
            self.assertEqual(self.read(page)[1], [])  # its own writing is no change
            self.grow(self.a, self.reply('a', 6))
            clock.return_value += 599
            page()
            self.assertEqual(self.files(), second)
            self.grow(self.a, self.reply('a', 7))
            clock.return_value += 1
            page()
            self.assertFalse(page.unsaved())
        with patch.object(claude_code, '_rows', side_effect=AssertionError('read again')):
            self.assertEqual([s.calls for s in scan()[0] if s.session_id == 'a'], [4])

    def test_a_late_save_undoes_no_reset_and_no_clearing(self):
        page = Rescan(delay=600)
        page()
        self.grow(self.a, self.reply('a', 5))
        page()
        self.assertTrue(archive.reset_cache()['ok'])
        page.flush()
        self.assertEqual([self.files()[name] for name in ('claude.json', 'codex.json')], [None, None])
        self.same(page())
        self.grow(self.a, self.reply('a', 6))
        page()
        self.assertTrue(archive.clear_archive()['ok'])
        page.flush()
        self.assertIsNone(self.files()[archive.FILENAME])
        self.same(page())

    def test_a_scan_in_progress_is_not_waited_for(self):
        page = Rescan(delay=600)
        page()
        self.grow(self.a, self.reply('a', 5))
        page()
        entered, leave = threading.Event(), threading.Event()
        def slow(*args, **kwargs):
            entered.set()
            leave.wait(10)
            raise ScanCancelled()
        self.grow(self.a, self.reply('a', 6))
        def scanning():
            with patch.object(claude_code, 'read', slow):
                try: page()
                except ScanCancelled: pass
        thread = threading.Thread(target=scanning)
        thread.start()
        self.assertTrue(entered.wait(10))
        before = self.files()
        self.assertFalse(page.flush(timeout=0))
        self.assertEqual(self.files(), before)
        leave.set()
        thread.join(10)
        self.assertTrue(page.flush())

    def test_the_page_saves_when_it_closes_and_later_by_itself(self):
        dashboard = UsageDashboard()
        self.addCleanup(dashboard.close)
        def refresh():
            dashboard.refresh()
            dashboard.thread.join(20)
        refresh()
        self.assertIsNone(dashboard._saver)
        first = self.files()
        self.assertEqual(archive.startup_preview()['sessions'], 4)
        self.grow(self.a, self.reply('a', 5))
        refresh()
        self.assertEqual(self.files(), first)
        timer = dashboard._saver
        self.assertTrue(timer.is_alive() and timer.daemon and 0 < timer.interval <= UsageDashboard.SAVE_DELAY)
        refresh()
        self.assertIs(dashboard._saver, timer)
        dashboard._save_now()  # what the timer runs
        timer.cancel()
        second = self.files()
        self.assertNotEqual(second['claude.json'], first['claude.json'])
        self.assertEqual(archive.startup_preview()['tokens'], sum(total(s.tokens) for s in dashboard.sessions))
        self.grow(self.a, self.reply('a', 6))
        refresh()
        timer = dashboard._saver
        self.assertTrue(dashboard.close())
        timer.join(5)
        self.assertFalse(timer.is_alive())
        self.assertNotEqual(self.files()['claude.json'], second['claude.json'])
        self.assertEqual([s.calls for s in scan()[0] if s.session_id == 'a'], [3])


class TitleTests(PageTests):
    def test_an_unchanged_log_is_not_opened_again_for_its_title(self):
        sessions, memo, opened, original = scan()[0], {}, [], session_titles.Reader.read
        def read(reader, path, **options):
            opened.append(Path(path).name)
            return original(reader, path, **options)
        index = self.a.parent / 'sessions-index.json'
        index.write_text(json.dumps(dict(entries=[dict(sessionId='a', summary='From the index'), dict(sessionId='b', summary='Second')])), 'utf-8')
        def titles(fresh=True):
            opened.clear()
            with patch.object(session_titles.Reader, 'read', read):
                found, states = session_titles.inspect(sessions, memo=memo)
            if fresh: self.assertEqual((found, states), session_titles.inspect(sessions))
            return {s.session_id: found[session_code(s)] for s in sessions if session_code(s) in found}
        self.assertEqual(titles(), dict(a='From the index', b='Second'))
        self.assertEqual(sorted(opened), ['a.jsonl', 'b.jsonl', 'c.jsonl', 'session_index.jsonl', 'sessions-index.json'])
        titles()
        self.assertEqual(opened, ['session_index.jsonl'])  # it does not exist, which may change any time
        self.grow(self.a, dict(type='custom-title', sessionId='a', customTitle='Renamed'))
        self.assertEqual(titles(), dict(a='Renamed', b='Second'))
        self.assertEqual(sorted(opened), ['a.jsonl', 'session_index.jsonl'])
        index.write_text(json.dumps(dict(entries=[dict(sessionId='b', summary='Another')])), 'utf-8')
        self.assertEqual(titles(), dict(a='Renamed', b='Another'))
        self.assertEqual(sorted(opened), ['session_index.jsonl', 'sessions-index.json'])
        with patch.object(session_titles, 'MAX_TOTAL', 0):  # what could not be read is not remembered
            self.grow(self.a, self.reply('a', 5))
            self.assertEqual(titles(fresh=False), dict(b='Another'))
        self.assertEqual(titles(), dict(a='Renamed', b='Another'))


if __name__ == '__main__':
    unittest.main()
