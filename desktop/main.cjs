'use strict';
const { app, BrowserWindow, dialog, shell, session, nativeTheme, screen, Notification, ipcMain } = require('electron');
const { randomUUID } = require('node:crypto');
const { accessURL, localURL, externalURL, pageReady } = require('./policy.cjs');
const windowState = require('./window-state.cjs');
const { normalizeView } = require('./view-preferences.cjs');

app.setName('Roodof');
nativeTheme.themeSource = 'dark';
let window;
const fs = require('node:fs');
const path = require('node:path');
// One taskbar identity: the running window, a pinned button and Start shortcuts group as Roodof.
const APP_ID = 'PLER.Desktop';
// Notifications need a Start shortcut carrying this ID and toast CLSID. A fixed CLSID matches the
// shortcut PLER-Setup writes; otherwise Electron makes a random one each run and its own extra shortcut.
const TOAST_CLSID = '{1322F0A3-7DC3-4840-9336-2EFD311DF888}';
if (process.platform === 'win32') {
  app.setAppUserModelId(APP_ID);
  if (typeof app.setToastActivatorCLSID === 'function') app.setToastActivatorCLSID(TOAST_CLSID);
}
const iconFile = path.join(__dirname, 'pler.ico');
const icon = fs.existsSync(iconFile) ? iconFile : undefined;

// A pinned taskbar button must start the stable PLER.exe launcher, never this inner window
// process (it needs a private session from the launcher). The topmost launcher within a few
// folders is used, so an updated version inside the installation still pins the stable one.
function launcherPath() {
  let found = null, folder = path.dirname(process.execPath);
  for (let level = 0; level < 4; level += 1) {
    folder = path.dirname(folder);
    const named = path.join(folder, 'Roodof.exe');
    const candidate = fs.existsSync(named) ? named : path.join(folder, 'PLER.exe');
    if (fs.existsSync(candidate)) found = candidate;
  }
  return found;
}
const control = process.env.PLER_DESKTOP_SESSION;
const parent = Number(process.env.PLER_DESKTOP_PARENT);
const startup = process.env.PLER_DESKTOP_URL;
const stateFile = process.env.PLER_DESKTOP_STATE;
delete process.env.PLER_DESKTOP_URL;
delete process.env.PLER_DESKTOP_STATE;
delete process.env.PLER_DESKTOP_SESSION;
delete process.env.PLER_DESKTOP_PARENT;
// Set for the first start of an updated version: a failure must return to the previous version at once instead of
// waiting for an answer to a dialog. The version returned to is a normal start and explains its problems.
const trial = process.env.PLER_DESKTOP_TRIAL === '1';
delete process.env.PLER_DESKTOP_TRIAL;
const timeout = setTimeout(fail, 30000);

// Used only when no page can explain the problem. It names no folder, address or system message.
const WORDS = {
  en: { title: 'Roodof could not open its window.', missing: 'The interface did not arrive.', crashed: 'The interface stopped unexpectedly.',
    repair: 'Your records and settings were not changed. If this repeats, close Roodof and run the installer again or extract the complete package into a new folder.',
    retry: 'Try again', close: 'Close' },
  tr: { title: 'Roodof penceresi açılamadı.', missing: 'Arayüz yüklenemedi.', crashed: 'Arayüz beklenmedik biçimde durdu.',
    repair: 'Kayıtların ve ayarların değiştirilmedi. Tekrarlanırsa Roodof’u kapat, kurulum dosyasını yeniden çalıştır veya paketin tamamını yeni bir klasöre çıkar.',
    retry: 'Yeniden dene', close: 'Kapat' }
};
let words = null, asking = false, closed = false;
const explained = path.join(control || '', 'explained');

// Tells the launcher that the person has already read what went wrong, so it adds no second message.
function setExplained(on) {
  try { if (on) fs.writeFileSync(explained, '1'); else fs.rmSync(explained, { force: true }); } catch {}
}

// Only a click starts another attempt. The box is asynchronous: this process still notices when its owner stops.
async function explain(reason, retry) {
  if (closed || asking) return;
  if (trial) { app.exit(1); return; }
  asking = true;
  const text = words || WORDS[app.getLocale().startsWith('tr') ? 'tr' : 'en'];
  setExplained(true);
  const { response } = await dialog.showMessageBox({ type: 'error', title: 'Roodof', message: text.title,
    detail: text[reason] + '\n' + text.repair, buttons: retry ? [text.retry, text.close] : [text.close],
    defaultId: 0, cancelId: retry ? 1 : 0, noLink: true });
  asking = false;
  if (retry && response === 0 && !closed) retry(); else app.exit(1);
}

