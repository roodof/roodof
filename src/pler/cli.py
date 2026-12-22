"""roodof: what your AI coding agents used, read from their own logs on this computer.

  roodof             open the usage page in your browser (stop with Ctrl+C)
  roodof report      the same summary in the terminal (roodof report --help for options)
  roodof statusline --install
                   show context and Claude subscription use in Claude Code's status line, and let Roodof
                   read the Claude Code quota from there (asks before changing Claude Code's settings)
  roodof demo        try the page with invented logs and an invented Git repository, not your own
  roodof backup     create, check or restore a private local metadata backup
  roodof --data-dir <folder>
                   open using the explicitly selected local Roodof data folder
  roodof --version

No model is called and logs are only read. Optional updates contact the release service without agent data.
"""
import argparse
import os
import sys
import time
import webbrowser

from . import __version__
from .i18n import language, say

PORT = 8765


def serve(port=PORT, browser=True, lang='en', dashboard=None, desktop=False):
    if not desktop:
        return _serve_once(port, browser, lang, dashboard, desktop)[0]
    from .desktop_instance import claim
    with claim() as instance:
        if instance is False:
            return 0
        return _desktop_loop(port, browser, lang, dashboard, instance)


def _desktop_loop(port, browser, lang, dashboard, instance):
    from . import desktop_profiles
    from .paths import cache_folder
    previous_env = os.environ.get('PLER_CACHE_DIR')
    anchor = cache_folder() if previous_env is None and dashboard is None else None
    previous, issue = None, None
    if anchor is not None:
        try:
            choice = desktop_profiles.read(anchor)
            if choice:
                os.environ['PLER_CACHE_DIR'] = str(desktop_profiles.folder(choice['selected']))
                previous = choice['previous']
        except (OSError, ValueError):
            issue = 'selection_unavailable'
    try:
        while True:
            current = cache_folder()
            result, selected = _serve_once(port, browser, lang, dashboard, True,
                                          (anchor, previous, issue), instance)
            if instance is not None:
                instance.clear()
            if selected is None:
                return result
            os.environ['PLER_CACHE_DIR'] = str(selected)
            previous, issue, dashboard = current, None, None
    finally:
        if previous_env is None:
            os.environ.pop('PLER_CACHE_DIR', None)
        else:
            os.environ['PLER_CACHE_DIR'] = previous_env


def _serve_once(port, browser, lang, dashboard, desktop, profile=None, instance=None):
    from .server import Server
    from .updates import UpdateError
    try:
        try:
            server = Server(port, dashboard)
        except OSError:  # a port already in use does not change the selected data or installation
            server = Server(0, dashboard)
    except UpdateError:
        print(say(lang,'error.update_busy'),file=sys.stderr);return 1, None
    server.desktop_switch = desktop
    server.desktop_instance = instance
    if profile:
        server.recovery.anchor, server.recovery.previous, server.recovery.issue = profile
    if not desktop:
        print(say(lang, 'cli.open', server.access_url), flush=True)
    window = []
    desktop_errors = []
    def open_window():
        from .desktop import Window
        window.append(Window(server))
    opener = open_window if desktop else (lambda: webbrowser.open(server.access_url)) if browser else None
    from .update_worker import startup_ready
    try:
        if desktop:
            try:
                open_window()
            except OSError:
                # The launcher shows this text; the system's own message would contain the folder.
                print(say(lang, 'error.window_missing'), file=sys.stderr)
                return 1, None
            # Start while Electron loads the document instead of waiting for
            # the first view request and a second round trip from the page.
            if dashboard is None and server.dashboard.state == 'idle':
                server.dashboard.refresh()
        handoff = startup_ready(server, None if desktop else opener)
        if opener and not handoff and not desktop:
            opener()
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        for instance in window:
            if ((instance.process.poll() not in (None, 0) or not server.desktop_ready.is_set())
                    and not instance.explained()):
                desktop_errors.append(True)
            instance.close()
        server.dashboard.close(timeout=0)
        server.server_close()
    if server.next_data_dir is not None:
        # Folder selection is process-wide: no old request or reader may survive it.
        deadline = time.monotonic() + 8
        stopped = server.dashboard.close(timeout=4)
        for monitor in (server.dashboard.budgets, server.dashboard.demo_budgets):
            thread = monitor.thread
            if thread is not None:
                thread.join(max(0, deadline-time.monotonic()))
                stopped = stopped and not thread.is_alive()
        pending = True
        while time.monotonic() < deadline:
            with server._requests_lock:
                pending = bool(server._requests)
            if not pending:break
            time.sleep(.05)
        if not stopped or pending:
            print('Roodof is still closing its readers. Reopen the desktop app to use the selected history.',file=sys.stderr)
            return 1, None
    print(say(lang, 'cli.closed'))
    if desktop_errors:
        print('The Roodof desktop window stopped unexpectedly. Reopen the complete desktop package.', file=sys.stderr)
        return 1, None
    return None, server.next_data_dir


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    # One global folder option works before or after any existing subcommand.
    # Keep it process-local: a completed command never rewrites a saved profile
    # or changes another running Roodof's folder.
    from .backup_cli import _Parser, _Arguments, _failure
    parser = _Parser(add_help=False, allow_abbrev=False)
    parser.add_argument('--data-dir', action='append')
    try:
        args, rest = parser.parse_known_args(argv)
    except _Arguments:
        return _failure('arguments', language(), '--json' in argv)
    if args.data_dir is None:
        return _main(rest)
    if len(args.data_dir) != 1:
        return _failure('arguments', language(), '--json' in rest)
    if any(option in rest for option in ('--help', '-h', '--version')):
        return _main(rest)
    if not args.data_dir[0]:
        return _failure('unsafe_path', language(), '--json' in rest)
    previous = os.environ.get('PLER_CACHE_DIR')
    os.environ['PLER_CACHE_DIR'] = args.data_dir[0]
    try:
        from .paths import cache_folder
        try:
            selected = cache_folder()
            if selected is not None and selected.exists() and not selected.is_dir():
                selected = None
        except (OSError, ValueError, RuntimeError):
            selected = None
        if selected is None:
            return _failure('unsafe_path', language(), '--json' in rest)
        os.environ['PLER_CACHE_DIR'] = str(selected)
        return _main(rest)
    finally:
        if previous is None:
            os.environ.pop('PLER_CACHE_DIR', None)
        else:
            os.environ['PLER_CACHE_DIR'] = previous


