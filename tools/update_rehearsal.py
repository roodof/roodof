"""Rehearse an in-app update on this Windows computer with throwaway packages, never the installed application.

    python tools/update_rehearsal.py prepare ROOT --runtime PYTHON --compiler CSC --desktop-runtime ELECTRON [--base ZIP]
    python tools/update_rehearsal.py hold ROOT               keep the private desktop until standard input closes
    python tools/update_rehearsal.py start ROOT              open Roodof.exe there and end with its exit code
    python tools/update_rehearsal.py windows ROOT            list the windows of programs started from ROOT, as JSON
    python tools/update_rehearsal.py minimize|close ROOT HWND
    python tools/update_rehearsal.py press ROOT HWND BUTTON  choose a button of a message box by its number (0 = first)
    python tools/update_rehearsal.py picture ROOT HWND FILE  save what a window shows (needs Pillow)

`prepare` builds from the working tree: the current version, a next version whose interface stops while it opens, and
a good one after it. With --base an extracted released package is the starting point instead of the current version.
The release checks stay on. Every package here trusts one key that is generated for this run, signs the two releases
and is then forgotten; the real key file, feed and private key are not used. Only the download is replaced: the
starting version reads the signed feed and the packages from ROOT/feed. The window opens a local debugging port, so
that frontend/verify-update-desktop.mjs can use the real interface. ROOT/environment.json points every data folder
into ROOT. Records are invented (tools/review_fixture.py).

The windows open on a private Windows desktop: they do not appear in front of the person at this computer, and that
person's clicks do not change the result. Only the focus cannot be judged there; --visible uses the normal desktop.
"""
import argparse
import base64
import ctypes
from ctypes import wintypes
from datetime import datetime, timedelta, timezone
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import zipfile

PRODUCT = Path(__file__).resolve().parent.parent
TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(PRODUCT/'src'))
LOCAL_DOWNLOAD = '''import hashlib
from pathlib import Path
from pler import updates
def local(url,limit,destination=None,expected=None,progress=None,cancel=None):
    data=(Path(%r)/url.rsplit('/',1)[1]).read_bytes()
    if len(data)>limit or expected is not None and len(data)!=expected:raise updates.UpdateError('package_size')
    if destination is None:return data
    destination.write(data)
    if progress:progress(len(data))
    return hashlib.sha256(data).hexdigest()
start=updates.Manager.__init__
start.__defaults__=tuple(local if value is updates.fetch else value for value in start.__defaults__)
import runpy
runpy.run_path(str(Path(__file__).with_name('packaged_start.py')), run_name='__main__')
'''


def tool(name):
    spec = importlib.util.spec_from_file_location(name, TOOLS/(name + '.py'))
    module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    return module


def edit(path, old, new):
    text = path.read_text('utf-8')
    if text.count(old) != 1:
        raise SystemExit('Unexpected content in ' + path.name)
    path.write_text(text.replace(old, new), 'utf-8')


def trust(app, keys):
    (app/'pler/update_keys.json').write_text(json.dumps(dict(format=1, keys=keys)), 'utf-8')


def debugged(main):
    edit(main, "app.setName('Roodof');", "app.setName('Roodof');\napp.commandLine.appendSwitch('remote-debugging-port', '0');")


