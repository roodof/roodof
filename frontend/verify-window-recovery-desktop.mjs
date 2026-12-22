// Damage in a real package, opened with Roodof.exe on the private desktop. Uses a ROOT from tools/update_rehearsal.py;
// every file that is taken away is put back. See desktop-rehearsal.mjs for the variables.
// Pass page, crash, window or module to run one part.
import {readFile,rename,stat,writeFile} from 'node:fs/promises';
import path from 'node:path';
import assert from 'node:assert/strict';
import {root,out,program,profile,settled,native,until,launch,nextWindow,ready,main,boxes,note,sleep,finish} from './desktop-rehearsal.mjs';
const selected=await readFile(path.join(program,'.pler-current'),'utf8').then(text=>path.join(program,'.pler-versions',text.trim()),()=>program);
const web=path.join(selected,'app','pler','web'),part=process.argv[2],runs=name=>!part||part===name;
const exists=file=>stat(file).then(()=>true,()=>false),away=file=>rename(file,file+'.away'),back=file=>rename(file+'.away',file).catch(()=>{});
const box=()=>until('a message box',async()=>boxes(await native('windows'))[0],40000);
const none=async()=>{await sleep(1200);assert.deepEqual(boxes(await native('windows')),[],'no second message');};
const health=page=>page.evaluate(()=>fetch('/api/health').then(answer=>answer.status));
const clean=text=>{assert.doesNotMatch(text,/[A-Za-z]:[\\/]|access=|Traceback|127\.0\.0\.1|[a-f0-9]{32}/);return text;};
let failure=null;
await writeFile(profile,settled);
const lost=[path.join(web,'workspace.js'),path.join(selected,'desktop','PLER-Desktop.exe'),path.join(selected,'app','pler','dashboard.py')];
try{
 if(runs('page')){
  await away(lost[0]);
  let app=launch(),at=await nextWindow();const control=()=>path.join(root,'tmp',at.name);
  await at.page.waitForFunction(()=>document.documentElement.dataset.boot==='failed',null,{timeout:20000});
  const text=clean(await at.page.locator('body').innerText());assert.match(text,/arayüzü açılamadı/);assert.match(text,/workspace\.js/);assert.match(text,/kurulum dosyasını yeniden çalıştır/);
  await sleep(1500);assert.equal(await health(at.page),503);assert.equal(await exists(path.join(control(),'ready')),false,'a damaged page is not reported ready');
  await native('picture',main(await native('windows'))[0].hwnd,path.join(out,'electron-package-incomplete.png'));
  // The person closes the window after reading: that is an ordinary end, not a second error.
  await native('close',main(await native('windows'))[0].hwnd);assert.equal(await app.done,0);await none();
  app=launch();at=await nextWindow();await at.page.waitForFunction(()=>document.documentElement.dataset.boot==='failed',null,{timeout:20000});
  await back(lost[0]);await at.page.locator('#boot-retry').click();await ready(at.page);
  await until('the ready mark',()=>exists(path.join(control(),'ready')),10000);await until('health',async()=>await health(at.page)===200,5000);
  assert.equal(await at.page.locator('h1').textContent(),'Oturumlar');
  const [one]=main(await native('windows'));assert.equal(await readFile(path.join(control(),'ready'),'utf8'),String(one.hwnd));
  await native('close',one.hwnd);assert.equal(await app.done,0);note('page file missing',{text,retry:'opened after the file returned'});
 }
 if(runs('crash')){
  const app=launch(),at=await nextWindow();await ready(at.page);const [one]=main(await native('windows'));
  const crash=async page=>{const session=await page.context().newCDPSession(page);session.send('Page.crash').catch(()=>{});};
  await crash(at.page);let dialog=await box();await sleep(500);
  await native('picture',dialog.hwnd,path.join(out,'electron-window-stopped.png'));
  assert.ok(dialog.words.includes('Yeniden dene')&&dialog.words.includes('Kapat'),JSON.stringify(dialog.words));clean(dialog.words.join(' '));
  await native('press',dialog.hwnd,0);
  await until('the interface returns',async()=>/^Roodof · /.test(main(await native('windows'))[0]?.title||''),20000);
  await sleep(2000);assert.deepEqual(boxes(await native('windows')),[]);assert.deepEqual(main(await native('windows')).map(item=>item.hwnd),[one.hwnd],'the same window');
  const {chromium}=await import('playwright');
  const port=(await readFile(path.join(root,'tmp',at.name,'profile','DevToolsActivePort'),'utf8')).split('\n')[0];
  const browser=await chromium.connectOverCDP('http://127.0.0.1:'+port),page=browser.contexts()[0].pages()[0];await ready(page);
  await crash(page);dialog=await box();await native('press',dialog.hwnd,1);
  const code=await app.done;await none();assert.equal(code,0);note('window process lost',{buttons:dialog.words,retry:'same window, ready again',close:'ends without a second message'});
 }
 for(const [name,file,expected] of [['window',lost[1],/PLER-Desktop\.exe/],['module',lost[2],/pler\.dashboard/]])if(runs(name)){
  await away(file);const app=launch(),dialog=await box(),text=clean(dialog.words.join('\n'));
  assert.match(text,expected);await native('picture',dialog.hwnd,path.join(out,'launcher-'+name+'-missing.png'));
  assert.deepEqual(main(await native('windows')),[],'no empty window is left');
  await native('close',dialog.hwnd);assert.equal(await app.done,1);await none();await back(file);note(name+' missing',{text});
 }
}catch(error){failure=error;}
for(const file of lost)await back(file);
await finish(failure);
