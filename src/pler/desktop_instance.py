"""One desktop per Windows session and installation, across version switches.

The OS releases the gate on exit, even after a crash. Only a native window
handle and its process ID are shared. No port, access URL or workspace data.
"""
import ctypes as c
import hashlib
import mmap
import os
from pathlib import Path
import struct
from contextlib import contextmanager

_WINDOW = struct.Struct('<IQ')
_ALREADY_EXISTS = 183


def _name(root):
    # The launcher and the detached updater both supply the stable install
    # root. The current version's subdirectory and selected profile can change.
    canonical = os.path.normcase(os.path.realpath(root))
    return 'Local\\Roodof.Desktop.' + hashlib.sha256(os.fsencode(canonical)).hexdigest()


def _focus(pid, hwnd):
    if not pid or not hwnd:
        return  # The first window is still loading and will show itself.
    user = c.WinDLL('user32', use_last_error=True)
    user.GetWindowThreadProcessId.argtypes = [c.c_void_p, c.POINTER(c.c_ulong)]
    actual = c.c_ulong()
    if not user.GetWindowThreadProcessId(hwnd, c.byref(actual)) or actual.value != pid:
        return
    handle = c.c_void_p(hwnd)
    if user.IsIconic(handle):
        user.ShowWindowAsync(handle, 9)  # SW_RESTORE preserves maximized placement.
    elif not user.IsWindowVisible(handle):
        user.ShowWindowAsync(handle, 5)  # SW_SHOW
    if user.SetForegroundWindow(handle) and user.GetForegroundWindow() == hwnd:
        return
    # Windows can reserve keyboard focus for another application. Raise the
    # requested window visually without taking keyboard input or moving it.
    ex_style, topmost = -20, 0x0008
    if not user.GetWindowLongW(handle, ex_style) & topmost:
        flags = 0x0001 | 0x0002 | 0x0010 | 0x4000  # no size/move/activate, async
        if user.SetWindowPos(handle, c.c_void_p(-1), 0, 0, 0, 0, flags):
            # Return immediately to the normal window group, at its front.
            user.SetWindowPos(handle, c.c_void_p(-2), 0, 0, 0, 0, flags)
    user.FlashWindow(handle, True)


class Target:
    def __init__(self, slot):
        self.slot = slot

    def publish(self, pid, hwnd):
        self.slot[:] = _WINDOW.pack(pid, hwnd)

    def clear(self):
        self.publish(0, 0)


def _switch_in_progress(root):
    # During the short gap after the UI exits the update worker owns the
    # restart. A normal shortcut must not race it to create the next window.
    from .updates import update_guard, handoff_stage, recover_guard, UpdateError
    guard = update_guard(root)
    if not guard.exists() or handoff_stage(root):
        return False
    try:
        recover_guard(root, guard, reclaim=False)
    except UpdateError as error:
        return error.code == 'busy_installation'
    except (OSError, ValueError):
        pass
    return False


@contextmanager
def claim(root=None):
    """Yield False for a forwarded launch, or the owner's window slot."""
    if os.name != 'nt':
        yield None
        return
    if root is None:
        root = os.environ.get('PLER_INSTALL_ROOT') or Path(__file__).resolve().parents[2]
    name = _name(root)
    kernel = c.WinDLL('kernel32', use_last_error=True)
    create = kernel.CreateMutexW
    create.argtypes = [c.c_void_p, c.c_int, c.c_wchar_p]
    create.restype = c.c_void_p
    c.set_last_error(0)
    gate = create(None, False, name)
    status = c.get_last_error()
    if not gate:
        raise c.WinError(status)
    try:
        # Only the existence of the named object matters. The first launch
        # keeps its handle through profile changes and normal shutdown.
        with mmap.mmap(-1, _WINDOW.size, tagname=name + '.window') as slot:
            if status == _ALREADY_EXISTS:
                _focus(*_WINDOW.unpack(slot[:]))
                yield False
            elif _switch_in_progress(Path(root)):
                yield False
            else:
                target = Target(slot)
                target.clear()
                yield target
    finally:
        kernel.CloseHandle(c.c_void_p(gate))
