"""Own the bundled window; credentials stay out of command arguments and files."""
import os
from pathlib import Path
import subprocess
import tempfile
import threading
import time

from .paths import cache_folder


def executable_path():
    return Path(__file__).resolve().parents[2] / 'desktop' / 'PLER-Desktop.exe'


class Window:
    def __init__(self, server):
        executable = executable_path()
        if not executable.is_file():
            raise OSError('The desktop window is missing. Extract the complete desktop package.')
        self.session = tempfile.TemporaryDirectory(prefix='pler-desktop-')
        self.control = Path(self.session.name)
        (self.control / 'running').write_text('1', encoding='ascii')
        env = os.environ.copy()
        # The first start of an updated version ends at once when it fails, so that the updater can return to the
        # previous one. That previous version ('rolled_back') starts like any other and explains its problems.
        trial = env.get('PLER_UPDATE_RESULT') == 'updated' and bool(env.get('PLER_UPDATE_STAGE'))
        for name in ('ELECTRON_RUN_AS_NODE', 'NODE_OPTIONS', 'NODE_PATH', 'PLER_DESKTOP_TRIAL',
                     'PLER_UPDATE_STAGE', 'PLER_UPDATE_NONCE', 'PLER_UPDATE_RESULT'):
            env.pop(name, None)
        if trial:
            env['PLER_DESKTOP_TRIAL'] = '1'
        # Windows GUI Electron does not inherit stdin reliably. A process-private environment
        # carries the credential; the temporary directory holds only nonsecret lifetime markers.
        env.update(PLER_DESKTOP_URL=server.access_url, PLER_DESKTOP_SESSION=str(self.control),
                   PLER_DESKTOP_PARENT=str(os.getpid()))
        # Window geometry, language and bounded view choices; kept with Roodof's local data.
        folder = cache_folder()
        if folder is not None:
            env['PLER_DESKTOP_STATE'] = str(folder / 'desktop-window.json')
        server.desktop_ready = threading.Event()
        try:
            self.process = subprocess.Popen(
                [str(executable)], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL, env=env,
                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        except OSError:
            self.session.cleanup()
            raise
        threading.Thread(target=self._watch, args=(server,), daemon=True).start()
        threading.Thread(target=self._ready, args=(server,), daemon=True).start()

    def _ready(self, server):
        # A window whose page failed to open stays without this marker until a retry in it succeeds.
        # The updater applies its own deadline, so waiting here never reports a failed start as ready.
        quick = time.monotonic() + 30
        while self.process.poll() is None:
            ready = self.control / 'ready'
            if ready.is_file():
                if getattr(server, 'desktop_instance', None) is not None:
                    try:
                        hwnd = int(ready.read_text(encoding='ascii'))
                        if 0 < hwnd < 2**32:
                            server.desktop_instance.publish(self.process.pid, hwnd)
                    except (OSError, ValueError):
                        pass  # The window may have closed during startup.
                server.desktop_ready.set()
                return
            time.sleep(.1 if time.monotonic() < quick else 1)

    def _watch(self, server):
        self.process.wait()
        server.shutdown()

    def explained(self):
        """True once the window itself told the person what went wrong."""
        return (self.control / 'explained').is_file()

    def close(self):
        (self.control / 'running').unlink(missing_ok=True)
        try:
            self.process.wait(timeout=8)
        except subprocess.TimeoutExpired:
            self.process.terminate()
            self.process.wait(timeout=5)
        finally:
            self.session.cleanup()
