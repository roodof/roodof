// Acceptance checks for the 0.9.34 review, on the invented profiles served by tools/review_fixture.py.
// ROODOF_QA_RECORDS, ROODOF_QA_EMPTY, ROODOF_QA_SLOW and ROODOF_QA_OLD (scenario old-reading) are fixture folders;
// ROODOF_QA_OUT receives screenshots. Pass one part to run it alone. Works and alerts are written to the fixtures only.
import {chromium} from 'playwright';
import {readFile,writeFile,mkdir} from 'node:fs/promises';
import path from 'node:path';
import assert from 'node:assert/strict';
const folder=name=>path.resolve(process.env['ROODOF_QA_'+name]);
const address=async name=>(await readFile(path.join(folder(name),'access.tmp'),'utf8')).trim();
const out=path.resolve(process.env.ROODOF_QA_OUT);await mkdir(out,{recursive:true});
const browser=await chromium.launch({channel:'msedge',headless:true}),errors=[];
async function open(profile,screen,{lang='tr',size=[1240,850],filters={},timezone='Europe/Istanbul',locale='tr-TR'}={}){
 const context=await browser.newContext({viewport:{width:size[0],height:size[1]},timezoneId:timezone,locale}),page=await context.newPage();
 page.on('pageerror',error=>errors.push(screen+': '+error.message));
 const url=new URL(await address(profile));url.searchParams.set('lang',lang);
 url.searchParams.set('view',JSON.stringify({setupDone:true,screen,filters:{days:'30',agent:'all',project:'all',...filters}}));
 await page.goto(url.href);
 await page.waitForFunction(()=>document.documentElement.dataset.boot==='ready'&&usageState.data);return page;
}
const settled=page=>page.waitForFunction(()=>usageState.data?.has_snapshot&&!usageState.loading);
const shot=(page,name,fullPage=false)=>page.screenshot({path:path.join(out,name+'.png'),fullPage});
const go=(page,screen)=>page.locator(`.ws-nav [data-route=${screen}]`).click();
const text=(page,selector)=>page.locator(selector).first().innerText();
const work=(page,title,ids)=>page.evaluate(async([title,ids])=>{
 await performWorkAction({action:'create',title},{});const item=usageState.data.work_items.items.find(row=>row.title===title);
 for(const session of ids)await performWorkAction({action:'link',id:item.id,session},{});return item.id;
},[title,ids]);

