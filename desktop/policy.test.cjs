const test = require('node:test');
const assert = require('node:assert/strict');
const { accessURL, localURL, externalURL, pageReady } = require('./policy.cjs');
const address = 'http://127.0.0.1:49152/#access=' + 'a'.repeat(64);

test('startup accepts only the authenticated loopback endpoint', () => {
  assert.equal(accessURL(address).origin, 'http://127.0.0.1:49152');
  for (const invalid of [address.replace('127.0.0.1', 'localhost'), address.replace('http:', 'https:'),
    address.replace('127.0.0.1', '127.0.0.1.evil.invalid'), address.replace('/#', '/other#'),
    address.replace('/#', '/?url=evil#'), address.replace('127.0.0.1', 'user@127.0.0.1'),
    address.slice(0, -1), 'file:///C:/private', 'javascript:alert(1)']) {
    assert.throws(() => accessURL(invalid));
  }
});

test('navigation cannot move into another local service or remote origin', () => {
  const origin = accessURL(address).origin;
  assert.ok(localURL(origin + '/help?lang=tr', origin));
  for (const invalid of ['http://127.0.0.1:8765/', 'https://example.com/', 'file:///C:/private',
    'http://127.0.0.1.evil.invalid:49152/', 'not a URL']) assert.equal(localURL(invalid, origin), false);
});

test('external links never invoke files, commands, custom schemes or credentials', () => {
  assert.ok(externalURL('https://www.python.org/'));
  for (const invalid of ['file:///C:/app.exe', 'cmd:run', 'javascript:alert(1)', 'http://example.com/',
    'https://user:password@example.com/', 'not a URL']) assert.equal(externalURL(invalid), false);
});

// A stand-in for webContents. Each document has one state promise, as in the real page.
function page() {
  const { EventEmitter } = require('node:events');
  const contents = new EventEmitter(), documents = [];
  contents.executeJavaScript = () => new Promise(resolve => documents.push(resolve));
  const settle = () => new Promise(setImmediate);
  return { contents, documents, settle, log: [],
    start(event = { isMainFrame: true, isSameDocument: false }) { contents.emit('did-start-navigation', event); },
    async arrive() { contents.emit('did-start-navigation', { isMainFrame: true, isSameDocument: false }); contents.emit('did-navigate'); await settle(); },
    listeners() { return contents.eventNames().reduce((sum, name) => sum + contents.listenerCount(name), 0); } };
}
function follow(p, options = {}) {
  const run = pageReady(p.contents, () => p.log.push('load'), { onFailed: () => p.log.push('failed'), onAbsent: why => p.log.push(why), ...options });
  run.then(() => p.log.push('ready'), () => p.log.push('gone'));
  return run;
}

test('a page that failed to start is not reported ready until a retry in it succeeds', async () => {
  const p = page();
  const run = follow(p);
  await p.arrive(); p.documents[0]('failed'); await p.settle();
  await p.arrive(); p.documents[1]('failed'); await p.settle();
  assert.deepEqual(p.log, ['load', 'failed', 'failed'], 'a second failed load is still a failure');
  await p.arrive(); p.documents[2]('ready'); await run; await p.settle();
  assert.deepEqual(p.log, ['load', 'failed', 'failed', 'ready']);
  assert.equal(p.listeners(), 0, 'nothing keeps waiting after the good attempt');
});

test('an answer from an earlier attempt never decides the current one', async () => {
  const p = page();
  follow(p);
  await p.arrive(); await p.arrive();
  p.documents[0]('ready'); await p.settle();
  assert.deepEqual(p.log, ['load'], 'the document that was replaced cannot report ready');
  p.start({ isMainFrame: true, isSameDocument: true }); p.start({ isMainFrame: false });
  p.documents[1]('ready'); await p.settle();
  assert.deepEqual(p.log, ['load', 'ready'], 'an anchor or a frame starts no attempt');
});

test('a page that never arrives, is refused or crashes is reported once per attempt', async t => {
  t.mock.timers.enable({ apis: ['setTimeout'] });
  const p = page();
  const settle = () => new Promise(setImmediate);
  follow(p, { limit: 1000 });
  p.start(); t.mock.timers.tick(999); assert.deepEqual(p.log, ['load']);
  t.mock.timers.tick(1); assert.deepEqual(p.log, ['load', 'missing']);
  p.contents.emit('did-fail-load', {}, -102, '', '', true);
  assert.deepEqual(p.log, ['load', 'missing'], 'one report per attempt');
  p.start(); p.contents.emit('did-fail-load', {}, -3, '', '', true); p.contents.emit('did-fail-load', {}, -102, '', '', false);
  assert.equal(p.log.length, 2, 'cancelled loads and frames are not failures');
  p.contents.emit('did-fail-load', {}, -102, '', '', true); assert.equal(p.log.length, 3);
  p.start(); p.contents.emit('did-navigate'); await settle(); p.documents.at(-1)('failed'); await settle();
  p.contents.emit('render-process-gone', {}, {}); assert.deepEqual(p.log.slice(3), ['failed', 'crashed'], 'a crash behind the error view is noticed');
  t.mock.timers.tick(5000); assert.equal(p.log.length, 5, 'no timer is left from a reported attempt');
});

test('closing the window cancels the wait, its timer and its listeners', async t => {
  t.mock.timers.enable({ apis: ['setTimeout'] });
  const p = page();
  const run = follow(p, { limit: 1000 });
  await p.arrive(); p.contents.emit('destroyed');
  await assert.rejects(run, /closed/);
  p.documents[0]('ready'); t.mock.timers.tick(5000); await new Promise(setImmediate);
  assert.deepEqual(p.log, ['load', 'gone']);
  assert.equal(p.listeners(), 0);
});
