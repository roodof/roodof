'use strict';

function accessURL(value) {
  const url = new URL(value);
  if (url.protocol !== 'http:' || url.hostname !== '127.0.0.1' || !url.port ||
      url.username || url.password || url.pathname !== '/' || url.search ||
      !/^#access=[a-f0-9]{64}$/.test(url.hash)) throw new Error('Invalid local startup address');
  return url;
}

function localURL(value, origin) {
  try { return new URL(value).origin === origin; } catch { return false; }
}

function externalURL(value) {
  try {
    const url = new URL(value);
    return url.protocol === 'https:' && !url.username && !url.password;
  } catch { return false; }
}

// Settles once the page itself has checked its interface. Loading the document proves nothing about that.
const STATE = `new Promise(done => {
  const root = document.documentElement;
  const look = () => ['ready', 'failed'].includes(root.dataset.boot) && (done(root.dataset.boot), true);
  if (!look()) new MutationObserver((_, seen) => { if (look()) seen.disconnect(); })
    .observe(root, { attributes: true, attributeFilter: ['data-boot'] });
})`;

// Follows the page through every attempt: the first load, a retry inside the page, a reload after a crash.
// Resolves for the attempt that ends ready; rejects only when the window is gone. An attempt that ends otherwise is
// reported once: onFailed when the page explains it and offers its own retry, onAbsent('missing' | 'crashed') when no
// page is there to do so. An answer that belongs to an earlier attempt is dropped. The limit is no delay: it ends an
// attempt whose document never arrives, and is longer than the page's own limit for its files.
function pageReady(contents, load, { onFailed = () => {}, onAbsent = () => {}, limit = 25000 } = {}) {
  return new Promise((resolve, reject) => {
    let attempt = 0, reported = 0, timer = null;
    const mainFrame = event => event?.isMainFrame !== false && event?.isSameDocument !== true;
    const begin = () => {
      const mine = attempt += 1;
      clearTimeout(timer);
      timer = setTimeout(() => report(mine, 'missing'), limit);
    };
    const report = (mine, state) => {
      if (mine !== attempt || (reported === mine && state !== 'crashed')) return;
      reported = mine;
      clearTimeout(timer);
      if (state === 'ready') finish(resolve);
      else if (state === 'failed') onFailed();
      else onAbsent(state);
    };
    const ask = () => {
      const mine = attempt;
      contents.executeJavaScript(STATE).then(state => { if (state === 'ready' || state === 'failed') report(mine, state); }, () => {});
    };
    const listeners = {
      'did-start-navigation': event => { if (mainFrame(event)) begin(); },
      'did-navigate': ask,
      // -3 is a load the page or a newer attempt cancelled itself.
      'did-fail-load': (_event, code, _text, _url, main) => { if (main !== false && code !== -3) report(attempt, 'missing'); },
      'render-process-gone': () => report(attempt, 'crashed'),
      destroyed: () => finish(() => reject(new Error('The window was closed.')))
    };
    const finish = how => {
      attempt = -1;
      clearTimeout(timer);
      for (const [name, listener] of Object.entries(listeners)) contents.removeListener(name, listener);
      how();
    };
    for (const [name, listener] of Object.entries(listeners)) contents.on(name, listener);
    begin();
    load();
  });
}

module.exports = { accessURL, localURL, externalURL, pageReady };
