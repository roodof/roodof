"""Serve an isolated, invented profile for the browser checks in frontend/verify-*.mjs.

    python tools/review_fixture.py ROOT [SCENARIO]

Everything lives in ROOT, which must be new or already marked by this tool. The agents' folders, Roodof's cache and
the user's settings are never read: their environment variables point into ROOT before Roodof is imported. The
startup address is written only to ROOT/access.tmp and removed when the server stops. Stop it by deleting
ROOT/running. Creating ROOT/new-reading adds one Codex record with 92% and 45% left, as a running agent would.

records (the default), empty, slow and old-reading serve verify-startup.mjs and verify-review-acceptance.mjs.
missing-file serves a copy of the page without workspace.js; moving ROOT/workspace.js into ROOT/web repairs it.
The other checks each rely on particular invented data:
    titles   verify-session-flow.mjs     130 named sessions, "Invented session · 1" and on
    backup   verify-settings-work.mjs    records, with a backup of this profile in ROOT/trusted-backup.zip
    search   verify-search-recovery.mjs  projects alpha and beta; needle-model only in one older Codex session of alpha
    sources  verify-search-recovery.mjs  no sessions; ROOT/scenario.txt says empty, unreadable or unusable before a read
    demo     verify-quota-refresh.mjs    the data of `roodof demo`
"""
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import shutil
import sys
import threading
import time

MARKER = 'ROODOF-REVIEW-FIXTURE.txt'


def prepare(root):
    if root.exists():
        if not (root / MARKER).is_file():
            raise SystemExit('The folder exists and was not created by this tool.')
        shutil.rmtree(root)
    root.mkdir(parents=True)
    (root / MARKER).write_text('Invented data. Safe to delete.\n', 'utf-8')
    for name in ('cache', 'claude', 'codex', 'home', 'work'):
        (root / name).mkdir()
    os.environ.update(PLER_CACHE_DIR=str(root / 'cache'), CLAUDE_CONFIG_DIR=str(root / 'claude'), CODEX_HOME=str(root / 'codex'),
                      USERPROFILE=str(root / 'home'), HOME=str(root / 'home'))