def prepare(args):
    from pler import __version__, update_crypto, updates
    fixture, signer = tool('review_fixture'), tool('update_release')
    root = args.root.resolve()
    fixture.prepare(root)
    for name in ('feed', 'build', 'roaming', 'local', 'tmp', 'program'):
        (root/name).mkdir()
    fixture.records(root, datetime.now(timezone.utc).replace(microsecond=0))
    private, public = signer.generate()
    keys = {update_crypto.key_id(public): public}
    major, minor, patch = map(int, __version__.split('.'))
    broken, good = ('%d.%d.%d' % (major, minor, patch + step) for step in (1, 2))
    running = []
    for release in ([] if args.base else [__version__]) + [broken, good]:
        source = root/'build'/('source-' + release)
        for name in ('src/pler', 'tools', 'desktop', 'assets'):
            shutil.copytree(PRODUCT/name, source/name, ignore=shutil.ignore_patterns('node_modules', '__pycache__', '*.pyc'))
        edit(source/'src/pler/__init__.py', "'" + __version__ + "'", "'" + release + "'")
        trust(source/'src', keys)
        debugged(source/'desktop/main.cjs')
        if release == broken:
            # Complete on disk, so every check before the switch passes. The interface stops while it opens.
            # Keep the built scripts intact. Fail the trial page's final consistency check.
            edit(source/'src/pler/web/index.html', "else settle(consistent()?'ready':'failed');",
                 "else settle('failed','workspace.js');")
        running.append(subprocess.Popen([sys.executable, '-B', str(source/'tools/build_windows_portable.py'), '--runtime', str(args.runtime),
            '--compiler', str(args.compiler), '--desktop-runtime', str(args.desktop_runtime), '--channel', 'early-beta',
            '--output', str(root/'build'/('PLER-%s-windows-x64' % release))], stdout=subprocess.DEVNULL))
    if any([process.wait() for process in running]):
        raise SystemExit('A rehearsal package could not be built.')
    now = datetime.now(timezone.utc).replace(microsecond=0)
    for release in (broken, good):
        package = root/'build'/('PLER-%s-windows-x64.zip' % release)
        data = package.read_bytes()
        payload = dict(format=1, product='pler', channel='early-beta', platform='windows-x64', version=release, published_at=now.isoformat(),
                       expires_at=(now + timedelta(days=1)).isoformat(), url=updates.ORIGIN + '/downloads/' + package.name,
                       sha256=hashlib.sha256(data).hexdigest(), size=len(data), compatibility=dict(updates.COMPATIBILITY),
                       notes=dict(en='Rehearsal', tr='Deneme'))
        _, signature = signer.sign(private, updates.canonical(payload))
        (root/'feed'/('early-beta-%s.json' % release)).write_bytes(updates.canonical(dict(
            payload=payload, key_id=next(iter(keys)), signature=base64.b64encode(signature).decode('ascii'))))
        package.replace(root/'feed'/package.name)
    program = root/'program/Roodof'
    if args.base:
        with zipfile.ZipFile(args.base) as bundle:
            bundle.extractall(root/'program')
        next(path for path in (root/'program').iterdir() if path.is_dir()).rename(program)
        trust(program/'app', keys); debugged(program/'desktop/resources/app/main.cjs')
    else:
        (root/'build'/('PLER-%s-windows-x64' % __version__)).rename(program)
    # The package's own start script still runs; only the address of the downloads is local.
    (program/'app/start.py').replace(program/'app/packaged_start.py')
    (program/'app/start.py').write_text(LOCAL_DOWNLOAD % str(root/'feed'), 'utf-8')
    current = json.loads((program/'manifest.json').read_text('utf-8'))['version']
    shutil.rmtree(root/'build')
    environment = dict(PLER_CACHE_DIR=str(root/'cache'), CLAUDE_CONFIG_DIR=str(root/'claude'), CODEX_HOME=str(root/'codex'),
                       USERPROFILE=str(root/'home'), HOME=str(root/'home'), APPDATA=str(root/'roaming'), LOCALAPPDATA=str(root/'local'),
                       TEMP=str(root/'tmp'), TMP=str(root/'tmp'))
    (root/'environment.json').write_text(json.dumps(dict(environment=environment, current=current, broken=broken, good=good)), 'utf-8')
    print(json.dumps(dict(current=current, broken=broken, good=good)))


class Startup(ctypes.Structure):
    _fields_ = [('cb', wintypes.DWORD), ('reserved', wintypes.LPWSTR), ('desktop', wintypes.LPWSTR), ('title', wintypes.LPWSTR)] + [
        (name, wintypes.DWORD) for name in ('x', 'y', 'width', 'height', 'columns', 'rows', 'fill', 'flags')] + [
        ('show', wintypes.WORD), ('more', wintypes.WORD), ('data', ctypes.c_void_p), ('input', wintypes.HANDLE), ('output', wintypes.HANDLE), ('error', wintypes.HANDLE)]


