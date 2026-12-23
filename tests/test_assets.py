"""The page's own files: complete, named safely when damaged, and allowed by a policy that stays narrow."""
import base64
import hashlib
from http.client import HTTPConnection
from pathlib import Path
import re
import shutil
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch

from pler import assets
from pler.server import Server

ROOT = Path(__file__).resolve().parents[1]


class Page(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix='private-name-')
        self.addCleanup(folder.cleanup)
        self.web = Path(folder.name)/'web'
        shutil.copytree(assets.WEB, self.web)
        patcher = patch('pler.assets.WEB', self.web)
        patcher.start(); self.addCleanup(patcher.stop)

    def serve(self, **ready):
        server = Server(0, dashboard=Mock(), updater=Mock(automatic=False, root=None))
        for name, value in ready.items():
            setattr(server, name, value)
        thread = threading.Thread(target=server.serve_forever, daemon=True); thread.start()
        def stop():
            server.shutdown(); thread.join(3); server.server_close()
        self.addCleanup(stop)
        def get(path):
            # Windows checks each of the files just copied when it is first opened; a busy machine took over 5 s.
            connection = HTTPConnection('127.0.0.1', server.server_port, timeout=30)
            try:
                connection.request('GET', path)
                response = connection.getresponse()
                return response.status, dict(response.getheaders()), response.read().decode('utf-8', 'replace')
            finally:
                connection.close()
        return get


