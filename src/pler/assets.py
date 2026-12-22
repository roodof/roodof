"""The page's own files: one list for the server, the update preflight and the package build.

A file can be missing on disk, unreadable for a moment or cut short. The server must notice that before it offers
the page, because a page that lacks its own scripts cannot explain the problem itself.
"""
import base64
import hashlib
from pathlib import Path
import re

WEB = Path(__file__).with_name('web')
PAGE = 'index.html'
_CSS, _JS = 'text/css; charset=utf-8', 'text/javascript; charset=utf-8'
TYPES = {'app.css': _CSS, 'updates.css': _CSS, 'workspace.css': _CSS, 'sessions-grid.css': _CSS,
         'ui-state.js': _JS, 'app.js': _JS, 'updates.js': _JS, 'workspace.js': _JS,
         'workspace-font.woff2': 'font/woff2'}
REQUIRED = (PAGE, *TYPES)
# The page may load only its own files. Its first view and failure guard are the two inline blocks of index.html,
# allowed by the digest of exactly their text; every other inline script or style stays refused.
_POLICY = ("default-src 'self'; script-src 'self'%s; style-src 'self'%s; connect-src 'self'; "
           "img-src 'self' data:; base-uri 'none'; frame-ancestors 'none'; form-action 'none'")
POLICY = _POLICY % ('', '')


class Incomplete(Exception):
    """Carries only the plain name of a file listed above, never its folder or the system's message."""
    def __init__(self, name):
        self.name = name
        super().__init__(name)


def page_policy(html):
    """The policy of one document: its single <style> and single <script> block, by SHA-256."""
    digests = []
    for tag in ('script', 'style'):
        blocks = re.findall('<%s>(.*?)</%s>' % (tag, tag), html, re.S)
        if len(blocks) != 1:
            raise ValueError('exactly one inline %s block is expected' % tag)
        digests.append(" 'sha256-%s'" % base64.b64encode(hashlib.sha256(blocks[0].encode('utf-8')).digest()).decode('ascii'))
    return _POLICY % tuple(digests)


def load(folder=None):
    """Every required file by name, or Incomplete with the first one that is missing, unreadable or cut short."""
    folder, result = Path(folder or WEB), {}
    for name in REQUIRED:
        try:
            data = (folder / name).read_bytes()
            if name == PAGE:
                # Browsers hash inline blocks after turning CRLF into LF.
                data = data.replace(b'\r\n', b'\n')
                page_policy(data.decode('utf-8'))
                whole = data.rstrip().endswith(b'</html>')
            elif name.endswith('.js'):
                data = data.replace(b'\r\n', b'\n')
                digest = base64.b64encode(hashlib.sha256(data).digest())
                tag = b'<script src="/%s" integrity="sha256-%s" defer></script>' % (name.encode('ascii'), digest)
                whole = bool(data) and result[PAGE].count(tag) == 1
            else:
                # The last rule of each stylesheet; the page checks the same mark after the transfer.
                whole = bool(data) and (not name.endswith('.css') or data.rstrip().endswith(b':root{--loaded-%s:1}' % name[:-4].encode('ascii')))
        except (OSError, ValueError):
            raise Incomplete(name) from None
        if not whole:
            raise Incomplete(name)
        result[name] = data
    return result


_REPAIR = '''<!doctype html>
<html lang="%(lang)s" data-boot="failed">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <meta name="color-scheme" content="dark">
  <title>Roodof</title>
  <style>
html{background:#101012;color-scheme:dark}
body{margin:0;min-height:100vh;box-sizing:border-box;padding:24px;display:grid;place-content:center;justify-items:center;gap:14px;background:#101012;color:#b0b0bb;font:14px/1.6 'Segoe UI Variable Text','Segoe UI',system-ui,sans-serif;text-align:center}
h1,p{margin:0;max-width:52ch}
h1{font-size:16px;color:#ececf1}
code{font:13px/1.6 Consolas,monospace;color:#ececf1}
button{min-height:36px;padding:0 16px;border:1px solid #4a4a55;border-radius:6px;background:#1d1d21;color:#ececf1;font:600 13px/1.4 'Segoe UI',system-ui,sans-serif;cursor:pointer}
button:focus-visible{outline:2px solid #d97757;outline-offset:3px}
  </style>
</head>
<body>
  <main role="alert"><h1>%(title)s</h1><p>%(part)s <code>%(name)s</code></p><p>%(retry_note)s</p><p>%(repair)s</p></main>
  <button id="boot-retry" type="button" autofocus>%(retry)s</button>
  <script>document.getElementById('boot-retry').addEventListener('click',()=>location.reload());</script>
</body>
</html>
'''


def repair_page(name, lang):
    """A complete document of its own: it needs none of the files that can be missing."""
    from .i18n import say
    words = {key: say(lang, 'repair.' + key) for key in ('title', 'part', 'retry_note', 'repair', 'retry')}
    return _REPAIR % dict(words, lang=lang, name=name if name in REQUIRED else '')