const parts={
 // 04, 13
 async drafts(){
  const page=await open('RECORDS','sessions');await settled(page);
  const session=async id=>{await page.evaluate(id=>plerOpenBudgetSession(id),id);await page.waitForFunction(id=>workState.openSession===id&&document.querySelector('#session-budget'),id);};
  const [first,second]=await page.evaluate(()=>usageState.data.sessions.slice(0,2).map(row=>row.id));let saves=0;
  page.on('request',request=>{if(request.method()==='POST'&&request.url().includes('/budgets'))saves++;});
  await session(first);await page.locator('.budget-editor>summary').click();
  await page.fill('#budget-limit','4.321.000');assert.match(await text(page,'.budget-echo'),/4\.321\.000 token/);
  await page.keyboard.press('Control+k');await page.keyboard.type('Ayarlar');await page.keyboard.press('Enter');
  await page.waitForFunction(()=>document.body.dataset.screen==='settings');
  await go(page,'sessions');
  await session(second);assert.notEqual(await page.inputValue('#budget-limit'),'4.321.000');
  await session(first);assert.equal(await page.inputValue('#budget-limit'),'4.321.000');
  assert.ok(await page.locator('#budget-limit').isVisible());assert.ok(await page.locator('.budget-unsaved').isVisible());assert.equal(saves,0);
  await shot(page,'04-draft-kept');
  // A failed save keeps the entry; a good one clears it and starts the watch.
  await page.route('**/api/usage/budgets',route=>route.request().method()==='POST'?route.abort():route.continue());
  await page.locator('.budget-form [type=submit]').click();await page.waitForFunction(()=>document.querySelector('.budget-message').textContent);
  assert.equal(await page.inputValue('#budget-limit'),'4.321.000');await page.unroute('**/api/usage/budgets');
  await page.locator('.budget-form [type=submit]').click();
  await page.waitForFunction(()=>document.querySelector('.budget-unsaved').hidden&&document.querySelector('#session-budget .budget-amount')?.textContent.includes('4.321.000'));
  await go(page,'settings');
  await page.locator('#settings-tab-alerts').click();
  const row=page.locator(`.budget-watch-row[data-budget-id="${first}"]`),shown=await row.innerText();
  const expected=await page.evaluate(id=>usageSessionName(usageState.data.sessions.find(row=>row.id===id)),first);
  assert.ok(shown.includes(expected),shown);assert.match(shown,/Codex|Claude Code/);assert.ok(shown.includes('#'+first.slice(0,6)));
  await shot(page,'13-watch-list');await row.locator('.budget-watch-open').click();
  await page.waitForFunction(id=>workState.openSession===id,first);
 },
 // 06
 async chart(){
  const page=await open('RECORDS','sessions');await settled(page);
  await page.fill('#usage-session-search','shop');await page.waitForTimeout(300);
  await go(page,'overview');
  await page.evaluate(()=>{for(const [id,value] of [['usage-agent','codex'],['usage-period','7']]){const field=document.getElementById(id);field.value=value;field.dispatchEvent(new Event('change',{bubbles:true}));}});
  await page.waitForFunction(()=>usageState.data?.sessions.length===3&&!usageState.loading);
  const chart=await page.evaluate(()=>usageState.data.sessions.map(row=>row.id).sort());
  await page.getByRole('button',{name:/Oturumları incele/}).first().click();await page.waitForFunction(()=>document.body.dataset.screen==='sessions');
  assert.deepEqual(await page.evaluate(()=>plerUI.get().sessions.items.map(row=>row.id).sort()),chart);
  assert.equal(await page.inputValue('#usage-session-search'),'');
  await page.fill('#usage-session-search','api');await page.waitForTimeout(300);await go(page,'overview');await go(page,'sessions');
  assert.equal(await page.inputValue('#usage-session-search'),'api');
 },
 // 05, 19
 async compare(){
  const at=JSON.parse(await readFile(path.join(folder('RECORDS'),'change.json'),'utf8')).at*1000;
  // The whole set holds one session without a known project: no number, but every link explained. Without it the result is numeric.
  await Promise.all([['tr','Europe/Istanbul','en-US','UTC+3',3,true],['en','Asia/Kolkata','tr-TR','UTC+5:30',5.5,true],['tr','America/New_York','tr-TR','UTC-5',-5,false]].map(async([lang,timezone,locale,utc,hour,valid])=>{
   const page=await open('RECORDS','sessions',{lang,timezone,locale,filters:{days:'90'}}),name=lang+(valid?'-valid':'-unknown');await settled(page);
   const ids=await page.evaluate(valid=>usageState.data.sessions.filter(row=>row.agent==='claude-code'&&(!valid||row.project_known!==false&&!/bilinmiyor|unknown/i.test(row.project))).map(row=>row.id),valid);
   const id=await work(page,'Karşılaştırma '+timezone,ids);await page.evaluate(()=>plerUI.setScreen('compare'));
   await page.evaluate(id=>{const pick=document.getElementById('usage-work-select');pick.value=id;pick.dispatchEvent(new Event('change',{bubbles:true}));},id);
   await page.fill('#usage-compare-at',new Date(at+hour*3600e3).toISOString().slice(0,16));
   const chosen=await text(page,'.cmp-chosen');assert.ok(chosen.includes(utc),chosen);
   await page.check('#usage-compare-similar');await page.click('#usage-compare-submit');await page.waitForSelector('#usage-compare-result .comparison-coverage');
   assert.equal(await page.locator('#usage-compare-result .comparison-chart').count()>0,valid,name);
   await page.evaluate(()=>{document.querySelector('.comparison-coverage').open=true;});
   const rows=await page.evaluate(()=>[...document.querySelectorAll('.comparison-coverage section')].map(node=>({line:node.children[1].textContent,listed:node.querySelectorAll('li').length})));
   assert.equal(rows.length,2);
   for(const row of rows){const [counted,linked]=row.line.match(/\d+/g).map(Number).sort((a,b)=>a-b);assert.equal(linked,ids.length,row.line);assert.ok(counted>=4,row.line);assert.equal(row.listed,linked-counted,'every other link has a reason: '+row.line);}
   assert.ok(!/UTC/.test(await text(page,'#usage-compare-result')),'the result uses local time');
   await shot(page,'05-19-compare-'+name,true);
  }));
 },
 // 09
 async sources(){
  const page=await open('RECORDS','settings');await settled(page);const root=folder('RECORDS');
  await page.evaluate(()=>document.dispatchEvent(new CustomEvent('pler-manage-sources')));await page.waitForFunction(()=>!document.querySelector('.source-folder-form fieldset').disabled);
  const check=async(agent,value)=>{await page.selectOption('#source-agent',agent);await page.fill('#source-path',value);await page.click('#source-check');
   await page.waitForFunction(()=>['ready','error'].includes(document.querySelector('#source-message').dataset.state));
   return page.evaluate(()=>({rows:[...document.querySelectorAll('.source-preview li')].map(row=>row.dataset.known),add:!document.querySelector('#source-add').disabled}));};
  for(const [agent,value] of [['claude-code',path.join(root,'claude')],['claude-code',path.join(root,'claude','projects')],['claude-code',path.join(root,'CLAUDE','Projects')],['codex',path.join(root,'codex','sessions')]]){
   const seen=await check(agent,value);assert.ok(seen.rows.length&&seen.rows.every(known=>known==='true'),agent+' '+JSON.stringify(seen));assert.equal(seen.add,false);
  }
  await shot(page,'09-already-read');
  const other=path.join(root,'other-codex');await mkdir(path.join(other,'sessions'),{recursive:true});
  assert.deepEqual(await check('codex',other),{rows:['false'],add:true});await page.click('#source-add');await page.waitForSelector('.source-folder-row');
  await mkdir(path.join(other,'archived_sessions'),{recursive:true});
  const mixed=await check('codex',other);assert.deepEqual([...mixed.rows].sort(),['false','true']);assert.equal(mixed.add,true);await shot(page,'09-mixed');
  await page.click('#source-add');await page.waitForFunction(()=>document.querySelectorAll('.source-folder-row').length===2);
  assert.equal((await check('codex',other)).add,false);assert.equal(await page.locator('.source-folder-row').count(),2);
 },
 // 07, 08, 12, 14
 async quota(){
  const empty=await open('EMPTY','quota');await settled(empty);await empty.waitForSelector('.is-absent');
  assert.match(await text(empty,'.is-absent'),/Ölçüm yok/);await empty.locator('.is-absent button').click();
  await empty.waitForFunction(()=>document.body.dataset.screen==='settings'&&!document.querySelector('#source-folders').closest('[hidden]'));
  const slow=await open('SLOW','quota');
  const early=await slow.evaluate(()=>usageState.data.has_snapshot?null:document.querySelector('.ws-quota-gauges').innerText);
  if(early!==null)assert.ok(!/bulunamadı/.test(early),'no false empty state during a scan: '+early);
  const page=await open('OLD','quota');await settled(page);await page.waitForSelector('.ws-gauge-card');
  const cards=()=>page.locator('.ws-quota-gauges').innerText();let shown=await cards();
  assert.match(shown,/izlemeyi aç/);assert.ok(!/%\d/.test(shown),'an old rate stays hidden: '+shown);await shot(page,'12-old-watch-off');
  await page.check('#usage-live-watch');await page.waitForFunction(()=>/İzleme açık/.test(document.querySelector('.ws-quota-gauges').innerText));await shot(page,'12-old-watch-on');
  await page.evaluate(()=>{const field=document.createElement('input');field.id='qa-edit';document.querySelector('main').append(field);field.focus();});
  await page.waitForFunction(()=>/İzleme bekliyor/.test(document.querySelector('.ws-quota-gauges').innerText));await page.evaluate(()=>document.querySelector('#qa-edit').remove());
  await writeFile(path.join(folder('OLD'),'new-reading'),'1');
  await page.waitForFunction(()=>/%92/.test(document.querySelector('.ws-quota-gauges').innerText)&&/%45/.test(document.querySelector('.ws-quota-gauges').innerText),null,{timeout:25000});await shot(page,'12-new-reading');
  // One command: what the card shows is what it copies, and the plan text no longer names another.
  const command="& 'C:\\Users\\O''Neil Ay\\Roodof.cmd' statusline --install";
  await page.evaluate(()=>{window.__copied='';Object.defineProperty(navigator,'clipboard',{configurable:true,value:{writeText:async value=>{window.__copied=value;}}});});
  for(const setup of [{command,shell:'PowerShell'},null]){
   await page.unroute('**/api/usage?*');await page.route('**/api/usage?*',async route=>{const answer=await route.fetch();await route.fulfill({response:answer,json:{...await answer.json(),claude_setup:setup}});});
   await page.evaluate(()=>{usageState.data.claude_setup='stale';return performUsageLoad();});await page.waitForFunction(()=>usageState.data.claude_setup!=='stale');
   const card=page.locator('.is-unlinked');await card.waitFor();
   if(setup){assert.equal(await card.locator('code').innerText(),command);await card.locator('.ws-unlinked-command button').click();await page.waitForFunction(command=>window.__copied===command,command);await shot(page,'08-command');}
   else{assert.equal(await card.locator('code').count(),0);assert.match(await card.locator('a').getAttribute('href'),/^\/help\?lang=tr#quota$/);}
  }
  await page.evaluate(()=>{document.querySelector('.ws-quota-details').open=true;});
  const scopes=await page.locator('.ws-scope').allInnerTexts();assert.equal(scopes.length,3);assert.match(scopes[0],/Hesap geneli/);assert.match(scopes.join(' '),/Son 30 gün, bütün projeler/);assert.match(scopes.join(' '),/Kullanım filtrelerin: Son 30/);
  await shot(page,'07-scopes',true);
 },
 // 11, 17, 10, 15
 async review(){
  const page=await open('RECORDS','overview');await settled(page);await page.waitForTimeout(500);
  const counted=await page.evaluate(()=>{const value=reviewItems(usageState.data);return {warnings:value.warnings,notices:value.notices.length,issues:value.issues.length,alerts:value.alerts.length,unmeasured:value.unmeasured.length,cards:value.notes.length,total:usageState.data.totals.total_tokens,dated:usageState.data.dated_usage.total_tokens};});
  assert.ok((await text(page,'.review-entry')).startsWith(counted.warnings+' '));
  const note=await text(page,'.ws-time-coverage'),numbers=note.match(/[\d.]+\d/g).map(value=>Number(value.replace(/\./g,'')));
  assert.deepEqual(numbers.slice(0,3),[counted.total,counted.dated,counted.total-counted.dated],note);assert.match(await text(page,'.ws-time-range'),/31 takvim günü/);
  await shot(page,'10-15-total');await page.locator('.review-entry').click();
  assert.equal(await page.locator('#usage-data-guidance-items>li').count(),counted.notices);assert.equal(await page.locator('#usage-quality>li:visible').count(),counted.issues);
  assert.equal(await page.locator('.usage-insight.warn').count(),counted.alerts);assert.ok((await text(page,'.review-summary')).startsWith(counted.warnings+' uyarı'));
  await shot(page,'11-review',true);
  // No session that can be evaluated: a condition, not an observation with zeros.
  const none=await page.evaluate(()=>{const data=structuredClone(usageState.data);data.insights=[{kind:'subsequent_edit',level:'info',title:'x',detail:'',evidence:{eligible_sessions:0,excluded:{missing_targets:2}}}];const value=reviewItems(data);renderUsageInsights(data);
   return {observations:value.observations.length,unmeasured:value.unmeasured.length,card:document.querySelector('#usage-insights .unmeasured')?.innerText};});
  assert.equal(none.observations,0);assert.equal(none.unmeasured,1);assert.match(none.card,/ölçülmedi/);
 },
 // 16, 18, 20
 async layout(){
  const page=await open('RECORDS','sessions',{filters:{days:'90'}});await settled(page);await page.waitForSelector('.grid-status');
  const states=await page.evaluate(()=>[...document.querySelectorAll('#sessions-grid .tabulator-row')].map(row=>[...row.querySelectorAll('.grid-status')].map(cell=>cell.textContent).join(' + ')));
  assert.ok(states.includes('Sınırlı kayıt + Test başarısız'),states.join(' / '));assert.ok(states.some(value=>value.includes('Test görülmedi')));
  const ids=await page.evaluate(()=>usageState.data.sessions.slice(0,2).map(row=>row.id));await work(page,'Ödeme akışı',ids);
  await go(page,'work');await page.waitForSelector('.ws-work-current');await page.waitForTimeout(500);
  assert.equal(await page.locator('#usage-work-create-form').isVisible(),false);assert.equal(await page.locator('#usage-work-rename-form').isVisible(),false);
  const top=selector=>page.evaluate(selector=>document.querySelector(selector).getBoundingClientRect().top,selector);
  assert.ok(await top('.work-outcome')<await top('.ws-link-open'),'goal and outcome come first');assert.equal(await page.locator('#usage-work-selected button.primary:visible').count(),1);await shot(page,'18-work',true);
  await page.locator('.ws-work-new').click();await page.fill('#usage-work-create-title','Yarım taslak');await page.locator('.ws-new-cancel').click();
  assert.equal(await page.locator('#usage-work-create-form').isVisible(),false);await go(page,'sessions');await go(page,'work');
  assert.match(await text(page,'.ws-work-new'),/taslağın duruyor/);await page.locator('.ws-work-new').click();assert.equal(await page.inputValue('#usage-work-create-title'),'Yarım taslak');
  for(const size of [[420,480],[1240,850],[1366,768]]){
   const small=await open('RECORDS','sessions',{size,filters:{days:'90'}});await settled(small);await small.waitForSelector('#sessions-grid .tabulator-row');await small.waitForTimeout(400);
   const fit=await small.evaluate(()=>{const row=document.querySelector('#sessions-grid .tabulator-row').getBoundingClientRect(),token=[...document.querySelectorAll('.tabulator-col')].find(col=>col.getAttribute('tabulator-field')==='tokens').getBoundingClientRect();return {row:row.bottom,token:token.right,width:innerWidth,height:innerHeight,overflow:document.documentElement.scrollWidth-innerWidth,toggle:getComputedStyle(document.querySelector('.wb-filter-toggle')).display};});
   assert.ok(fit.row<=fit.height,'the first session is in view '+JSON.stringify(fit));assert.ok(fit.token<=fit.width,JSON.stringify(fit));assert.ok(fit.overflow<=0,JSON.stringify(fit));assert.equal(fit.toggle==='none',size[0]>760);
   if(size[0]===420){await small.locator('.wb-filter-toggle').click();assert.ok(await small.locator('.usage-filters').isVisible());await small.locator('.wb-filter-toggle').click();}
   await shot(small,'20-sessions-'+size.join('x'));await go(small,'settings');
   const tab=small.locator('#settings-tab-general');await tab.focus();for(let step=0;step<3;step++)await small.keyboard.press('ArrowRight');
   const last=await small.evaluate(()=>{const node=document.activeElement,box=node.getBoundingClientRect();return {id:node.id,right:box.right,bottom:box.bottom,width:innerWidth,height:innerHeight,panel:!document.querySelector('#settings-panel-support').hidden};});
   assert.equal(last.id,'settings-tab-support');assert.ok(last.panel&&last.right<=last.width&&last.bottom<=last.height,JSON.stringify(last));await shot(small,'20-settings-'+size.join('x'));
  }
 }
};
const chosen=process.argv[2]?[process.argv[2]]:Object.keys(parts);
try{for(const name of chosen){await parts[name]();assert.deepEqual(errors,[],name);console.log('ok '+name);}}finally{await browser.close();}