function fail() {
  clearTimeout(timeout);
  if (closed) return;
  if (app.isReady()) { explain('missing').catch(() => app.exit(1)); return; }
  app.exit(1);
}

async function open(value) {
  const url = accessURL(value);
  await app.whenReady();
  const isolated = session.fromPartition('pler-' + randomUUID());
  isolated.setPermissionRequestHandler((_contents, _permission, callback) => callback(false));
  isolated.setPermissionCheckHandler(() => false);
  isolated.webRequest.onBeforeRequest((details, callback) => {
    const permitted = localURL(details.url, url.origin) ||
      details.url.startsWith('blob:' + url.origin + '/') || details.url.startsWith('data:');
    callback({ cancel: !permitted });
  });
  // Size, position and language from the last run; the address and its key are never stored.
  const remembered = windowState.read(stateFile, screen.getAllDisplays().map(display => display.workArea));
  words = WORDS[remembered.lang || (app.getLocale().startsWith('tr') ? 'tr' : 'en')];
  // On Windows the system title bar becomes part of the dark app; the page leaves room for its buttons.
  const titleBar = process.platform === 'win32'
    ? { titleBarStyle: 'hidden', titleBarOverlay: { color: '#101012', symbolColor: '#b0b0bb', height: 36 } } : {};
  window = new BrowserWindow({
    title: 'Roodof', width: remembered.width, height: remembered.height, x: remembered.x, y: remembered.y,
    minWidth: windowState.LIMITS.minWidth, minHeight: windowState.LIMITS.minHeight, ...titleBar, icon,
    backgroundColor: '#101012', show: false, autoHideMenuBar: true,
    webPreferences: { session: isolated, preload: path.join(__dirname, 'preload.cjs'), nodeIntegration: false, contextIsolation: true,
      sandbox: true, webSecurity: true, webviewTag: false, devTools: false }
  });
  window.setMenu(null);
  require('./source-folders.cjs').install({ ipcMain, dialog, window, origin: url.origin });
  require('./recovery-folders.cjs').install({ ipcMain, dialog, window, origin: url.origin });
  const launcher = process.platform === 'win32' ? launcherPath() : null;
  if (launcher) {
    window.setAppDetails({ appId: APP_ID, appIconPath: icon || launcher, appIconIndex: 0,
      relaunchCommand: '"' + launcher + '"', relaunchDisplayName: 'Roodof' });
  }
  window.webContents.on('will-navigate', (event, target) => {
    if (!localURL(target, url.origin)) {
      event.preventDefault();
      if (externalURL(target)) shell.openExternal(target).catch(() => {});
    }
  });
  window.webContents.on('will-redirect', (event, target) => {
    if (!localURL(target, url.origin)) event.preventDefault();
  });
  // Help reads beside the workspace. Its links stay in that one window; going back to the usage page
  // closes it and returns to the page that is still open, with its focus and unsaved input.
  let help = null;
  const usagePage = target => { try { return new URL(target).pathname === '/'; } catch { return false; } };
  window.webContents.setWindowOpenHandler(({ url: target }) => {
    if (localURL(target, url.origin)) {
      if (help && !help.isDestroyed()) {
        help.loadURL(target).catch(() => {});
        if (help.isMinimized()) help.restore();
        help.focus();
        return { action: 'deny' };
      }
      const child = new BrowserWindow({ parent: window, width: 900, height: 750, icon,
        title: 'Roodof', backgroundColor: '#101012', autoHideMenuBar: true, webPreferences: { session: isolated, nodeIntegration: false,
          contextIsolation: true, sandbox: true, webSecurity: true, devTools: false } });
      child.setMenu(null);
      child.webContents.setWindowOpenHandler(() => ({ action: 'deny' }));
      help = child;
      child.on('closed', () => { if (help === child) help = null; });
      child.webContents.on('will-navigate', (event, dest) => {
        if (!localURL(dest, url.origin)) event.preventDefault();
        else if (usagePage(dest)) {
          event.preventDefault();
          child.close();
          if (!window.isDestroyed()) { window.focus(); window.webContents.focus(); }
        }
      });
      child.webContents.on('will-redirect', (event, dest) => {
        if (!localURL(dest, url.origin)) event.preventDefault();
      });
      child.loadURL(target).catch(() => child.close());
    } else if (externalURL(target)) shell.openExternal(target).catch(() => {});
    return { action: 'deny' };
  });
  if (remembered.maximized) window.maximize();
  let language = remembered.lang, toured = remembered.tour, view = remembered.view, saved = false;
  // On close, collect language, tour and bounded view choices, then save and close for real.
  // A page that does not answer within 600 ms closes anyway with what is already known.
  window.on('close', event => {
    if (saved) return;
    event.preventDefault();
    let finished = false;
    const finish = () => {
      if (finished) return; finished = true; saved = true;
      windowState.write(stateFile, window.getNormalBounds(), window.isMaximized(), language, toured, view);
      window.destroy();
    };
    const timer = setTimeout(finish, 600);
    window.webContents.executeJavaScript('({lang:document.documentElement.lang,tour:document.documentElement.dataset.tourSeen==="1",view:typeof window.plerGetViewPreferences==="function"?window.plerGetViewPreferences():null})')
      .then(value => { if (value?.lang === 'en' || value?.lang === 'tr') language = value.lang; toured = toured || value?.tour === true; if (value?.view) view = normalizeView(value.view); })
      .catch(() => {}).finally(() => { clearTimeout(timer); finish(); });
  });
  window.once('ready-to-show', () => { window.show(); window.focus(); });
  window.on('closed', () => { closed = true; if (asking) app.exit(0); else app.quit(); });
  // The page reads ?lang= before its own saved choice; the remembered language survives the fresh session.
  const first = new URL(url.href);
  const query = new URLSearchParams();
  if (remembered.lang) query.set('lang', remembered.lang);
  if (remembered.tour) query.set('tour', 'seen');
  if (remembered.view) query.set('view', JSON.stringify(remembered.view));
  first.search = query.toString() ? '?' + query : '';
  // A page that could not start shows its own error with a retry and is not reported as ready.
  let following = false;
  const load = () => { window.loadURL(first.href).catch(() => {}); };  // pageReady receives the outcome as events
  const follow = async () => {
    following = true;
    await pageReady(window.webContents, load, {
      onFailed: () => { if (trial) app.exit(1); else setExplained(true); },
      onAbsent: reason => explain(reason, load)
    });
    following = false;
    setExplained(false);
  };
  // After a good start the same rule holds: say what happened and let the person decide.
  window.webContents.on('render-process-gone', (_event, details) => {
    if (!following && !saved && details.reason !== 'clean-exit') explain('crashed', () => follow().catch(() => {}));
  });
  clearTimeout(timeout);
  await follow();
  const budgetNotifications = require('./budget-notifications.cjs').start({ startup, Notification, window, icon });
  window.once('closed', () => budgetNotifications.close());
  // Publish only the native window ID. The launcher can then restore this
  // window on a second click without starting another server or Electron.
  const hwnd = process.platform === 'win32' ? window.getNativeWindowHandle().readUInt32LE(0) : 0;
  const marker = path.join(control, 'ready.tmp');
  fs.writeFileSync(marker, String(hwnd));
  fs.renameSync(marker, path.join(control, 'ready'));
}

if (!control || !path.isAbsolute(control) || !Number.isSafeInteger(parent) || parent <= 0) {
  // Started directly, e.g. from the Start shortcut Electron keeps for notifications: this window
  // process has no private session, so hand over to the stable PLER.exe launcher and stop.
  const launcher = process.platform === 'win32' ? launcherPath() : null;
  if (launcher) {
    try { require('node:child_process').spawn(launcher, [], { detached: true, stdio: 'ignore' }).unref(); } catch {}
  }
  app.exit(launcher ? 0 : 1);
} else {
  fs.mkdirSync(path.join(control, 'profile'), { recursive: true });
  app.setPath('userData', path.join(control, 'profile'));
  const leave = () => { if (asking) app.exit(0); else app.quit(); };
  const lifetime = setInterval(() => {
    try {
      process.kill(parent, 0);
      if (!fs.existsSync(path.join(control, 'running'))) leave();
    } catch { leave(); }
  }, 500);
  app.on('will-quit', () => { clearInterval(lifetime); clearTimeout(timeout); });
  open(startup).catch(fail);
}
app.on('window-all-closed', () => app.quit());
