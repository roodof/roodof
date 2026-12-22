"""The only native calls behind "one desktop per installation": a named gate and raising a known window.

desktop_instance.py decides; this file only asks Windows. tests/test_trust.py pins every library, function and ctypes
name used here, so nothing else can be reached through this exception.
"""
import ctypes as c

_ALREADY_EXISTS = 183


def open_gate(name):
    """A named object that exists while any process holds it. Returns its handle and whether it existed before."""
    kernel = c.WinDLL('kernel32', use_last_error=True)
    kernel.CreateMutexW.argtypes = [c.c_void_p, c.c_int, c.c_wchar_p]
    kernel.CreateMutexW.restype = c.c_void_p
    c.set_last_error(0)
    gate = kernel.CreateMutexW(None, False, name)
    status = c.get_last_error()
    if not gate:
        raise c.WinError(status)
    return gate, status == _ALREADY_EXISTS


def close_gate(gate):
    kernel = c.WinDLL('kernel32', use_last_error=True)
    kernel.CloseHandle(c.c_void_p(gate))


def focus(pid, hwnd):
    """Bring one window to the front, only if it still belongs to the process that published it."""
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