def _main(argv):
    if argv[:1] == ['backup']:
        from .backup_cli import main as backup
        return backup(argv[1:])
    if argv[:1] == ['report']:
        from .usage import main as report
        return report(argv[1:])
    if argv[:1] == ['statusline']:
        from .statusline import main as statusline
        return statusline(argv[1:])
    if argv[:1] == ['archive']:
        import json
        from .usage.archive import clear_archive,set_retention
        lang = language()
        parser = argparse.ArgumentParser(prog='pler archive', description=say(lang, 'archive.clear_help'))
        parser.add_argument('action', choices=('clear','on','off'))
        parser.add_argument('--json', action='store_true')
        args = parser.parse_args(argv[1:])
        result = clear_archive() if args.action=='clear' else set_retention(args.action=='on')
        public = {name: result.get(name) for name in ('ok', 'cleared_files', 'retention_enabled','errors')}
        if args.json:
            print(json.dumps(public))
        else:
            key=('archive.cleared' if args.action=='clear' else 'archive.retention_on' if args.action=='on' else 'archive.retention_off')
            print(say(lang,key if result.get('ok') else 'error.archive_clear'))
        return 0 if result.get('ok') else 1
    if argv[:1]==['cache']:
        import json
        from .usage.archive import reset_cache
        lang=language()
        parser=argparse.ArgumentParser(prog='pler cache',description=say(lang,'cache.reset_help'))
        parser.add_argument('action',choices=('reset',))
        parser.add_argument('--json',action='store_true')
        args=parser.parse_args(argv[1:])
        result=reset_cache()
        print(json.dumps(result) if args.json else say(lang,'cache.reset_done' if result.get('ok') else 'error.metadata_settings'))
        return 0 if result.get('ok') else 1
    lang = language()
    demo = argv[:1] == ['demo']
    parser = argparse.ArgumentParser(prog='pler demo' if demo else 'pler', description=__doc__.split('\n')[0],
                                     epilog=say(lang, 'cli.demo_epilog' if demo else 'cli.epilog'))
    parser.add_argument('--version', action='version', version='Roodof ' + __version__)
    parser.add_argument('--port', type=int, default=PORT, help=say(lang, 'cli.port', PORT))
    parser.add_argument('--no-browser', action='store_true', help=say(lang, 'cli.no_browser'))
    parser.add_argument('--desktop', action='store_true', help='Open the bundled Roodof desktop window.')
    # The global parser removes this option before routing. Advertising it here
    # keeps the normal page help discoverable without reading any local data.
    parser.add_argument('--data-dir', metavar='FOLDER', help=say(lang, 'backup.data_dir_help'))
    args = parser.parse_args(argv[1:] if demo else argv)
    if not demo:
        return serve(args.port, not args.no_browser, lang, desktop=args.desktop)
    from .dashboard import UsageDashboard
    from .demo import create
    from .usage import scan
    from .usage.verdicts import Memory
    from .usage.work_items import Memory as WorkMemory
    from .usage.plans import Memory as PlanMemory
    from .git_survival import Saved
    try:
        made = create()
    except ValueError as error:
        reason = {'no_folder': 'cli.demo_no_folder', 'not_demo': 'cli.demo_not_demo'}.get(str(error), 'cli.demo_failed')
        print(say(lang, reason), file=sys.stderr)
        return 1
    except OSError:
        print(say(lang, 'cli.demo_failed'), file=sys.stderr)
        return 1
    print(say(lang, 'cli.demo_ready', made['folder']), flush=True)

    def reader():
        # Only the demo folder is read, never the agents' own folders. Every read rewrites the invented
        # data relative to now, so its times and quota sample stay current during a long trial.
        fresh = create(made['folder'])
        sessions, sources = scan(fresh['claude'], fresh['codex'])
        return sessions, dict(sources, demo=True)
    # Verdicts, work labels and the Claude plan choice stay in memory, code counts in the demo folder; the real cache keeps only
    # those of your own sessions.
    return serve(args.port, not args.no_browser, lang,
                 UsageDashboard(reader, verdicts=Memory(), survival=Saved(made['folder']), work_items=WorkMemory(),
                                plan_choice=PlanMemory(), manage_sources=False), desktop=args.desktop)
