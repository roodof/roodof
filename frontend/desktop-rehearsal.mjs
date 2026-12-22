// Shared by the desktop checks that run on throwaway packages from tools/update_rehearsal.py.
// ROODOF_QA_UPDATE is their ROOT, ROODOF_QA_OUT receives screenshots, ROODOF_QA_PYTHON may name the Python to use.
import {chromium} from 'playwright';
import {spawn,execFile} from 'node:child_process';
import {readFile,readdir,mkdir} from 'node:fs/promises';
import {promisify} from 'node:util';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
export const root=path.resolve(process.env.ROODOF_QA_UPDATE),out=path.resolve(process.env.ROODOF_QA_OUT),label=path.basename(root);
await mkdir(out,{recursive:true});
const {current,broken,good}=JSON.parse(await readFile(path.join(root,'environment.json'),'utf8'));
export const program=path.join(root,'program','Roodof'),helper=fileURLToPath(new URL('../tools/update_rehearsal.py',import.meta.url));
const visible=process.env.ROODOF_QA_VISIBLE==='1'?['--visible']:[];
export const sleep=ms=>new Promise(done=>setTimeout(done,ms));
const run=promisify(execFile),python=process.env.ROODOF_QA_PYTHON||'python';
export const native=async(...args)=>{const {stdout}=await run(python,['-B',helper,args[0],root,...args.slice(1).map(String),...visible]);return stdout.trim()?JSON.parse(stdout):null;};
export const until=async(what,test,ms=60000)=>{const end=Date.now()+ms;for(;;){const value=await test();if(value)return value;if(Date.now()>end)throw new Error('Timed out: '+what);await sleep(150);}};
// The private desktop lives as long as this process holds it; ROODOF_QA_VISIBLE=1 uses the normal one instead.
const holder=visible.length?null:spawn(python,['-B',helper,'hold',root],{stdio:['pipe','pipe','inherit']});
if(holder)await new Promise((done,failed)=>{holder.stdout.once('data',text=>String(text).startsWith('ready')?done():failed(new Error('No private desktop')));holder.once('exit',()=>failed(new Error('No private desktop')));});
export const launch=()=>{const child=spawn(python,['-B',helper,'start',root,...visible],{stdio:'ignore'});return {child,done:new Promise(done=>child.on('exit',done))};};
export const report=[],note=(name,value)=>{report.push({name,...value});};

// Every window process writes the port of its own debugging endpoint into its private profile folder.
const known=new Set();
export async function nextWindow(ms=90000){
 return until('a new window',async()=>{
  for(const name of await readdir(path.join(root,'tmp')).catch(()=>[])){
   if(!name.startsWith('pler-desktop-')||known.has(name))continue;
   const port=await readFile(path.join(root,'tmp',name,'profile','DevToolsActivePort'),'utf8').then(text=>text.split('\n')[0].trim(),()=>null);if(!port)continue;
   const browser=await chromium.connectOverCDP('http://127.0.0.1:'+port,{timeout:3000}).catch(()=>null);if(!browser)continue;
   const page=await until('its page',()=>browser.contexts()[0]?.pages()[0],5000).catch(()=>null);if(!page)continue;
   known.add(name);return {name,browser,page};
  }},ms);
}
export const ready=page=>page.waitForFunction(()=>(document.documentElement.dataset.boot||'ready')==='ready'&&typeof usageState!=='undefined'&&usageState.data?.has_snapshot,null,{timeout:60000});
// Application windows only: tooltips and menus are windows of their own to Windows.
export const main=list=>list.filter(item=>item.kind==='Chrome_WidgetWin_1'&&item.application);
export const sessions=async()=>(await readdir(path.join(root,'tmp'))).filter(name=>name.startsWith('pler-desktop-')).length;
export const boxes=list=>list.filter(item=>item.kind==='#32770');
export {current,broken,good};
// A finished first setup in Turkish; the rest of the profile is as the fixture made it.
export const profile=path.join(root,'cache','desktop-window.json');
export const settled=JSON.stringify({width:1240,height:850,maximized:false,lang:'tr',tour:true,view:{setupDone:true,screen:'sessions',filters:{days:'30',agent:'all',project:'all'}}});
export async function finish(failure){
 for(let i=0;i<20;i++){const left=await native('windows').catch(()=>[]);if(!left.length)break;for(const item of left)await native('close',item.hwnd).catch(()=>{});await sleep(300);}
 holder?.stdin.end();
 console.log(JSON.stringify(report,null,1));
 if(failure){console.error(String(failure.stack).replace(/access=[a-f0-9]+/g,'access=…'));process.exit(1);}
 process.exit(0);
}
