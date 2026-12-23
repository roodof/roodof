// First visible frame and help round trip, on the invented profiles served by tools/review_fixture.py.
// ROODOF_QA_RECORDS, ROODOF_QA_EMPTY and ROODOF_QA_SLOW are fixture folders; ROODOF_QA_OUT receives screenshots.
// ROODOF_QA_DAMAGED is a missing-file fixture; its lost file is put back during the disk part.
// Pass frames, errors, disk, setup or help to run one part; the parts do not depend on each other.
import {chromium} from 'playwright';
import {readFile,mkdir,rename} from 'node:fs/promises';
import path from 'node:path';
import assert from 'node:assert/strict';
const address=async name=>(await readFile(path.join(path.resolve(process.env[name]),'access.tmp'),'utf8')).trim();
const [records,empty,slow]=await Promise.all(['ROODOF_QA_RECORDS','ROODOF_QA_EMPTY','ROODOF_QA_SLOW'].map(address));
const out=path.resolve(process.env.ROODOF_QA_OUT);await mkdir(out,{recursive:true});
const browser=await chromium.launch({channel:'msedge',headless:true}),errors=[];
const view={setupDone:true,screen:'compare',filters:{days:'30',agent:'all',project:'all'}};
const saved=(base,lang='tr',value=view)=>{const url=new URL(base);url.searchParams.set('lang',lang);url.searchParams.set('view',JSON.stringify(value));return url.href;};
const HEADINGS={tr:{compare:'Karşılaştır',sessions:'Oturumlar',settings:'Ayarlar'},en:{compare:'Compare',sessions:'Sessions'}};

