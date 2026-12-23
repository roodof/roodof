"""Desktop ownership and startup readiness; invented data only."""
from http.client import HTTPConnection
import json
import os
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import Mock, patch

from pler.desktop import Window
from pler.server import Server


class DesktopTests(unittest.TestCase):
    def test_second_launch_returns_before_server_or_profile_access(self):
        from contextlib import nullcontext
        from pler.cli import serve
        with patch('pler.desktop_instance.claim',return_value=nullcontext(False)), \
             patch('pler.cli._desktop_loop') as run, patch('pler.cli._serve_once') as ordinary:
            self.assertEqual(serve(desktop=True), 0)
            run.assert_not_called()
            ordinary.assert_not_called()

    @unittest.skipUnless(os.name == 'nt', 'Windows desktop')
    def test_secondary_focus_uses_only_the_primary_window_and_releases_on_exit(self):
        from pler.desktop_instance import claim
        with tempfile.TemporaryDirectory() as folder, patch('pler.desktop_instance._focus', return_value=True) as focus:
            with claim(folder) as primary:
                primary.publish(121, 4567)
                with claim(folder.upper()) as duplicate:
                    self.assertIs(duplicate, False)
                focus.assert_called_once_with(121, 4567)
                with claim(Path(folder)/'another-installation') as other:
                    self.assertIsNot(other, False)
            with claim(folder) as reopened:
                self.assertIsNot(reopened, False)

    @unittest.skipUnless(os.name == 'nt', 'Windows desktop')
    def test_a_start_without_a_window_to_show_waits_and_is_not_lost(self):
        """Closing takes a moment after the window is gone, and loading takes one before it is there."""
        from pler.desktop_instance import claim
        from pler.updates import update_guard

        def second_start(before, then=None):
            """What a start gets while the first process shows no window: True for a window of its own."""
            got = []

            def start():
                with claim(root) as instance:
                    got.append(instance is not False)
            thread = threading.Thread(target=start)
            with claim(root) as primary:
                primary.publish(*before)
                thread.start()
                time.sleep(.3)
                self.assertEqual(got, [], 'it neither gives up nor opens a window beside the first process')
                if then:
                    then(primary)
            thread.join(5)
            return got

        def shown(primary):
            primary.publish(121, 4567)
            time.sleep(.3)

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder) / 'program'
            root.mkdir()
            closed, loading = (os.getpid(), 1), (0, 0)  # no window has the handle 1
            self.assertEqual(second_start(closed), [True])
            self.assertEqual(second_start(loading), [True], 'closed before it was ready')
            with patch('pler.desktop_instance._focus', side_effect=lambda pid, hwnd: hwnd == 4567) as focus:
                self.assertEqual(second_start(loading, shown), [False])
                focus.assert_called_with(121, 4567)
            handoff = lambda _: update_guard(root).write_text(str(os.getpid()))
            self.assertEqual(second_start(closed, handoff), [False], 'the updater opens the next window')

    @unittest.skipUnless(os.name == 'nt', 'Windows desktop')
    def test_a_start_does_not_wait_forever_for_a_process_that_never_ends(self):
        from pler.desktop_instance import claim
        with tempfile.TemporaryDirectory() as folder, patch('pler.desktop_instance._LIMIT', .2), claim(folder):
            before = time.monotonic()
            with claim(folder) as second:
                self.assertIs(second, False)
            self.assertGreaterEqual(time.monotonic() - before, .2)

    @unittest.skipUnless(os.name == 'nt', 'Windows desktop')
    def test_only_the_update_handoff_can_launch_during_a_live_switch(self):
        from pler.desktop_instance import claim
        from pler.updates import update_guard
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)/'program'
            root.mkdir()
            guard=update_guard(root)
            guard.write_text(str(os.getpid()))
            with claim(root) as normal:
                self.assertIs(normal, False)
            with patch('pler.updates.handoff_stage',return_value=Path(folder)/'stage'), claim(root) as updater:
                self.assertIsNot(updater, False)
            self.assertTrue(guard.is_file())

    def test_window_focus_restores_minimized_window_and_rejects_recycled_handle(self):
        from pler.desktop_instance import _focus
        def owner(handle, target):
            target._obj.value = 123
            return 1
        user=Mock()
        user.GetWindowThreadProcessId.side_effect=owner
        user.IsIconic.return_value=True
        user.GetForegroundWindow.return_value=77
        user.GetWindowLongW.return_value=0
        with patch('ctypes.WinDLL',create=True,return_value=user):
            self.assertIs(_focus(0,0),False)
            self.assertIs(_focus(999,77),False)
            user.SetForegroundWindow.assert_not_called()
            self.assertIs(_focus(123,77),True)
            self.assertEqual(user.ShowWindowAsync.call_args.args[1],9)
            self.assertEqual(user.SetForegroundWindow.call_args.args[0].value,77)
            user.SetWindowPos.assert_not_called()
            user.SetForegroundWindow.return_value=False
            user.IsIconic.return_value=False
            self.assertIs(_focus(123,77),True)
            self.assertEqual(user.ShowWindowAsync.call_count,1)
            self.assertEqual(user.SetWindowPos.call_count,2)
            self.assertEqual(user.SetForegroundWindow.call_count,2)

    def test_desktop_starts_a_scan_during_window_load_only_for_real_logs(self):
        from pler.cli import _serve_once
        for prepared, state, expected in ((None, 'idle', 1), (Mock(), 'idle', 0), (None, 'scanning', 0)):
            with self.subTest(state=state, custom=prepared is not None):
                server = Mock(next_data_dir=None)
                server.dashboard.state = state
                order = []
                server.dashboard.refresh.side_effect = lambda: order.append('scan')
                server.serve_forever.side_effect = lambda: order.append('serve')
                child = Mock()
                child.process.poll.return_value = None
                def open_window(instance):
                    order.append('window')
                    return child
                with patch('pler.server.Server', return_value=server), patch('pler.desktop.Window', open_window), \
                     patch('pler.update_worker.startup_ready'), patch('builtins.print'):
                    _serve_once(0, False, 'en', prepared, True)
                self.assertEqual(order, ['window'] + ['scan'] * expected + ['serve'])
                child.close.assert_called_once()

    def test_update_health_retries_desktop_loading_instead_of_rolling_back_immediately(self):
        from pler.update_worker import healthy
        child = Mock(); child.poll.return_value = None
        started = json.dumps(dict(nonce='test-nonce',version='0.3.0',origin='http://127.0.0.1:49152')).encode()
        waiting = Mock(status=503); waiting.read.return_value = b'{"app":"pler","version":"0.3.0"}'
        loaded = Mock(status=200); loaded.read.return_value = waiting.read.return_value
        first, second = Mock(), Mock()
        first.getresponse.return_value = waiting; second.getresponse.return_value = loaded
        with patch('pler.update_worker.read_small',return_value=started), \
             patch('http.client.HTTPConnection',side_effect=[first,second]):
            self.assertTrue(healthy(Path('invented-stage'),dict(nonce='test-nonce',version='0.3.0'),child))
        first.close.assert_called_once(); second.close.assert_called_once()

    def test_missing_window_never_falls_back_to_a_browser(self):
        with tempfile.TemporaryDirectory() as folder, patch('pler.desktop.executable_path', return_value=Path(folder)/'missing.exe'):
            with patch('pler.desktop.subprocess.Popen') as spawn, self.assertRaisesRegex(OSError, 'desktop window is missing'):
                Window(Mock())
            spawn.assert_not_called()

    def test_window_state_file_lives_in_the_cache_folder_or_is_not_offered(self):
        server = Mock(access_url='http://127.0.0.1:49152/#access=' + 'b'*64)
        child = Mock(); child.poll.return_value = None
        with tempfile.TemporaryDirectory() as folder:
            exe = Path(folder)/'PLER-Desktop.exe'; exe.write_bytes(b'invented')
            cache = Path(folder)/'cache'
            for configured, expected in ((cache, str(cache/'desktop-window.json')), (None, None)):
                with patch('pler.desktop.executable_path', return_value=exe), \
                     patch('pler.desktop.cache_folder', return_value=configured), \
                     patch('pler.desktop.subprocess.Popen', return_value=child) as spawn, \
                     patch('pler.desktop.threading.Thread'):
                    window = Window(server)
                    env = spawn.call_args[1]['env']
                    self.assertEqual(env.get('PLER_DESKTOP_STATE'), expected)
                    self.assertNotIn('access=', env.get('PLER_DESKTOP_STATE') or '')
                    window.session.cleanup()

    def test_private_environment_and_marker_lifetime_never_put_credentials_in_files_or_argv(self):
        server = Mock(access_url='http://127.0.0.1:49152/#access=' + 'a'*64)
        child = Mock(); child.poll.return_value = None
        with tempfile.TemporaryDirectory() as folder:
            exe = Path(folder)/'PLER-Desktop.exe'; exe.write_bytes(b'invented')
            with patch('pler.desktop.executable_path', return_value=exe), \
                 patch('pler.desktop.subprocess.Popen', return_value=child) as spawn, \
                 patch('pler.desktop.threading.Thread'), \
                 patch.dict('os.environ', ELECTRON_RUN_AS_NODE='1', NODE_OPTIONS='--inspect', NODE_PATH='evil'):
                window = Window(server)
                args, kwargs = spawn.call_args
                self.assertEqual(args[0], [str(exe)])
                self.assertNotIn('access=', str(args))
                for name in ('ELECTRON_RUN_AS_NODE','NODE_OPTIONS','NODE_PATH'):
                    self.assertNotIn(name, kwargs['env'])
                self.assertEqual(kwargs['env']['PLER_DESKTOP_URL'], server.access_url)
                self.assertEqual((window.control/'running').read_text(), '1')
                self.assertEqual(list(window.control.iterdir()), [window.control/'running'])
                self.assertFalse(server.desktop_ready.is_set())
                (window.control/'ready').write_text('1')
                window._ready(server)
                self.assertTrue(server.desktop_ready.is_set())
                window._watch(server)
                server.shutdown.assert_called_once()
                control = window.control
                window.close()
                self.assertFalse(control.exists())
                child.terminate.assert_not_called()

    @staticmethod
    def _started(folder, **environment):
        child = Mock(); child.poll.return_value = None
        exe = Path(folder)/'PLER-Desktop.exe'; exe.write_bytes(b'invented')
        with patch('pler.desktop.executable_path', return_value=exe), patch('pler.desktop.threading.Thread'), \
             patch('pler.desktop.subprocess.Popen', return_value=child) as spawn, patch.dict('os.environ', environment):
            window = Window(Mock(access_url='http://127.0.0.1:49152/#access=' + 'a'*64))
        return window, spawn.call_args[1]['env']

    def test_only_the_first_start_of_an_updated_version_gives_up_without_asking(self):
        handoff = dict(PLER_UPDATE_STAGE='invented', PLER_UPDATE_NONCE='b'*48)
        with tempfile.TemporaryDirectory() as folder:
            for environment, expected in ((dict(handoff, PLER_UPDATE_RESULT='updated'), '1'), (dict(handoff, PLER_UPDATE_RESULT='rolled_back'), None),
                                          (dict(PLER_UPDATE_RESULT='updated'), None), (dict(PLER_DESKTOP_TRIAL='1'), None)):
                with self.subTest(environment=sorted(environment)):
                    window, env = self._started(folder, **environment)
                    self.assertEqual(env.get('PLER_DESKTOP_TRIAL'), expected)
                    self.assertEqual([name for name in env if name.startswith('PLER_UPDATE_')], [], 'the window needs no update secret')
                    window.session.cleanup()

    def test_a_failure_the_window_explained_is_not_reported_a_second_time(self):
        from pler.cli import _serve_once
        for ready, code, told, expected in ((False, 1, True, None), (False, 1, False, 1), (False, 0, False, 1), (True, 0, False, None), (True, 1, False, 1)):
            with self.subTest(ready=ready, code=code, told=told):
                server = Mock(next_data_dir=None); server.dashboard.state = 'ready'
                server.desktop_ready.is_set.return_value = ready
                child = Mock(); child.process.poll.return_value = code; child.explained.return_value = told
                with patch('pler.server.Server', return_value=server), patch('pler.desktop.Window', return_value=child), \
                     patch('pler.update_worker.startup_ready'), patch('builtins.print'):
                    self.assertEqual(_serve_once(0, False, 'en', None, True)[0], expected)
        with tempfile.TemporaryDirectory() as folder:
            window, _ = self._started(folder)
            self.assertFalse(window.explained())
            (window.control/'explained').write_text('1'); self.assertTrue(window.explained())
            window.session.cleanup()

    def test_a_window_that_cannot_start_is_explained_without_its_folder(self):
        import contextlib, io
        from pler.cli import _serve_once
        for problem in (OSError('The desktop window is missing.'), PermissionError(5, 'denied', 'C:\\private-folder\\PLER-Desktop.exe')):
            server = Mock(next_data_dir=None); shown = io.StringIO()
            with patch('pler.server.Server', return_value=server), patch('pler.desktop.Window', side_effect=problem), \
                 contextlib.redirect_stderr(shown), contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(_serve_once(0, False, 'tr', None, True), (1, None))
            self.assertIn('PLER-Desktop.exe', shown.getvalue()); self.assertNotIn('private-folder', shown.getvalue()); self.assertNotIn('Traceback', shown.getvalue())
            server.serve_forever.assert_not_called(); server.server_close.assert_called_once()

    def test_health_waits_for_actual_desktop_document_before_updater_accepts(self):
        board = Mock()
        with Server(0, dashboard=board, updater=Mock(automatic=False)) as server:
            server.desktop_ready = threading.Event()
            worker = threading.Thread(target=server.serve_forever, daemon=True); worker.start()
            try:
                for ready, expected in ((False,503),(True,200)):
                    if ready: server.desktop_ready.set()
                    connection = HTTPConnection('127.0.0.1',server.server_port,timeout=3)
                    connection.request('GET','/api/health')
                    response = connection.getresponse()
                    self.assertEqual(response.status, expected)
                    self.assertEqual(json.loads(response.read())['app'], 'pler')
                    connection.close()
            finally:
                server.shutdown();worker.join(3)
