"""One desktop per Windows session and installation, across version switches.

The OS releases the gate on exit, even after a crash. Only a native window
handle and its process ID are shared. No port, access URL or workspace data.
"""
import hashlib
import mmap
import os
from pathlib import Path
import struct
from contextlib import contextmanager

from .native_window import close_gate, focus as _focus, open_gate

_WINDOW = struct.Struct('<IQ')


def _name(root):
    # The launcher and the detached updater both supply the stable install
    # root. The current version's subdirectory and selected profile can change.
    canonical = os.path.normcase(os.path.realpath(root))
    return 'Local\\Roodof.Desktop.' + hashlib.sha256(os.fsencode(canonical)).hexdigest()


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
    gate, exists = open_gate(name)
    try:
        # Only the existence of the named object matters. The first launch
        # keeps its handle through profile changes and normal shutdown.
        with mmap.mmap(-1, _WINDOW.size, tagname=name + '.window') as slot:
            if exists:
                _focus(*_WINDOW.unpack(slot[:]))
                yield False
            elif _switch_in_progress(Path(root)):
                yield False
            else:
                target = Target(slot)
                target.clear()
                yield target
    finally:
        close_gate(gate)