class CompleteTests(Page):
    def test_every_file_the_page_asks_for_is_on_the_list_and_marked(self):
        page = (self.web/assets.PAGE).read_text(encoding='utf-8')
        asked = re.findall(r'<(?:link rel="stylesheet" href|script src)="/([^"]+)"', page)
        self.assertEqual(sorted(asked), sorted(name for name in assets.TYPES if not name.endswith('.woff2')))
        self.assertEqual(set(assets.load()), set(assets.REQUIRED))
        # The guard in the page knows the same names and the same marks.
        for name in asked:
            self.assertTrue(re.search(r"const OWN=/(.+)/;", page)[1] and re.fullmatch(
                re.search(r"const OWN=/\^\\/(.+)\$/;", page)[1], name), name)
        self.assertEqual(re.search(r"return \[('app'.+?)\]\.find", page)[1].replace("'", '').split(','),
                         [name[:-4] for name in assets.TYPES if name.endswith('.css')])

    def test_missing_empty_unreadable_and_cut_files_are_named_without_their_folder(self):
        for name in assets.REQUIRED:
            whole = (self.web/name).read_bytes()
            damages = [('missing', None), ('empty', b'')]
            if not name.endswith('.woff2'):
                damages.append(('cut', whole[:len(whole)//2]))
            if name.endswith('.js'):
                damages.append(('same-length edit', b' ' + whole[1:]))
            for how, data in damages:
                with self.subTest(name=name, how=how):
                    (self.web/name).unlink() if data is None else (self.web/name).write_bytes(data)
                    with self.assertRaises(assets.Incomplete) as caught:
                        assets.load()
                    self.assertEqual((caught.exception.name, str(caught.exception)), (name, name))
                    self.assertIsNone(caught.exception.__cause__)
                    self.assertTrue(caught.exception.__suppress_context__ or caught.exception.__context__ is None)
                    (self.web/name).write_bytes(whole)
        with patch.object(Path, 'read_bytes', side_effect=PermissionError(13, 'locked', str(self.web))), self.assertRaises(assets.Incomplete):
            assets.load()

    def test_short_but_valid_updater_is_not_a_valid_candidate(self):
        from pler import __version__
        from pler.update_worker import probe
        from pler.updates import UpdateError
        target = self.web/'updates.js'
        target.write_bytes(target.read_bytes().split(b'(()=>')[0])
        self.assertTrue(target.stat().st_size)
        with patch('pler.usage.backup.inspect'), patch('pler.update_worker.read_small'), patch('pler.update_crypto.api'), \
                patch('pler.desktop.executable_path', return_value=self.web/assets.PAGE), self.assertRaises(UpdateError) as caught:
            probe(self.web, __version__)
        self.assertEqual(caught.exception.code, 'preflight')

    def test_an_update_candidate_without_one_page_file_fails_before_it_is_selected(self):
        from pler import __version__
        from pler.update_worker import probe
        from pler.updates import UpdateError
        with patch('pler.usage.backup.inspect'), patch('pler.update_worker.read_small'), patch('pler.update_crypto.api'), \
             patch('pler.desktop.executable_path', return_value=self.web/assets.PAGE):
            probe(self.web, __version__)
            for name in ('workspace.js', 'updates.css', assets.PAGE):
                whole = (self.web/name).read_bytes(); (self.web/name).unlink()
                with self.subTest(name=name), self.assertRaises(UpdateError) as caught:
                    probe(self.web, __version__)
                self.assertEqual(caught.exception.code, 'preflight')
                (self.web/name).write_bytes(whole)


class PolicyTests(Page):
    def test_only_the_two_fixed_blocks_of_the_page_are_allowed(self):
        get = self.serve()
        status, headers, page = get('/')
        self.assertEqual(status, 200)
        policy = headers['Content-Security-Policy']
        for tag in ('script', 'style'):
            block = re.search('<%s>(.*?)</%s>' % (tag, tag), page, re.S)[1]
            digest = base64.b64encode(hashlib.sha256(block.encode()).digest()).decode()
            self.assertIn("%s-src 'self' 'sha256-%s';" % (tag, digest), policy)
        self.assertEqual(policy.count('sha256-'), 2)
        for wide in ('unsafe', 'nonce', '*', 'http', 'blob:'):
            self.assertNotIn(wide, policy)
        self.assertIsNone(re.search(r'\son[a-z]+=|javascript:', page), 'no inline handlers')
        # No other answer carries the exception.
        for path in ('/help', '/app.js', '/api/health', '/nothing'):
            self.assertEqual(get(path)[1]['Content-Security-Policy'], assets.POLICY, path)
        self.assertNotIn('sha256-', assets.POLICY)

    def test_windows_line_ends_do_not_change_the_digest_the_browser_computes(self):
        before = assets.page_policy(assets.load()[assets.PAGE].decode())
        path = self.web/assets.PAGE
        path.write_bytes(path.read_bytes().replace(b'\r\n', b'\n').replace(b'\n', b'\r\n'))
        page = assets.load()[assets.PAGE]
        self.assertNotIn(b'\r', page)
        self.assertEqual(assets.page_policy(page.decode()), before)

    def test_a_second_inline_block_is_refused_instead_of_allowed(self):
        path = self.web/assets.PAGE
        path.write_bytes(path.read_bytes().replace(b'</head>', b'<script>1</script></head>'))
        with self.assertRaises(assets.Incomplete):
            assets.load()


class RepairTests(Page):
    def test_a_missing_file_ends_in_a_repair_page_and_never_in_a_healthy_start(self):
        whole = (self.web/'workspace.js').read_bytes(); (self.web/'workspace.js').unlink()
        get = self.serve()
        for lang, title, advice in (('tr', 'Roodof arayüzü açılamadı.', 'kurulum dosyasını yeniden çalıştır'),
                                    ('en', 'Roodof could not open its interface.', 'run the installer again')):
            status, headers, page = get('/?lang=' + lang)
            self.assertEqual(status, 503)
            for text in (title, advice, '<code>workspace.js</code>', 'data-boot="failed"', 'id="boot-retry"'):
                self.assertIn(text, page)
            self.assertNotIn('private-name-', page); self.assertNotIn('access=', page); self.assertNotIn('Traceback', page)
            self.assertEqual(headers['Content-Security-Policy'], assets.page_policy(page))
        self.assertEqual(get('/app.js')[0], 404, 'no half of a page is offered')
        self.assertEqual(get('/api/health')[0], 503)
        # A file that comes back is found by the next attempt, without a restart.
        (self.web/'workspace.js').write_bytes(whole)
        self.assertEqual(get('/')[0], 200); self.assertEqual(get('/workspace.js')[2], whole.decode('utf-8')); self.assertEqual(get('/api/health')[0], 200)
        # A server that has all files keeps them, even when the folder changes later.
        (self.web/'workspace.js').unlink()
        self.assertEqual(get('/')[0], 200); self.assertEqual(get('/workspace.js')[0], 200)

    def test_a_ready_window_does_not_make_a_damaged_package_healthy(self):
        (self.web/assets.PAGE).unlink()
        ready = threading.Event(); ready.set()
        get = self.serve(desktop_ready=ready)
        self.assertEqual(get('/api/health')[0], 503)
        self.assertIn('<code>index.html</code>', get('/')[2])


class StartTests(unittest.TestCase):
    def test_a_missing_program_file_is_named_without_a_trace_or_folder(self):
        import subprocess, sys
        with tempfile.TemporaryDirectory(prefix='private-name-') as folder:
            app = Path(folder); (app/'pler').mkdir(); (app/'pler/__init__.py').write_text('')
            shutil.copy2(ROOT/'tools/windows/start.py', app/'start.py')
            def run(cli, *args, encoding='cp1254'):
                if cli is None: (app/'pler/cli.py').unlink(missing_ok=True)
                else: (app/'pler/cli.py').write_text(cli)
                result = subprocess.run([sys.executable, '-B', '-I', '-c', 'import sys,runpy;sys.stderr.reconfigure(encoding=sys.argv.pop(1));sys.path.insert(0,sys.argv.pop(1));'
                    'sys.argv.pop(0);runpy.run_path(sys.argv[0],run_name="__main__")', encoding, str(app), str(app/'start.py'), *args], capture_output=True)
                return result.returncode, result.stderr.decode(encoding)
            late = 'def main():\n from .dashboard import x\n'
            for name, cli in (('pler.cli', None), ('pler.dashboard', late)):
                for args in ((), ('--desktop',)):
                    code, text = run(cli, *args)
                    self.assertEqual(code, 1); self.assertIn('(' + name + ')', text); self.assertIn('eksik veya bozuk', text)
                    self.assertNotIn('Traceback', text); self.assertNotIn('private-name-', text)
            code, text = run('def main():\n open(__file__+"/nothing")\n', '--desktop')
            self.assertEqual(code, 1); self.assertNotIn('private-name-', text); self.assertNotIn('Traceback', text)
            # Windows in a code page without Turkish letters shows the English line, not a row of escapes.
            code, text = run(None, '--desktop', encoding='cp1252')
            self.assertIn('missing or damaged (pler.cli)', text); self.assertNotIn('\\', text); self.assertNotIn('dosya', text)
            # A terminal keeps the original error, and an ordinary result passes through.
            self.assertIn('Traceback', run('def main():\n raise RuntimeError("invented")\n')[1])
            self.assertEqual(run('def main():\n return 7\n'), (7, ''))


if __name__ == '__main__':
    unittest.main()
