import {getView,saveView} from './view-preferences.js';
import {enterRows,cancelRowEntry} from './feedback.js';
import {TabulatorFull as Tabulator} from 'tabulator-tables';

// The controller filters and orders the complete snapshot, and owns every write.
// The grid renders that order without adding a second, page-local sort.
export function mountSessionsGrid({tr,list,inspector}) {
 const $=id=>document.getElementById(id);
 const text=(en,turkish)=>tr?turkish:en;
 const node=(tag,cls,value)=>{const n=document.createElement(tag);if(cls)n.className=cls;if(value!=null)n.textContent=value;return n;};
 const legacy=list.closest('.table-scroll');
 const host=node('div','sessions-grid');host.id='sessions-grid';legacy.before(host);
 const tools=document.querySelector('.wb-list-tools');
 const options=node('details','grid-options');options.append(node('summary','',text('Columns','Sütunlar')));
 const menu=node('div','grid-column-menu');options.append(menu);
 document.querySelector('.session-controls').append(options);
 const search=$('usage-session-search'),searchWrap=search.parentElement;
 searchWrap.classList.add('session-search');
 search.placeholder=text('Search by session title, project or model…','Oturum başlığı, proje veya model ara…');
 const shortcut=node('kbd','session-search-key','/');shortcut.setAttribute('aria-hidden','true');searchWrap.append(shortcut);
 search.setAttribute('aria-keyshortcuts','/');
 document.addEventListener('keydown',event=>{
  if(event.key!=='/'||event.ctrlKey||event.metaKey||event.altKey||event.target.isContentEditable||event.target.closest('input,textarea,select')||document.querySelector('dialog[open]')||window.plerUI.get().screen!=='sessions'||document.body.dataset.setupOpen==='true')return;
  event.preventDefault();search.focus();
 });
 const footer=node('div','grid-footer');
 const count=$('usage-session-count');footer.append(count);
 const hint=node('span','grid-scroll-hint',text('Scroll sideways for the other columns →','Diğer sütunlar için yana kaydır →'));
 footer.append(hint);host.after(footer);tools.hidden=true;
 const activeId=()=>inspector.open&&typeof workState!=='undefined'?workState.openSession:null;
 const open=id=>{const before=document.activeElement;const session=usageState.data?.sessions.find(s=>s.id===id);if(session)openUsageSession(session);if(before?.closest('#sessions-grid'))before.focus({preventScroll:true});};
 const formatNum=n=>Number(n).toLocaleString(tr?'tr-TR':'en-US');
 const safeDate=v=>{if(!v)return text('Not recorded','Kaydedilmedi');const d=new Date(v);return Number.isFinite(d.getTime())?new Intl.DateTimeFormat(tr?'tr-TR':'en-GB',{day:'2-digit',month:'short',hour:'2-digit',minute:'2-digit'}).format(d):text('Unknown','Bilinmiyor');};
 const filterAgent=value=>{$('usage-agent').value=value;$('usage-agent').dispatchEvent(new Event('change',{bubbles:true}));};
 const project=cell=>{
  const row=cell.getRow().getData(),wrap=node('div','grid-project'),label=node('div','grid-identity');
  const button=node('button','grid-project-name',row.title||row.workTitles[0]||row.project+' · '+safeDate(row.started||row.ended));button.type='button';
  button.title=button.textContent;button.setAttribute('aria-label',button.textContent+' · '+row.agentName+' · '+safeDate(row.ended)+' · '+text('Open session','Oturumu aç'));
  button.addEventListener('click',e=>{e.stopPropagation();open(row.id);});
  const meta=node('div','grid-session-meta');
  const agent=node('button','grid-agent-filter '+(row.agent==='codex'?'is-codex':'is-claude'),row.agentName);agent.type='button';agent.title=text('Show only ','Yalnızca ')+row.agentName;
  agent.addEventListener('click',e=>{e.stopPropagation();filterAgent(row.agent);});
  const time=node('time','',safeDate(row.ended));if(row.ended)time.dateTime=row.ended;
  meta.append(agent,node('span','grid-meta-divider','·'),time);
  label.append(button,meta);
  if(row.title||row.workTitles.length)label.append(node('span','grid-project-path',row.project+(row.workTitles.length>1?' · +'+(row.workTitles.length-1)+' '+text('work','iş'):'')));
  wrap.append(label);return wrap;
 };
 const review=cell=>{
  const row=cell.getRow().getData(),select=node('select','grid-review');select.setAttribute('aria-label',text('Review session ','Oturumu değerlendir ')+row.id.slice(0,8));
  for(const [value,label] of [['',text('Not reviewed','Değerlendirilmedi')],['useful',text('Useful','İşe yaradı')],['wasted',text('Wasted','Boşa gitti')]]){const o=node('option','',label);o.value=value;select.append(o);}
  select.value=['useful','wasted'].includes(row.verdict)?row.verdict:'';select.disabled=usageState.stopped||usageState.data?.verdicts?.readable===false;
  select.addEventListener('change',async()=>{
   const desired=select.value||null;select.value=['useful','wasted'].includes(row.verdict)?row.verdict:'';select.disabled=true;
   await setVerdict(row.id,desired);
   const saved=usageState.data?.sessions.find(s=>s.id===row.id)?.verdict;
   if(select.isConnected){select.value=['useful','wasted'].includes(saved)?saved:'';select.disabled=usageState.stopped||usageState.data?.verdicts?.readable===false;}
   refresh();
  });return select;
 };
 const fields=[
  {title:text('Session · click to open','Oturum · açmak için tıkla'),field:'project',minWidth:170,widthGrow:3,formatter:project},
  {title:text('Recorded tokens','Kayıtlı token'),field:'tokens',width:133,hozAlign:'right',headerHozAlign:'right',formatter:cell=>node('span','grid-number',formatNum(cell.getValue()))},
  // Two separate questions: how completely the session was read, and how its last visible test run ended.
  {title:text('Record quality','Kayıt kalitesi'),field:'status',width:136,formatter:cell=>{const row=cell.getRow().getData(),wrap=node('div','grid-stack');wrap.append(node('span','grid-status '+row.statusKind,cell.getValue()));if(row.stops)wrap.append(node('small','grid-stops',row.stops));return wrap;}},
  {title:text('Test result','Test sonucu'),field:'test',width:136,formatter:cell=>node('span','grid-status '+cell.getRow().getData().testKind,cell.getValue())},
  {title:text('Review','Değerlendirme'),field:'verdict',width:178,visible:false,formatter:review},
  {title:text('Agent','Ajan'),field:'agent',width:112,visible:false,formatter:cell=>cell.getRow().getData().agentName},
  {title:text('Last active','Son etkinlik'),field:'ended',width:165,visible:false,formatter:cell=>safeDate(cell.getValue())},
  {title:text('Models','Modeller'),field:'models',width:225,minWidth:180,visible:false,formatter:'plaintext'},
  {title:text('Model calls','Model çağrıları'),field:'calls',width:140,visible:false,hozAlign:'right',formatter:cell=>cell.getValue()==null?text('Unknown','Bilinmiyor'):formatNum(cell.getValue())},
  {title:text('Session code','Oturum kodu'),field:'id',width:140,visible:false,formatter:cell=>node('code','grid-code',cell.getValue().slice(0,8))}
 ];
 let ready=false,signature='',orderSignature='',renderRequest=0,lastWidth=0,adjustingWidth=false,focusRequest=0;
 const savedColumns=[...getView().columns];
 if(savedColumns.length&&!savedColumns.some(c=>c.field==='test'))savedColumns.splice(savedColumns.findIndex(c=>c.field==='status')+1||savedColumns.length,0,{field:'test',visible:true,width:136});
 let projectWidth=savedColumns.find(c=>c.field==='project')?.width;
 const grid=new Tabulator(host,{
  height:470,layout:'fitColumns',rowHeight:64,index:'id',data:[],columns:fields.map(f=>({...f})),movableColumns:true,
  columnDefaults:{minWidth:80,resizable:true,vertAlign:'middle',headerSort:false},placeholder:'',
  persistence:{columns:true},persistenceID:'pler-sessions-columns-v5',persistenceMode:'local',
  persistenceWriterFunc:(id,type,data)=>{
   if(type!=='columns')return;
   saveView({columns:data.map(c=>({field:c.field,visible:c.visible,...(c.field==='project'?(projectWidth?{width:projectWidth}:{}):{width:c.width})}))});
  },
  persistenceReaderFunc:(_id,type)=>{
   if(type!=='columns'||!savedColumns.length)return false;
   // Keep the preferred identity width separate so narrowing a window cannot overwrite it.
   return savedColumns.map(c=>c.field==='project'?{field:c.field,visible:true}:c);
  },
  rowFormatter:row=>{const element=row.getElement(),id=row.getData().id;const selected=id===activeId();element.dataset.sessionId=id;element.classList.toggle('grid-row-open',selected);element.setAttribute('aria-selected',String(selected));},renderVertical:'virtual'
 });
 function focusRow(id){
  const request=++focusRequest;
  const focus=()=>{const row=grid.getRow(id);if(row)row.getElement().querySelector('.grid-project-name')?.focus({preventScroll:true});};
  focus();
  // Tabulator finishes some width-driven row replacements on the next frame.
  // Retry only lost focus, and never supersede a newer row action or another control.
  const restore=()=>{if(request===focusRequest&&document.activeElement===document.body)focus();};
  requestAnimationFrame(()=>{restore();requestAnimationFrame(restore);});
 }
 function resize(){
  if(!ready||!host.offsetWidth)return;
  const focused=document.activeElement,focusedId=focused?.closest('.tabulator-row')?.dataset.sessionId;
  const focusedSelector=focused?.matches('.grid-project-name')?'.grid-project-name':focused?.matches('.grid-agent-filter')?'.grid-agent-filter':focused?.matches('.grid-review')?'.grid-review':null;
  const room=innerHeight-host.getBoundingClientRect().top-62;grid.setHeight(Math.max(245,Math.min(760,room)));const changed=Math.abs(lastWidth-host.clientWidth)>2;lastWidth=host.clientWidth;grid.redraw(changed);
  // In a narrow window the identity and the token total fit together; the other columns follow sideways.
  const narrow=host.clientWidth<520,wanted=projectWidth||(narrow?260:0);
  if(wanted){const width=narrow?Math.max(170,Math.min(wanted,host.clientWidth-135)):Math.min(wanted,Math.max(260,host.clientWidth-300));const column=grid.getColumn('project');if(Math.abs(column.getWidth()-width)>1){adjustingWidth=true;column.setWidth(width);adjustingWidth=false;}}
  // Opening the inspector changes the grid width and can replace its focused button.
  // Restore that logical control without taking focus from another part of the page.
  if(focusedId&&focusedSelector&&document.activeElement===document.body){const row=grid.getRow(focusedId);if(row)row.getElement().querySelector(focusedSelector)?.focus({preventScroll:true});}
  requestAnimationFrame(()=>{const holder=host.querySelector('.tabulator-tableholder');hint.hidden=!holder||holder.scrollWidth<=holder.clientWidth+2;});
 }
 function syncSelection(){
  if(!ready)return;const selected=activeId(),visible=grid.getRows('active'),index=visible.findIndex(r=>r.getData().id===selected);
  const buttons=[...document.querySelectorAll('.wb-inspector-tools button')];
  if(buttons.length===2){buttons[0].disabled=index<=0;buttons[1].disabled=index<0||index>=visible.length-1;}
  const counter=document.querySelector('.wb-inspector-tools>span');if(counter)counter.textContent=index<0?'':`${index+1} / ${visible.length}`;
  paintSelection();
 }
 function paintSelection(){if(!ready)return;const selected=activeId();
  // Touch rendered rows only: getElement() would allocate a DOM node for every unloaded row.
  for(const element of host.querySelectorAll('.tabulator-row')){const yes=element.dataset.sessionId===selected;element.classList.toggle('grid-row-open',yes);element.setAttribute('aria-selected',String(yes));}
 }
 function refresh(){
  if(!ready)return;
  const projection=window.plerUI.get().sessions;if(!projection)return;
  const {items:sessions,total,works}=projection;
  const titles=new Map();for(const work of works)for(const id of work.session_ids){if(!titles.has(id))titles.set(id,[]);titles.get(id).push(work.title);}
  const data=sessions.map(s=>{
   const limited=sessionHasQualityLimits(s),status=limited?text('Limited record','Sınırlı kayıt'):text('Complete record','Tam kayıt'),kind=limited?'limited':'neutral';
   const stops=s.errors||s.aborted?text('Errors / stops','Hata / kesinti')+' · '+formatNum(s.errors+s.aborted):'';
   const run=s.checks?.test,[test,testKind]=!run?.runs?[text('No test seen','Test görülmedi'),'none']:run.last==='failed'?[text('Test failed','Test başarısız'),'failed']:
    run.last==='passed'?[text('Test passed','Test geçti'),'passed']:[text('Result unknown','Sonuç bilinmiyor'),'none'];
   return {id:s.id,title:s.title,started:s.started,project:s.project,agent:s.agent,agentName:s.agent==='codex'?'Codex':'Claude Code',ended:s.ended,tokens:s.total_tokens,verdict:s.verdict||'',status,statusKind:kind,stops,test,testKind,models:s.models.map(m=>m.model==='unknown'?text('Unknown','Bilinmiyor'):m.model).join(', '),calls:s.calls_complete?s.calls:null,workTitles:titles.get(s.id)||[]};
  });
  count.textContent=total===data.length?text(`${formatNum(total)} sessions`,`${formatNum(total)} oturum`):text(`${formatNum(data.length)} of ${formatNum(total)} sessions`,`${formatNum(total)} oturumdan ${formatNum(data.length)} gösteriliyor`);
  const next=JSON.stringify(data);
  const focused=document.activeElement,id=focused?.closest('.tabulator-row')?.dataset.sessionId,selector=focused?.matches('.grid-review')?'.grid-review':focused?.matches('.grid-agent-filter')?'.grid-agent-filter':'.grid-project-name';
  if(next!==signature){
   const order=JSON.stringify(data.map(row=>row.id)),changedOrder=order!==orderSignature,request=++renderRequest;
   signature=next;orderSignature=order;cancelRowEntry();
   grid.replaceData(data).then(()=>{
    if(request!==renderRequest)return;
    syncSelection();resize();const row=id&&grid.getRow(id);
    if(row&&document.activeElement===document.body)row.getElement().querySelector(selector)?.focus({preventScroll:true});
    if(changedOrder&&host.offsetWidth)enterRows(grid.getRows('visible').map(r=>r.getElement()));
   });
  }else{syncSelection();resize();}
 }
 function renderMenu(){
  menu.replaceChildren(node('p','grid-menu-note',text('Drag column headings to reorder. Drag their edges to resize.','Sıralamak için sütun başlığını, genişletmek için kenarını sürükle.')));
  for(const field of fields){
   const label=node('label'),input=node('input');input.type='checkbox';input.checked=grid.getColumn(field.field)?.isVisible()??field.visible!==false;input.disabled=field.field==='project';
   input.addEventListener('change',()=>{const col=grid.getColumn(field.field);input.checked?col.show():col.hide();resize();});label.append(input,node('span','',field.title));menu.append(label);
  }
  const reset=node('button','grid-reset',text('Reset view','Görünümü sıfırla'));reset.type='button';reset.addEventListener('click',()=>{projectWidth=undefined;saveView({columns:[]});grid.setColumns(fields.map(f=>({...f})));renderMenu();resize();});menu.append(reset);
 }
 options.addEventListener('toggle',()=>{if(options.open&&ready)renderMenu();});
 document.addEventListener('click',event=>{if(options.open&&!options.contains(event.target))options.open=false;});
 grid.on('tableBuilt',()=>{ready=true;legacy.hidden=true;document.body.classList.add('tabulator-sessions');refresh();resize();});
 grid.on('scrollVertical',()=>{cancelRowEntry();paintSelection();});
 grid.on('renderComplete',paintSelection);
 grid.on('rowClick',(event,row)=>{if(event.target.closest('button,select,input,a'))return;open(row.getData().id);row.getElement().querySelector('button')?.focus({preventScroll:true});});
 grid.on('columnResized',column=>{
  if(adjustingWidth)return;
  const field=column.getField(),width=column.getWidth();
  if(field==='project')projectWidth=width;
  saveView({columns:grid.getColumnLayout().map(c=>({...c,...(c.field==='project'?{width:projectWidth}:c.field===field?{width}:{} )}))});
  // fitColumns reuses definition widths on resize, so update the user's explicit choice too.
  const updated=field==='project'?Promise.resolve():column.updateDefinition({width});
  updated.then(()=>{if(options.open)renderMenu();resize();});
 });
 window.plerUI.subscribe(['sessions'],refresh);
 window.plerUI.subscribe(['selection'],syncSelection);
 window.plerUI.useSessionGrid();
 const showSession=window.plerShowSession;window.plerShowSession=(...args)=>{showSession(...args);requestAnimationFrame(resize);};
 inspector.addEventListener('close',()=>requestAnimationFrame(resize));
 new ResizeObserver(resize).observe(host);
 window.addEventListener('resize',resize);
 host.addEventListener('keydown',event=>{
  if(!['ArrowUp','ArrowDown','Enter'].includes(event.key)||event.target.isContentEditable||event.target.closest('select,input,textarea'))return;
  // Let a nested control perform its native Enter action (e.g. filtering by agent).
  if(event.key==='Enter'&&event.target.closest('button,a,[role="button"],[role="link"],[role="checkbox"],[role="switch"],[role="combobox"]'))return;
  const visible=grid.getRows('active'),current=visible.findIndex(r=>r.getData().id===event.target.closest('.tabulator-row')?.dataset.sessionId);if(current<0)return;event.preventDefault();
  const row=visible[Math.max(0,Math.min(visible.length-1,current+(event.key==='ArrowDown'?1:event.key==='ArrowUp'?-1:0)))];open(row.getData().id);focusRow(row.getData().id);
 });
 const step=delta=>{const rows=grid.getRows('active'),i=rows.findIndex(r=>r.getData().id===activeId());if(i<0)return;const row=rows[Math.max(0,Math.min(rows.length-1,i+delta))];open(row.getData().id);row.scrollTo().catch(()=>{});};
 for(const [i,button] of [...document.querySelectorAll('.wb-inspector-tools button')].entries())button.addEventListener('click',event=>{event.stopImmediatePropagation();step(i===0?-1:1);},true);
 refresh();return grid;
}