class Started(ctypes.Structure):
    _fields_ = [('process', wintypes.HANDLE), ('thread', wintypes.HANDLE), ('pid', wintypes.DWORD), ('tid', wintypes.DWORD)]


def desktop_name(root):
    return 'roodof-rehearsal-' + hashlib.sha256(str(root).casefold().encode('utf-8')).hexdigest()[:12]


def desktop(root, create=False):
    """Move this thread to the private desktop of ROOT, when there is one."""
    user = ctypes.WinDLL('user32', use_last_error=True)
    for function in (user.CreateDesktopW, user.OpenDesktopW):
        function.restype = wintypes.HANDLE
    user.CreateDesktopW.argtypes = (wintypes.LPCWSTR, wintypes.LPCWSTR, ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p)
    user.SetThreadDesktop.argtypes = (wintypes.HANDLE,)
    handle = (user.CreateDesktopW(desktop_name(root), None, None, 0, 0x10000000, None) if create else
              user.OpenDesktopW(desktop_name(root), 0, False, 0x10000000))
    if handle and not user.SetThreadDesktop(handle):
        raise ctypes.WinError(ctypes.get_last_error())
    return handle


def start(root, visible):
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    if not visible and not desktop(root):
        raise SystemExit('Run hold first.')
    values = {name: value for name, value in os.environ.items() if not name.upper().startswith(('PLER_', 'ROODOF_', 'ELECTRON_', 'NODE_'))}
    values.update(json.loads((root/'environment.json').read_text('utf-8'))['environment'])
    block = ctypes.create_unicode_buffer('\0'.join(name + '=' + value for name, value in sorted(values.items(), key=lambda item: item[0].upper())) + '\0\0')
    program = root/'program/Roodof'
    startup, started = Startup(cb=ctypes.sizeof(Startup), desktop=None if visible else 'winsta0\\' + desktop_name(root)), Started()
    if not kernel.CreateProcessW(str(program/'Roodof.exe'), ctypes.create_unicode_buffer('"%s"' % (program/'Roodof.exe')), None, None, False,
                                 0x400, block, str(program), ctypes.byref(startup), ctypes.byref(started)):
        raise ctypes.WinError(ctypes.get_last_error())
    kernel.WaitForSingleObject(wintypes.HANDLE(started.process), 0xffffffff)
    code = wintypes.DWORD(); kernel.GetExitCodeProcess(wintypes.HANDLE(started.process), ctypes.byref(code))
    raise SystemExit(code.value)


def windows(root):
    """Visible top-level windows whose program lies in ROOT: identity, state and whether Windows gave them the focus.
    `application` tells a window of its own from a tooltip, menu or shadow, which are windows to Windows as well."""
    user, kernel = ctypes.WinDLL('user32'), ctypes.WinDLL('kernel32')
    user.GetForegroundWindow.restype = user.GetWindow.restype = wintypes.HWND
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.QueryFullProcessImageNameW.argtypes = (wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD))
    kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
    user.SendMessageTimeoutW.argtypes = (wintypes.HWND, wintypes.UINT, wintypes.WPARAM, ctypes.c_void_p, wintypes.UINT, wintypes.UINT, ctypes.c_void_p)
    found, front = [], user.GetForegroundWindow()
    callback = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def text(hwnd):
        value = ctypes.create_unicode_buffer(2000)
        user.SendMessageTimeoutW(hwnd, 0x000D, 2000, value, 2, 500, None)
        return value.value

    @callback
    def each(hwnd, _):
        if user.IsWindowVisible(hwnd):
            pid, size, name = wintypes.DWORD(), wintypes.DWORD(1024), ctypes.create_unicode_buffer(1024)
            user.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            handle = kernel.OpenProcess(0x1000, False, pid.value)
            if handle:
                ok = kernel.QueryFullProcessImageNameW(handle, 0, name, ctypes.byref(size)); kernel.CloseHandle(handle)
                if ok and Path(name.value).is_relative_to(root):
                    kind, words = ctypes.create_unicode_buffer(100), []
                    user.GetClassNameW(hwnd, kind, 100)
                    if kind.value == '#32770':
                        @callback
                        def child(item, _):
                            if text(item): words.append(text(item))
                            return True
                        user.EnumChildWindows(hwnd, child, 0)
                    found.append(dict(hwnd=hwnd, pid=pid.value, program=Path(name.value).relative_to(root).as_posix(), title=text(hwnd), kind=kind.value,
                                      words=words, minimized=bool(user.IsIconic(hwnd)), foreground=hwnd == front,
                                      application=not user.GetWindow(hwnd, 4) and not user.GetWindowLongW(hwnd, -20) & 0x80))
        return True
    user.EnumWindows(each, 0)
    return found