// Every animation frame of the page, from before its first script: what a person could have seen.
const recorder=()=>{
 const frames=window.__frames=[];
 const seen=node=>Boolean(node&&getComputedStyle(node).visibility==='visible'&&node.getClientRects().length);
 const tick=()=>{
  const h1=document.querySelector('.workspace-head h1'),active=[...document.querySelectorAll('.ws-nav [aria-current=page]')];
  frames.push({at:Math.round(performance.now()),boot:document.documentElement.dataset.boot,lang:document.documentElement.lang,heading:seen(h1)?h1.textContent:null,
   topbar:seen(document.querySelector('.topbar')),active:active.filter(seen).map(node=>node.dataset.route),screen:document.body?.dataset.screen||null,ground:document.body?getComputedStyle(document.body).backgroundColor:null});
  if(frames.length<1200)requestAnimationFrame(tick);
 };requestAnimationFrame(tick);
};
async function open(name,url,{lang,screen,delay=0,size={width:1240,height:850}}){
 const context=await browser.newContext({viewport:size,colorScheme:'light'}),page=await context.newPage();
 page.on('pageerror',error=>errors.push(name+': '+error.message));
 await page.addInitScript(recorder);
 if(delay)await page.route(/\/(app|workspace|ui-state)\.js$/,async route=>{await new Promise(done=>setTimeout(done,delay));await route.continue();});
 const cdp=await context.newCDPSession(page),shots=[];
 cdp.on('Page.screencastFrame',frame=>{shots.push(frame.data);cdp.send('Page.screencastFrameAck',{sessionId:frame.sessionId}).catch(()=>{});});
 await cdp.send('Page.startScreencast',{format:'png',everyNthFrame:1});
 await page.goto(url);
 if(delay)await page.waitForTimeout(100);
 await page.waitForFunction(()=>document.documentElement.dataset.boot==='ready');await page.waitForTimeout(400);
 await cdp.send('Page.stopScreencast').catch(()=>{});
 // A page that is ready at once can end before the recording sends its first frame; what is on screen now always counts.
 shots.push((await page.screenshot()).toString('base64'));
 const frames=await page.evaluate(()=>window.__frames);
 for(const frame of frames){
  if(frame.boot!=='ready'){assert.equal(frame.heading,null,name+': the page is not visible while it is pending');assert.equal(frame.topbar,false,name);assert.deepEqual(frame.active,[],name);continue;}
  assert.equal(frame.lang,lang,name);assert.equal(frame.screen,screen,name);assert.deepEqual(frame.active,[screen],name);
  if(frame.heading!==null)assert.equal(frame.heading,HEADINGS[lang][screen],name);
 }
 assert.ok(frames.some(frame=>frame.boot==='ready'),name);
 return {context,page,shots,ready:frames.find(frame=>frame.boot==='ready').at,pending:frames.filter(frame=>frame.boot==='pending').length};
}
// Mean brightness of every painted frame after navigation; the page itself starts dark even with a light system theme.
const meter=await browser.newPage();
const brightness=shots=>meter.evaluate(async shots=>Promise.all(shots.map(async data=>{
 const image=new Image();image.src='data:image/png;base64,'+data;await image.decode();
 const canvas=new OffscreenCanvas(64,64),c=canvas.getContext('2d');c.drawImage(image,0,0,64,64);
 const pixels=c.getImageData(0,0,64,64).data;let sum=0;for(let i=0;i<pixels.length;i+=4)sum+=(pixels[i]+pixels[i+1]+pixels[i+2])/3;return Math.round(sum/(pixels.length/4));
})),shots);
const results=[],part=process.argv[2],runs=name=>!part||part===name;
try{
 if(runs('frames'))for(const [name,url,options] of [
  ['clean-en',empty,{lang:'en',screen:'sessions'}],
  ['clean-delayed',empty,{lang:'en',screen:'sessions',delay:1200}],
  ['saved-tr-compare',saved(records),{lang:'tr',screen:'compare'}],
  ['saved-tr-compare-delayed',saved(records),{lang:'tr',screen:'compare',delay:1200}],
  ['saved-tr-compare-narrow',saved(records),{lang:'tr',screen:'compare',delay:600,size:{width:420,height:480}}],
  ['saved-tr-slow-scan',saved(slow),{lang:'tr',screen:'compare'}]]){
  const started=Date.now(),run=await open(name,url,options);
  const light=await brightness(run.shots);
  // about:blank of the test browser can be the first captured frame; Electron has its own dark window colour.
  const page=light.slice(light[0]>200?1:0);
  assert.ok(page.length&&page.every(value=>value<70),name+': painted brightness '+light.join(','));
  if(name==='saved-tr-slow-scan'){
   assert.notEqual(await run.page.evaluate(()=>usageState.data?.state),'ready','the interface opens before the scan ends');
   await run.page.screenshot({path:path.join(out,name+'.png')});
   await run.page.waitForFunction(()=>usageState.data?.has_snapshot&&usageState.data.state==='ready');
  }else await run.page.screenshot({path:path.join(out,name+'.png')});
  results.push({name,interface_ms:run.ready,until_checked_ms:Date.now()-started,pending_frames:run.pending,painted:light.length});
  await run.context.close();
 }
 // Whatever the page asks for can be cut, broken, half delivered or never answered. Every case must end in the
 // same readable error with a working retry: never the old page, two messages at once, or an endless wait.
 if(runs('errors')){
  const probe=await browser.newPage(),wanted=[];
  probe.on('request',request=>{if(['script','stylesheet'].includes(request.resourceType()))wanted.push(new URL(request.url()).pathname);});
  await probe.goto(saved(records));await probe.waitForFunction(()=>document.documentElement.dataset.boot==='ready');await probe.close();
  assert.ok(wanted.includes('/workspace.js')&&wanted.includes('/workspace.css')&&wanted.includes('/app.css'));
  const reply=type=>({contentType:type==='js'?'text/javascript':'text/css'});
  const broken={
   cut:route=>route.abort(),
   refused:route=>route.fulfill({status:503,...reply('js'),body:''}),
   syntax:route=>route.fulfill({...reply('js'),body:'const invented = ;'}),
   throws:route=>route.fulfill({...reply('js'),body:'throw new Error("invented");'}),
   half:async(route,type)=>{const answer=await route.fetch(),body=await answer.text();return route.fulfill({...reply(type),body:body.slice(0,Math.floor(body.length/2))});},
   silent:()=>{},
  };
  const cases=[];
  for(const file of wanted){
   const type=file.endsWith('.js')?'js':'css';
   for(const how of type==='js'?['cut','syntax','throws']:['cut','half'])cases.push([file.slice(1)+' '+how,[file],how]);
  }
  cases.push(['everything cut',wanted,'cut'],['workspace.js refused',['/workspace.js'],'refused'],['app.js silent',['/app.js'],'silent'],['workspace.css silent',['/workspace.css'],'silent'],['app.css silent',['/app.css'],'silent']);
  // A signal alone is no proof: this bundle reports ready without having built the interface.
  broken.hollow=route=>route.fulfill({...reply('js'),body:'window.plerBoot.ready();'});
  broken.short=route=>route.fulfill({...reply('js'),body:"'use strict';\n// valid syntax, no updater"});
  broken.empty=route=>route.fulfill({...reply('js'),body:''});
  cases.push(['updates.js short',['/updates.js'],'short'],['updates.js empty',['/updates.js'],'empty']);
  cases.push(['workspace.js hollow',['/workspace.js'],'hollow']);
  const failures=[],shown=()=>{
   const seen=node=>Boolean(node&&getComputedStyle(node).visibility==='visible'&&node.getClientRects().length);
   return {state:document.documentElement.dataset.boot,loading:seen(document.querySelector('.boot-loading')),error:seen(document.querySelector('.boot-error')),retry:seen(document.querySelector('#boot-retry')),
    words:document.querySelector('.boot-error')?.innerText||'',ground:getComputedStyle(document.documentElement).backgroundColor,
    page:['h1','.topbar','.ws-nav','.skip'].filter(name=>seen(document.querySelector(name))),focus:document.activeElement?.id||'',late:typeof usageState};
  };
  const attempt=async([name,files,how])=>{
   const context=await browser.newContext({viewport:{width:1240,height:850},colorScheme:'light'}),page=await context.newPage(),held=[];
   try{
    await page.addInitScript(()=>{window.__states=[];new MutationObserver(()=>{const now=document.documentElement?.dataset.boot,last=window.__states.at(-1);if(now&&now!==last)window.__states.push(now);}).observe(document,{attributes:true,childList:true,subtree:true,attributeFilter:['data-boot']});});
    for(const file of files)await page.route('**'+file,route=>{if(how==='silent')held.push(route);return broken[how](route,file.endsWith('.js')?'js':'css');});
    await page.goto(saved(records),{waitUntil:'commit'});
    if(how==='silent'){
     await page.waitForTimeout(1500);const waiting=await page.evaluate(shown);
     assert.deepEqual([waiting.state,waiting.loading,waiting.error],['pending',true,false],'the loading view is visible while a file is awaited');
    }
    await page.waitForFunction(()=>document.documentElement.dataset.boot==='failed',null,{timeout:how==='silent'?20000:6000});
    const now=await page.evaluate(shown);
    assert.deepEqual([now.loading,now.error,now.retry,now.page],[false,true,true,[]],'one consistent error view');
    assert.equal(now.ground,'rgb(16, 16, 18)');assert.equal(now.focus,'boot-retry');
    assert.match(now.words,/arayüzü açılamadı/);assert.doesNotMatch(now.words,/could not open/);
    if(files.length===1&&how!=='hollow')assert.ok(now.words.includes(files[0].slice(1)),'the damaged part is named');
    assert.doesNotMatch(now.words,/[A-Za-z]:\\|access=|127\.0\.0\.1/);
    // An answer that arrives after the failure, or a late signal, never turns this attempt into a success.
    for(const route of held.splice(0))await route.continue().catch(()=>{});
    await page.evaluate(()=>window.plerBoot?.ready());await page.waitForTimeout(500);
    assert.deepEqual(await page.evaluate(()=>window.__states),['pending','failed'],'one transition per attempt');
    if(name==='workspace.js cut')await page.screenshot({path:path.join(out,'bundle-missing.png')});
    if(name==='app.css silent')await page.screenshot({path:path.join(out,'file-never-answered.png')});
    await page.unrouteAll();await page.keyboard.press('Enter');
    await page.waitForFunction(()=>document.documentElement.dataset.boot==='ready',null,{timeout:8000});assert.equal(await page.locator('h1').textContent(),'Karşılaştır');
    assert.deepEqual(await page.evaluate(()=>window.__states),['pending','ready']);
    results.push({name:'recover '+name});
   }catch(error){failures.push(name+': '+String(error.message).split('\n')[0]);}
   finally{await context.close();}
  };
  // Silent cases wait for the failure limit, so they run beside the others.
  const slowCases=cases.filter(item=>item[2]==='silent'),quick=cases.filter(item=>item[2]!=='silent');
  await Promise.all([...slowCases.map(attempt),(async()=>{for(let at=0;at<quick.length;at+=3)await Promise.all(quick.slice(at,at+3).map(attempt));})()]);
  if(failures.length)throw new Error(failures.length+' of '+cases.length+' recoveries failed\n'+failures.join('\n'));
 }
 // The file is not on disk at all: no script of the page can run, so the server explains it with its own document.
 if(runs('disk')){
  const folder=path.resolve(process.env.ROODOF_QA_DAMAGED),base=await address('ROODOF_QA_DAMAGED');
  for(const [lang,title,button] of [['en',/could not open its interface/,'Try again'],['tr',/arayüzü açılamadı/,'Yeniden dene']]){
   const context=await browser.newContext({viewport:{width:1240,height:850},colorScheme:'light'}),page=await context.newPage(),refused=[];
   page.on('console',message=>{if(/Content Security Policy/.test(message.text()))refused.push(message.text());});
   const answer=await page.goto(saved(base,lang));assert.equal(answer.status(),503);
   const text=await page.locator('body').innerText();assert.match(text,title);assert.match(text,/workspace\.js/);assert.doesNotMatch(text,/[A-Z]:\\|access=/);
   assert.equal(await page.evaluate(()=>document.documentElement.dataset.boot),'failed');assert.equal(await page.evaluate(()=>getComputedStyle(document.body).backgroundColor),'rgb(16, 16, 18)');
   assert.equal(await page.locator('#boot-retry').innerText(),button);
   // The browser gives the autofocus with its next frame, not while it reads the document.
   await page.waitForFunction(()=>document.activeElement.id==='boot-retry',null,{timeout:5000});
   await page.screenshot({path:path.join(out,'package-incomplete-'+lang+'.png')});
   await Promise.all([page.waitForNavigation(),page.keyboard.press('Enter')]);
   assert.match(await page.locator('body').innerText(),title,'a retry tells the truth again while the file is missing');
   if(lang==='tr'){
    await rename(path.join(folder,'workspace.js'),path.join(folder,'web','workspace.js'));
    await page.locator('#boot-retry').click();await page.waitForFunction(()=>document.documentElement.dataset.boot==='ready');
    assert.equal(await page.locator('h1').textContent(),'Karşılaştır');await page.waitForFunction(()=>usageState.data?.has_snapshot);
   }
   assert.deepEqual(refused,[]);results.push({name:'disk '+lang});await context.close();
  }
 }
 // Help beside the workspace: language, section, tab, focus and unsaved input stay; no save happens.
 const DRAFT='Kayıt sayılarını doğrula';
 if(runs('help'))for(const [lang,blocked] of [['tr',false],['en',false],['tr',true]]){
  const context=await browser.newContext({viewport:{width:1240,height:850}}),page=await context.newPage(),posts=[];
  page.on('pageerror',error=>errors.push('help: '+error.message));page.on('request',request=>{if(request.method()==='POST')posts.push(new URL(request.url()).pathname);});
  if(blocked)await page.addInitScript(()=>{window.open=()=>null;});
  await page.goto(saved(records,lang,{...view,screen:'work',filters:{days:'0',agent:'all',project:'all'}}));
  await page.waitForFunction(()=>usageState.data?.has_snapshot&&usageState.data.state==='ready'&&!usageState.loading);
  assert.equal(await page.evaluate(()=>localStorage.getItem('pler-lang')),null,'the desktop starts with an empty language store');
  const title='Yardım denemesi '+lang+(blocked?' engelli':'');
  await page.evaluate(title=>post('/api/usage/work',{action:'create',title}).then(()=>loadUsage()),title);
  await page.waitForFunction(title=>usageState.data.work_items.items.some(item=>item.title===title),title);
  await page.evaluate(title=>{const id=usageState.data.work_items.items.find(item=>item.title===title).id;const select=document.getElementById('usage-work-select');select.value=id;select.dispatchEvent(new Event('change',{bubbles:true}));},title);
  await page.locator('#usage-work-details-editor').evaluate(node=>{node.open=true;});
  await page.locator('#usage-work-goal').fill(DRAFT);const status=await page.locator('#usage-work-details-status').textContent();
  posts.length=0;
  const check=async(where,screen,tab)=>{
   await page.waitForFunction(()=>document.documentElement.dataset.boot==='ready'&&usageState.data?.has_snapshot&&!usageState.loading&&document.getElementById('usage-work-goal').value!=='');
   assert.equal(await page.evaluate(()=>document.documentElement.lang),lang,where);assert.equal(await page.evaluate(()=>document.body.dataset.screen),screen,where);
   if(tab)assert.equal(await page.locator('#settings-tab-'+tab).getAttribute('aria-selected'),'true',where);
   assert.equal(await page.locator('#usage-work-goal').inputValue(),DRAFT,where);assert.equal(await page.locator('#usage-work-details-status').textContent(),status,where);
   assert.equal(await page.evaluate(()=>selectedWork().title),title,where);
   assert.deepEqual(posts.filter(name=>name.includes('/work')),[],where+': nothing is saved');
  };
  for(const [button,tab] of [['#usage-help','general'],['#usage-backup-guide','support']]){
   await page.locator('[data-route=settings]').click();await page.locator('#settings-tab-'+tab).click();
   if(tab==='support')await page.locator('[data-settings-tool=backup]').evaluate(node=>{node.open=true;});
   if(blocked){
    await page.locator(button).click();await page.waitForURL(/\/help/);
    // Reading help in the other language never changes the workspace.
    await page.locator('nav a[href*="lang="]').click();await page.locator('nav a[href="/"]').click();
   }else{
    const [help]=await Promise.all([context.waitForEvent('page'),page.locator(button).click()]);await help.waitForLoadState();
    assert.match(help.url(),new RegExp('/help\\?lang='+lang));
    if(tab==='general')await help.screenshot({path:path.join(out,'help-'+lang+'.png')});
    await help.locator('nav a[href*="lang="]').click();await help.waitForLoadState();
    await Promise.all([help.waitForEvent('close'),help.locator('nav a[href="/"]').click().catch(()=>{})]);
    assert.equal(context.pages().length,1);
   }
   await check(lang+(blocked?' blocked ':' ')+button,'settings',tab);
   assert.equal(await page.evaluate(()=>'#'+document.activeElement.id),button);
  }
  // The coverage guide lives on Record review; an explicit language choice is kept as well.
  await page.locator('[data-route=review]').click();
  if(await page.locator('#usage-coverage-help').isVisible()&&!blocked){
   const [help]=await Promise.all([context.waitForEvent('page'),page.locator('#usage-coverage-help').click()]);await help.waitForLoadState();
   await Promise.all([help.waitForEvent('close'),help.locator('nav a[href="/"]').click().catch(()=>{})]);await check(lang+' coverage','review');
  }
  await page.locator('[data-route=work]').click();await page.screenshot({path:path.join(out,'after-help-'+lang+(blocked?'-blocked':'')+'.png')});
  results.push({name:'help-'+lang+(blocked?'-blocked':'')});await context.close();
 }
 // The setup panel covers the saved screen, which the menu already marks. Asking for that screen must still open it.
 if(runs('setup'))for(const [screen,shown] of [['sessions','.tabulator-row'],['overview','#usage-content canvas'],['quota','.workspace-head h1'],['settings','#settings-tab-sources']]){
  const context=await browser.newContext({viewport:{width:1440,height:900}}),page=await context.newPage();page.on('pageerror',error=>errors.push('setup '+screen+': '+error.message));
  const covered=async()=>{await page.locator('#first-use').waitFor();assert.equal(await page.locator('.workspace-head h1').isVisible(),false);};
  const uncovered=async how=>{
   await page.locator('#first-use').waitFor({state:'hidden'});await page.locator(shown).first().waitFor();
   assert.equal(await page.evaluate(()=>document.body.dataset.screen),screen,how);assert.equal(await page.evaluate(()=>document.activeElement.tagName),'H1',how);
  };
  await page.goto(saved(records,'en',{screen}));await page.waitForFunction(()=>document.getElementById('first-use')?.dataset.action==='sessions');
  await covered();await page.locator(`[data-route=${screen}]`).click();await uncovered('menu');
  if(screen==='sessions'){await page.reload();await covered();await page.keyboard.press('Control+k');await page.locator('.ws-command').first().click();await uncovered('Ctrl K');}
  if(screen==='settings'){await page.locator(shown).click();await page.locator('#first-use-reopen').click();await covered();await page.locator('[data-route=settings]').click();await uncovered('Check record sources');}
  results.push({name:'setup-'+screen});await context.close();
 }
 assert.deepEqual(errors,[]);
 console.log(JSON.stringify(results));
}finally{await browser.close();}