def records(root, now, readings=True):
    from pler.demo import _claude, _codex
    claude, codex, work = root / 'claude', root / 'codex', root / 'work'
    shop, api, docs = work / 'shop', work / 'api', work / 'docs'
    for folder in (shop, api, docs):
        folder.mkdir()
    week, quota = now + timedelta(days=3), ((40, 0.5, 60, 0.1) if readings else None)
    # Codex in the last seven days: one with a failed test, one whose older format has no per-call split.
    _codex(codex, 'codex-api-now', api, now - timedelta(minutes=50), 30, quota=quota, week=week, seed=3,
           tests=[(['bash', '-lc', 'go test ./...'], 0)])
    _codex(codex, 'codex-shop-failed', shop, now - timedelta(days=1), 20, seed=4, tests=[(['bash', '-lc', 'python -m pytest -q'], 1)])
    _codex(codex, 'codex-docs-older', docs, now - timedelta(days=3), 12, cumulative=True, seed=5,
           tests=[(['bash', '-lc', 'python -m pytest -q'], 1)])
    # Claude Code: four sessions before and four after a change ten days ago, in one project and model.
    change = (now - timedelta(days=10)).replace(second=0)
    for index in range(4):
        _claude(claude, 'before-%d' % index, shop, change - timedelta(days=5 - index), 12, seed=60 + index)
        _claude(claude, 'after-%d' % index, shop, change + timedelta(days=1 + index), 12, seed=70 + index)
    _claude(claude, 'outside-window', shop, change - timedelta(days=30), 8, seed=80)
    _claude(claude, 'across-boundary', shop, change - timedelta(minutes=3), 14, seed=81)
    _claude(claude, 'today', api, now - timedelta(hours=2), 24, seed=82, tests=[('npm test', False)])
    # A second folder in one session leaves its project unknown.
    _claude(claude, 'two-folders', shop, change + timedelta(days=5), 10, seed=83)
    path = claude / 'projects' / 'shop' / 'two-folders.jsonl'
    rows = [json.loads(line) for line in path.read_text('utf-8').splitlines()]
    for row in rows[len(rows) // 2:]:
        row['cwd'] = str(docs)
    path.write_text(''.join(json.dumps(row) + '\n' for row in rows), 'utf-8')
    return change


def titles(root, now):
    from pler.demo import _claude, _codex
    folder, names = root / 'work' / 'shop', []
    for number in range(1, 131):
        start, name = now - timedelta(hours=5 * number), 'titled-%d' % number
        title = 'Invented session · %d' % number
        if number % 2:
            _codex(root / 'codex', name, folder, start, 5, seed=number)
            names.append(json.dumps(dict(id=name, thread_name=title)))
        else:
            _claude(root / 'claude', name, folder, start, 5, seed=number)
            with open(root / 'claude' / 'projects' / 'shop' / (name + '.jsonl'), 'a', encoding='utf-8') as log:
                log.write(json.dumps({'type': 'custom-title', 'sessionId': name, 'customTitle': title}) + '\n')
    (root / 'codex' / 'session_index.jsonl').write_text('\n'.join(names) + '\n', 'utf-8')


def search(root, now):
    from pler.demo import _claude, _codex
    # Roodof shows folders below the temporary folder as one project, and ROOT is often there. These are only names.
    alpha, beta = Path(root.anchor) / 'invented' / 'alpha', Path(root.anchor) / 'invented' / 'beta'
    _codex(root / 'codex', 'alpha-recent', alpha, now - timedelta(days=1), 8, seed=1)
    _codex(root / 'codex', 'alpha-older', alpha, now - timedelta(days=40), 8, seed=2)
    log = next((root / 'codex').rglob('*alpha-older*.jsonl'))
    text = log.read_text('utf-8')
    assert 'gpt-6.1-sol' in text
    log.write_text(text.replace('gpt-6.1-sol', 'needle-model'), 'utf-8')
    _claude(root / 'claude', 'beta-recent', beta, now - timedelta(days=2), 8, seed=3)


class Sources:
    """Real files for the three ways a source can yield no session, laid out before each read."""
    def __init__(self, root):
        from pler.usage import Rescan
        self.root, self.folder, self.new, self.held = root, root / 'claude' / 'projects' / 'invented', Rescan, None

    def __call__(self):
        name = self.root / 'scenario.txt'
        scenario = name.read_text('ascii').strip() if name.exists() else 'empty'
        if self.held:
            self.held.close()
            self.held = None
        shutil.rmtree(self.folder, ignore_errors=True)
        if scenario != 'empty':
            self.folder.mkdir(parents=True)
            log = self.folder / 'invented.jsonl'
            log.write_text(json.dumps(dict(type='summary', summary='Invented note without a session')) + '\n', 'utf-8')
            if scenario == 'unreadable':
                # Another program holds the file, as an agent or a virus scanner can.
                import msvcrt
                self.held = open(log, 'r+b')
                msvcrt.locking(self.held.fileno(), msvcrt.LK_NBLCK, 1024)
        return self.new()()


def backup(root):
    """A backup made by the product from a first read of this profile."""
    from pler.usage import Rescan
    from pler.usage.backup import create, write_file
    Rescan()()
    write_file(create(), root / 'trusted-backup.zip')


def demo(root):
    """The dashboard of `roodof demo`, including its memory-only choices."""
    from pler.dashboard import UsageDashboard
    from pler.demo import create
    from pler.git_survival import Saved
    from pler.usage import scan
    from pler.usage.plans import Memory as PlanMemory
    from pler.usage.verdicts import Memory
    from pler.usage.work_items import Memory as WorkMemory

    def reader():
        fresh = create(root / 'demo')
        sessions, sources = scan(fresh['claude'], fresh['codex'])
        return sessions, dict(sources, demo=True)
    return UsageDashboard(reader, verdicts=Memory(), survival=Saved(root / 'demo'), work_items=WorkMemory(),
                          plan_choice=PlanMemory(), manage_sources=False)


SCENARIOS = ('records', 'empty', 'slow', 'old-reading', 'missing-file', 'titles', 'backup', 'search', 'sources', 'demo')


def main():
    root, scenario = Path(sys.argv[1]).resolve(), (sys.argv[2:] or ['records'])[0]
    if scenario not in SCENARIOS:
        raise SystemExit('Unknown scenario. Use one of: ' + ', '.join(SCENARIOS))
    prepare(root)
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'src'))
    now = datetime.now(timezone.utc).replace(microsecond=0)
    if scenario in ('titles', 'search'):
        dict(titles=titles, search=search)[scenario](root, now)
    elif scenario not in ('empty', 'sources', 'demo'):
        change = records(root, now - timedelta(days=2) if scenario == 'old-reading' else now)
        (root / 'change.json').write_text(json.dumps(dict(at=int(change.timestamp()))), 'utf-8')
    from pler.dashboard import UsageDashboard
    from pler.server import Server
    from pler.usage import Rescan
    if scenario == 'backup':
        backup(root)
    dashboard = (demo(root) if scenario == 'demo' else UsageDashboard(Sources(root)) if scenario == 'sources' else UsageDashboard())
    if scenario == 'slow':
        read = Rescan.__call__

        class Slow(Rescan):
            def __call__(self):
                time.sleep(float(os.environ.get('ROODOF_FIXTURE_SCAN_SECONDS', '4')))
                return read(self)
        dashboard = UsageDashboard(Slow())
    if scenario == 'missing-file':
        # A package that lost one file: ROOT/web is served without workspace.js, which waits beside it.
        from pler import assets
        shutil.rmtree(root / 'web', ignore_errors=True)
        shutil.copytree(assets.WEB, root / 'web')
        (root / 'web' / 'workspace.js').replace(root / 'workspace.js')
        assets.WEB = root / 'web'
    (root / 'running').write_text('1', 'ascii')
    with Server(0, dashboard) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        temporary = root / 'access.part'
        temporary.write_text(server.access_url, 'ascii')
        temporary.replace(root / 'access.tmp')
        while (root / 'running').exists():
            time.sleep(.2)
            if (root / 'new-reading').exists():
                from pler.demo import _codex
                (root / 'new-reading').unlink()
                at = datetime.now(timezone.utc).replace(microsecond=0)
                _codex(root / 'codex', 'codex-live', root / 'work' / 'api', at - timedelta(minutes=12), 6,
                       quota=(8, 0, 55, 0), week=at + timedelta(days=3), seed=9)
        (root / 'access.tmp').unlink(missing_ok=True)
        server.shutdown()


if __name__ == '__main__':
    main()