def picture(hwnd, file):
    """PrintWindow draws a window that is covered or on another desktop."""
    from PIL import Image
    user, gdi = ctypes.WinDLL('user32'), ctypes.WinDLL('gdi32')
    for function in (user.GetWindowDC, gdi.CreateCompatibleDC, gdi.CreateCompatibleBitmap, gdi.SelectObject):
        function.restype = wintypes.HANDLE
    user.SetProcessDPIAware()
    box = wintypes.RECT(); user.GetWindowRect(wintypes.HWND(hwnd), ctypes.byref(box))
    width, height = box.right - box.left, box.bottom - box.top
    screen = wintypes.HANDLE(user.GetWindowDC(wintypes.HWND(hwnd)))
    memory = wintypes.HANDLE(gdi.CreateCompatibleDC(screen)); bitmap = wintypes.HANDLE(gdi.CreateCompatibleBitmap(screen, width, height))
    gdi.SelectObject(memory, bitmap); user.PrintWindow(wintypes.HWND(hwnd), memory, 2)
    header = (ctypes.c_uint32*10)(40, width, 2**32 - height, 1 | 32 << 16, 0, 0, 0, 0, 0, 0)
    data = ctypes.create_string_buffer(width*height*4)
    gdi.GetDIBits(memory, bitmap, 0, height, data, header, 0)
    Image.frombuffer('RGB', (width, height), data.raw, 'raw', 'BGRX', 0, 1).save(file)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('action', choices=('prepare', 'hold', 'start', 'windows', 'minimize', 'close', 'press', 'picture'))
    parser.add_argument('root', type=Path)
    parser.add_argument('hwnd', type=int, nargs='?')
    parser.add_argument('extra', nargs='?')
    parser.add_argument('--visible', action='store_true')
    for name in ('--runtime', '--compiler', '--desktop-runtime', '--base'):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    if args.action == 'prepare':
        return prepare(args)
    root = args.root.resolve()
    if args.action == 'start':
        return start(root, args.visible)
    if not args.visible:
        handle = desktop(root, args.action == 'hold')
        if args.action == 'hold':
            print('ready' if handle else 'failed', flush=True)
            sys.stdin.read()
            return
    if args.action != 'windows':
        if args.hwnd not in [item['hwnd'] for item in windows(root)]:
            raise SystemExit('That window does not belong to a program in ROOT.')
        if args.action == 'picture':
            return picture(args.hwnd, args.extra)
        # Minimize and close as the title bar would; a message box chooses its button through its own message.
        message = {'minimize': (0x0112, 0xF020), 'close': (0x0010, 0)}.get(args.action) or (0x0466, 100 + int(args.extra))
        ctypes.WinDLL('user32').PostMessageW(wintypes.HWND(args.hwnd), message[0], wintypes.WPARAM(message[1]), wintypes.LPARAM(0))
        return
    print(json.dumps(windows(root)))


if __name__ == '__main__':
    main()
