// A real in-app update on throwaway packages: python tools/update_rehearsal.py prepare ROOT ... comes first.
// ROODOF_QA_UPDATE is ROOT, ROODOF_QA_OUT receives screenshots, ROODOF_QA_PYTHON may name the Python to use.
// It opens Roodof.exe from ROOT, uses the real window, and lets the real worker switch versions:
// a target whose interface stops must return to the starting version, a good one must stay. Then the single window rule.
import {chromium} from 'playwright';
import {readFile,writeFile,readdir,copyFile,stat} from 'node:fs/promises';
import path from 'node:path';
import assert from 'node:assert/strict';
import {root,out,label,program,current,broken,good,profile,settled,native,until,launch,nextWindow,ready,main,sessions,note,finish} from './desktop-rehearsal.mjs';
// What the person has: the notes they made, and the number of records read.
const mine=page=>page.evaluate(async()=>{await loadUsage();return {works:usageState.data.work_items.items.map(item=>item.title).sort(),sessions:usageState.data.totals.sessions,tokens:usageState.data.totals.total_tokens};});
// Three independent witnesses of the running version: the program behind the window, the server, and Settings > Updates.
async function versions(page,shot){
 const running=main(await native('windows'))[0]?.program;
 // The window reports itself complete a moment after its page shows data. The update worker waits for that report, too.
 const served=await page.evaluate(async()=>{for(const end=Date.now()+10000;;await new Promise(done=>setTimeout(done,100))){const answer=await fetch('/api/health'),body=await answer.json();if(answer.status===200||Date.now()>end)return {status:answer.status,...body};}});
 await page.evaluate(()=>{if(document.getElementById('usage-update-dialog').open)document.getElementById('usage-update-dialog').close();});
 await page.locator('[data-route=settings]').click();await page.locator('#settings-tab-general').click();await page.locator('#usage-update-open').click();
 const shown=await page.locator('#usage-update-version').innerText();if(shot)await page.screenshot({path:path.join(out,shot)});
 return {program:running,served:served.version,health:served.status,shown,pointer:await readFile(path.join(program,'.pler-current'),'utf8').then(text=>text.trim(),()=>null)};
}
const inside=version=>version===current?'program/Roodof/desktop/PLER-Desktop.exe':`program/Roodof/.pler-versions/${version}/desktop/PLER-Desktop.exe`;
function same(seen,version,how){
 assert.equal(seen.program,inside(version),how+': the program behind the window');assert.equal(seen.served,version,how+': the server');assert.equal(seen.health,200,how);
 assert.equal(/Mevcut sürüm\s*[·:]\s*([\d.]+)/.exec(seen.shown)?.[1],version,how+': Settings shows '+seen.shown);assert.equal(seen.pointer,version===current?null:version,how+': the selected version');
}
async function update(page,version){
 await copyFile(path.join(root,'feed',`early-beta-${version}.json`),path.join(root,'feed','early-beta.json'));
 await page.evaluate(()=>{if(document.getElementById('usage-update-dialog').open)document.getElementById('usage-update-dialog').close();});
 await page.locator('[data-route=settings]').click();await page.locator('#settings-tab-general').click();await page.locator('#usage-update-open').click();
 await page.locator('#usage-update-check').click();await page.locator('#usage-update-install').waitFor({state:'visible',timeout:20000});
 assert.equal(/Yeni sürüm\s*[·:]\s*([\d.]+)/.exec(await page.locator('#usage-update-version').innerText())?.[1],version);
 const started=Date.now();await page.locator('#usage-update-install').click();
 await until('the old window closes',async()=>page.isClosed()||!page.context().browser()?.isConnected(),120000);
 return {started,closed:Date.now()};
}
let failure=null;
try{
 await writeFile(profile,settled);
 const opened=Date.now(),first=launch();let at=await nextWindow();await ready(at.page);
 note('open',{ms:Date.now()-opened});
 await at.page.evaluate(()=>post('/api/usage/work',{action:'create',title:'Güncelleme provası'}).then(()=>loadUsage()));
 const before=await mine(at.page);assert.ok(before.works.includes('Güncelleme provası'));assert.ok(before.sessions>0);
 same(await versions(at.page),current,'start');

 // 1. The target opens a window, but its interface never becomes usable.
 let step=await update(at.page,broken);
 // The failed window may be gone within a moment. The worker's receipt and the unpacked version prove it was tried.
 const tried=[];let back=null;
 await until('the starting version returns',async()=>{
  for(const item of main(await native('windows')))if(!tried.includes(item.program))tried.push(item.program);
  // nextWindow names a window once: one that is still opening is kept and asked again, a closed one makes room for the next.
  if(back&&(back.page.isClosed()||!back.browser.isConnected()))back=null;
  back=back||await nextWindow(200).catch(()=>null);
  return back&&await back.page.evaluate(()=>typeof usageState!=='undefined'&&(document.documentElement.dataset.boot||'ready')==='ready').catch(()=>false)?back:null;
 },90000);
 at=back;await ready(at.page);const returned=Date.now();
 // Versions before 0.9.34 did not open this explanation by themselves. That one cannot be changed any more; it is recorded.
 const explains=await at.page.locator('#usage-update-dialog[open]').waitFor({timeout:8000}).then(()=>true,()=>false);
 if(!explains)await at.page.evaluate(()=>document.getElementById('usage-update-open').click());
 await at.page.waitForTimeout(400);
 const told={by_itself:explains,title:await at.page.locator('#usage-update-title').innerText(),versions:await at.page.locator('#usage-update-version').innerText(),reason:await at.page.locator('#usage-update-status').innerText(),next:await at.page.locator('#usage-update-check').innerText()};
 await at.page.screenshot({path:path.join(out,label+'-rolled-back.png')});
 if(current.localeCompare('0.9.34',undefined,{numeric:true})>=0){
  assert.ok(explains);assert.equal(/Mevcut sürüm · ([\d.]+)/.exec(told.versions)?.[1],current);assert.equal(/Denenen sürüm · ([\d.]+)/.exec(told.versions)?.[1],broken);
  assert.match(told.reason,/Yeni sürüm .*açılamadı/);assert.equal(told.next,'Yeniden kontrol et');
 }
 same(await versions(at.page),current,'rolled back');
 assert.deepEqual(await mine(at.page),before,'data after the return');
 assert.equal(main(await native('windows')).length,1,'no window of the failed version is left');
 await assert.rejects(stat(path.join(program,'.pler-pending')));
 const receipt=JSON.parse(await readFile(path.join(root,'program',(await readdir(path.join(root,'program'))).find(name=>name.startsWith('.pler-update-')),'result.json'),'utf8'));
 assert.deepEqual([receipt.ok,receipt.version,receipt.result,receipt.code,receipt.data_restored],[false,broken,'rolled_back','startup_failed',false]);
 assert.ok((await stat(path.join(program,'.pler-versions',broken,'app','pler','web','workspace.js'))).size>1e6);
 note('rolled back',{receipt,tried,told,ms_from_close:returned-step.closed,data:before});

 // 2. The good target stays, and the stable launcher opens it from now on.
 step=await update(at.page,good);
 at=await nextWindow();await ready(at.page);
 const arrived=await versions(at.page,label+'-updated.png');same(arrived,good,'updated');
 assert.deepEqual(await mine(at.page),before,'data after the update');assert.equal(main(await native('windows')).length,1);
 note('updated',{...arrived,ms_from_close:Date.now()-step.closed,status:await at.page.locator('#usage-update-status').innerText()});
 await native('close',main(await native('windows'))[0].hwnd);await until('the updated window closes',async()=>!(await native('windows')).length,20000);
 const again=launch();at=await nextWindow();await ready(at.page);
 same(await versions(at.page),good,'opened again from Roodof.exe');assert.deepEqual(await mine(at.page),before,'data after reopening');
 note('reopened',{version:good});

 // 3. One window: asked for a second time while minimized. Whether Windows also gives it the focus is measured on the
 // visible desktop only, by verify-single-window-desktop.mjs.
 const [one]=main(await native('windows')),processes=await sessions();
 await native('minimize',one.hwnd);await until('minimized',async()=>main(await native('windows'))[0].minimized,10000);
 const clicked=Date.now(),code=await launch().done;assert.equal(code,0,'the second start ends by itself');
 const state=await until('the window is back',async()=>{const list=main(await native('windows'));return list.some(item=>!item.minimized)?list:null;},5000);
 assert.equal(state.length,1,'number of windows');assert.deepEqual([state[0].hwnd,state[0].pid],[one.hwnd,one.pid],'the same window');
 assert.equal(await sessions(),processes,'no second window process was started');
 assert.equal(await at.page.evaluate(()=>document.documentElement.dataset.boot),'ready');
 note('single window',{windows:1,same_window:true,restored:true,second_start_ms:Date.now()-clicked});
 await native('close',one.hwnd);assert.equal(await again.done,0,'closing ends the application normally');await first.done;
}catch(error){failure=error;}
await finish(failure);
