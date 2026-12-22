import {thresholdNumber,thresholdText} from './threshold.mjs';

// Session controls and a filter-independent watch list. The backend owns observation/alert state.
export function mountBudgets({tr, settings, before}) {
 const text=(a,b)=>tr?a:b;
 const el=(tag,cls,value)=>{const n=document.createElement(tag);if(cls)n.className=cls;if(value)n.textContent=value;return n;};
 const fmt=n=>new Intl.NumberFormat(tr?'tr-TR':'en-US',{maximumFractionDigits:4}).format(n);
 // Name, agent and date identify a session for a person. The short code stays as a secondary detail; the full id does the matching.
 const described=row=>usageState.data?.sessions.find(s=>s.id===row.id)||(row.project?row:null);
 const title=row=>{const session=described(row);return session?usageSessionName(session):text('Bulunamayan oturum','Session not found');};
 const origin=row=>{const session=described(row),at=session&&(session.ended||session.started);
  return [session&&(usageAgents[session.agent]||session.agent),at&&text('son etkinlik ','last activity ')+usageDate(at),'#'+row.id.slice(0,6)].filter(Boolean).join(' · ');};
 // Unsaved thresholds by session, in memory only. They end with a save, with "Discard", or with this page.
 const drafts=new Map();
 const stateNames={checking:text('İlk okuma bekleniyor','Waiting for first read'),watching:text('İzleniyor','Watching'),
  partial:text('Kullanım veya fiyat eksik · eşik uyarısı bekletiliyor','Incomplete usage or pricing · threshold alerts paused'),
  archive:text('Yalnız canlı kayıtlar izlenebilir · saklanan geçmiş var','Live records required · retained history present'),
  missing:text('Oturum bulunamadı · kayıtları yenile','Session not found · refresh records'),
  read_error:text('Kaynak okunamadı · izleme durakladı','Source unreadable · monitoring paused'),
  stale:text('Son okuma güncel değil · izlemeyi kontrol et','Last check is stale · check monitoring'),
  read_limit:text('Kayıt okuma sınırını aşıyor · izleme durakladı','Record read limit reached · monitoring paused')};
 let data={items:[],readable:true}, current=null, panel=null, busy=false, loading=false, failed=false, stopped=false;
 const banner=el('section','budget-banner');banner.hidden=true;banner.setAttribute('aria-label',t('usage_alerts'));before.before(banner);
 const watch=el('section','budget-watch usage-panel');watch.id='budget-watch';
 watch.append(el('h2','',t('usage_alerts')),
  el('p','section-note',text('Bir oturum için kendi token veya dolar eşiğini belirle; hesap kotaların değişmez. Roodof açıkken %80 ve %100’de haber verir. En fazla 20 oturum.',
  'Set your own token or dollar threshold for a session; account limits stay unchanged. Get notified at 80% and 100% while Roodof is open. Up to 20 sessions.')));
 const add=el('button','secondary budget-add',text('Oturum bul ve uyarı kur','Find a session and set an alert'));add.type='button';
 add.addEventListener('click',()=>{window.plerUI.setScreen('sessions');document.getElementById('usage-session-search').focus();});watch.append(add);
 const watchStatus=el('p','section-note');watchStatus.setAttribute('role','status');
 const watchRows=el('div','budget-watch-rows');watch.append(watchStatus,watchRows);
 const watchHelp=el('details','budget-help');watchHelp.append(el('summary','',text('Bildirim ayrıntıları','Notification details')),el('p','section-note',text('Ekran filtreleri izlemeyi etkilemez. Windows bildirim ayarları veya Rahatsız Etmeyin bildirimi gizleyebilir. Uyarılar uygulamada da görünür. Kullanım uyarısı ayarları özel yedeğe dahildir.',
  'Screen filters do not affect monitoring. Windows notification settings or Do not disturb may hide alerts. Alerts also remain visible in the app. Usage alert settings are included in private backups.')));watch.append(watchHelp);
 settings.prepend(watch);
 function metricName(row){return row.metric==='tokens'?'token':'USD · '+t('stat_api');}
 function amountText(row){return (row.amount==null?'—':fmt(row.amount))+' / '+fmt(row.limit)+' '+metricName(row);}
 function stateText(row){return row.state==='watching'&&row.level?text('%'+row.level+' eşiğine ulaşıldı',row.level+'% threshold reached'):stateNames[row.state]||stateNames.checking;}
 function readout(row, box){
  box.replaceChildren();box.dataset.level=String(row?.level||0);
  if(!row){box.append(el('strong','',text('Uyarı kapalı','Alert off')));return;}
  if(box.closest('#session-budget'))box.append(el('small','budget-saved-label',text('Kaydedilmiş uyarı','Saved alert')));
  box.append(el('strong','budget-amount',amountText(row)),el('span','budget-state',stateText(row)));
  if(row.state==='watching'&&row.amount!=null){
   const meter=el('progress','budget-progress');meter.max=row.limit;meter.value=Math.min(row.limit,row.amount);meter.setAttribute('aria-label',text('Kayıtlı kullanım / uyarı eşiği','Recorded use / alert threshold'));box.append(meter);
  }
  if(row.checked_at){const at=new Date(row.checked_at);box.append(el('small','budget-checked',text('Son okuma: ','Last checked: ')+at.toLocaleTimeString(tr?'tr-TR':'en-US')));}
 }
 function render(){
  const focused=document.activeElement;
  const focusedWatch=focused?.closest('.budget-watch-row')?.dataset.budgetId;
  const focusedAction=focused?.classList.contains('budget-remove')?'budget-remove':'budget-watch-open';
  const focusedBanner=focused?.closest('.budget-banner-item')?.dataset.budgetId;
  watchStatus.textContent=failed?text('Uyarı durumu alınamadı. Bağlantı gelince yeniden okunacak.','Could not read alert status. Retrying when connected.'):
   !data.readable?text('Kaydedilmiş eşikler okunamadı. Dosya korunuyor; yeni kayıt yapılmadı.','Saved thresholds could not be read. The file is preserved; no changes were made.'):
   data.items.length?text(data.items.length+' oturum izleme listesinde',data.items.length+' sessions on the watch list'):text('Henüz uyarı eşiği yok.','No thresholds yet.');
  watchRows.replaceChildren();banner.replaceChildren();
  for(const row of data.items){
   const item=el('div','budget-watch-row');item.dataset.budgetId=row.id;
   const name=el('button','text-button budget-watch-open');name.append(el('span','budget-name',title(row)),el('small','budget-origin',origin(row)));name.type='button';name.addEventListener('click',()=>window.plerOpenBudgetSession(row.id));
   const summary=el('div','budget-readout');readout(row,summary);
   const remove=el('button','quiet budget-remove',text('Kapat','Turn off'));remove.type='button';remove.disabled=busy||failed||!data.readable;
   remove.setAttribute('aria-label',text('Uyarıyı kapat: ','Turn off alert: ')+title(row)+' · '+origin(row));remove.addEventListener('click',()=>change(row.id,null,null,row.revision,remove));
   item.append(name,summary,remove);
   if(['missing','archive'].includes(row.state)){
    const reconnect=el('button','secondary',text('Yeniden bağla','Reconnect'));reconnect.type='button';reconnect.addEventListener('click',()=>document.dispatchEvent(new CustomEvent('pler-reconnect-record',{detail:{source:row.id}})));item.append(reconnect);
   }
   watchRows.append(item);
   if(row.level||row.state!=='watching'){
    const alert=el('button','budget-banner-item');alert.type='button';alert.dataset.level=String(row.level||0);alert.dataset.budgetId=row.id;
    alert.append(el('strong','',title(row)),el('span','',stateText(row)+' · '+amountText(row)),el('small','budget-origin',origin(row)));alert.addEventListener('click',()=>window.plerOpenBudgetSession(row.id));banner.append(alert);
   }
  }
  banner.hidden=!banner.childElementCount;
  if(focusedWatch)watchRows.querySelector(`[data-budget-id="${focusedWatch}"] .${focusedAction}`)?.focus({preventScroll:true});
  if(focusedBanner)banner.querySelector(`[data-budget-id="${focusedBanner}"]`)?.focus({preventScroll:true});
  if(panel?.isConnected&&current){
   const row=data.items.find(r=>r.id===current.id),summary=panel.querySelector('.budget-readout');readout(row,summary);summary.hidden=!row;
   panel.querySelector('.budget-editor > summary').textContent=row?text('Uyarıyı düzenle','Edit alert'):text('Uyarı kur','Set an alert');
   const error=panel.querySelector('.budget-connection');error.hidden=!failed&&data.readable;
   error.textContent=failed?text('Bağlantı yok; kaydedilmemiş değişiklikler korunuyor.','No connection; your unsaved changes are kept.'):
    text('Eşik dosyası okunamadı; kaydetme kapalı.','Threshold file unreadable; saving is disabled.');
   panel.querySelector('fieldset').disabled=busy||failed||!data.readable;
   panel.querySelector('.budget-off').hidden=!row;
   panel.querySelector('.budget-off').disabled=busy||!row||failed||!data.readable;
  }
 }
 async function load(){
  if(stopped||loading)return;loading=true;
  try{data=await api('/api/usage/budgets');failed=false;}catch{failed=true;}
  finally{loading=false;render();}
 }
 async function change(id,metric,limit,expected,control){
  if(busy)return;busy=true;control.disabled=true;
  const targetPanel=panel, message=targetPanel?.querySelector('.budget-message');
  try{
   const result=await post('/api/usage/budgets',{id,metric,limit,expected});
   if(!result.ok)throw new Error(result.reason);
   if(metric!==null){const kept=drafts.get(id);if(kept?.metric===metric&&thresholdNumber(kept.limit,metric)===limit)drafts.delete(id);targetPanel?.settled?.(metric,limit);}
   await load();
   if(targetPanel?.isConnected&&id===current?.id){
    targetPanel.dataset.revision=data.items.find(r=>r.id===id)?.revision||'';
    message.textContent=metric===null?text('Uyarı kapatıldı.','Alert turned off.'):
     text('Uyarı kaydedildi. %80 ve %100 için birer bildirim verilir.','Alert saved. One notification each at 80% and 100%.');
   }
  }catch(error){
   if(message?.isConnected)message.textContent=text('Kaydedilemedi. Başka pencerede değiştirilmiş olabilir; son eşiği inceleyip tekrar dene.','Could not save. It may have changed in another window; review the latest threshold and try again.');
   else notice(text('Uyarı kapatılamadı. Yeniden dene.','Could not turn off the alert. Try again.'));
   await load();
   if(targetPanel?.isConnected)targetPanel.dataset.revision=data.items.find(r=>r.id===id)?.revision||'';
  }finally{busy=false;if(control.isConnected)control.disabled=false;render();}
 }
 function open(session, container){
  current=session;
  panel=el('section','session-budget');panel.id='session-budget';panel.dataset.revision=data.items.find(r=>r.id===session.id)?.revision||'';
  const heading=el('div','budget-heading');heading.append(el('h3','',t('usage_alert')));
  const summary=el('div','budget-readout');
  const description=el('p','section-note',text('Roodof açıkken %80 ve %100’de haber verir. Oturumu durdurmaz.',
   'Notifies you at 80% and 100% while Roodof is open. Does not stop the session.'));
  const editor=el('details','budget-editor');editor.append(el('summary','',text('Uyarı kur','Set an alert')));
  const form=el('form','budget-form');const fieldset=el('fieldset','');
  const metricLabel=el('label','',text('Uyarı türü','Alert type'));const select=el('select','');select.id='budget-metric';metricLabel.htmlFor=select.id;
  for(const [value,label] of [['tokens',text('Toplam token','Total tokens')],['usd',text('Dolar · API fiyat karşılığı','Dollars · API price equivalent')]]){const option=el('option','',label);option.value=value;select.append(option);}
  const limitLabel=el('label','',text('Uyarı eşiği','Alert threshold'));const input=el('input','');input.type='text';input.inputMode='decimal';input.autocomplete='off';input.maxLength=32;input.id='budget-limit';input.required=true;limitLabel.htmlFor=input.id;
  const row=data.items.find(r=>r.id===session.id);select.value=row?.metric||'tokens';input.value=thresholdText(row?.limit||(Math.floor(session.total_tokens/100000)+1)*100000,select.value);
  // The field keeps the text as typed; bounds and the read number live beside it.
  let least=1,most=1e12;const typed=()=>thresholdNumber(input.value,select.value);
  const saved={metric:select.value,limit:input.value},draft=drafts.get(session.id);
  const unsaved=el('p','section-note budget-unsaved');unsaved.setAttribute('role','status');
  const discard=el('button','quiet budget-discard',text('Değişikliği bırak','Discard change'));discard.type='button';
  // Keep what was typed, not a corrected number: an unfinished entry must come back as it was.
  function keepDraft(){
   if(select.value===saved.metric&&input.value===saved.limit)drafts.delete(session.id);else drafts.set(session.id,{metric:select.value,limit:input.value});
   showDraft();
  }
  function showDraft(){const open=drafts.has(session.id);discard.hidden=!open;unsaved.hidden=!open;
   unsaved.textContent=open?text('Kaydedilmedi. İzleme bu değerle başlamaz; oturuma dönünce burada durur.','Not saved. Monitoring does not use this value; it stays here when you return to this session.'):'';}
  panel.settled=(metric,limit)=>{saved.metric=metric;saved.limit=typed()===limit?input.value:thresholdText(limit,metric);showDraft();};
  const helper=el('p','section-note budget-metric-note');helper.id='budget-metric-note';input.setAttribute('aria-describedby',helper.id);
  const presets=el('div','budget-presets');presets.setAttribute('role','group');presets.setAttribute('aria-label',text('Hızlı eşik seçimi','Quick threshold choices'));
  const echo=el('p','section-note budget-echo');echo.setAttribute('aria-live','polite');
  const warning=el('p','budget-limit-warning');warning.id='budget-limit-warning';warning.hidden=true;input.setAttribute('aria-describedby',helper.id+' '+warning.id);
  function syncLimit(){
   const amount=select.value==='tokens'?session.total_tokens:session.api_priced_share?session.api_usd:null;
   const value=typed(),valid=value>=least&&value<=most&&Math.abs(value*1000-Math.round(value*1000))<1e-6;
   input.setCustomValidity(valid||!input.value.trim()?'':text('Bir sayı yaz: 4321000 veya 4.321.000. Dolar için 12,50; bin dolar için 1000.','Enter a number: 4321000 or 4,321,000. For dollars 12.50; for a thousand dollars 1000.'));
   echo.textContent=valid?text('Okunan eşik: ','Threshold read: ')+(select.value==='usd'?'$':'')+fmt(value)+(select.value==='tokens'?' token'+(tr?'':'s'):''):'';
   const past=amount!=null&&valid&&amount>=value;warning.hidden=!past;
   warning.textContent=past?text('Kayıtlı kullanım bu eşiğe ulaşmış. Kaydedince ilk uygun kontrolde uyarı gelebilir.','Recorded usage has already reached this threshold. Saving may trigger an alert on the first eligible check.'):'';
   for(const button of presets.children)button.setAttribute('aria-pressed',String(Number(button.dataset.limit)===value));
  }
  function buildPresets(){
   presets.replaceChildren();const tokens=select.value==='tokens',step=tokens?100000:5;
   const amount=tokens?session.total_tokens:session.api_priced_share?session.api_usd:0;
   const base=(Math.floor(amount/step)+1)*step;
   for(const multiple of [1,2,5]){const value=base*multiple;if(value>most)continue;const button=el('button','budget-preset',(tokens?'':'$')+fmt(value));button.type='button';button.dataset.limit=String(value);button.addEventListener('click',()=>{input.value=String(value);syncLimit();message.textContent='';keepDraft();});presets.append(button);}
   syncLimit();
  }
  function syncMetric(){least=select.value==='tokens'?1:.001;most=select.value==='tokens'?1e12:1e6;helper.textContent=select.value==='tokens'?
   text('Oturumun başından itibaren toplam token: girdi + önbellek + çıktı.',
    'Total tokens since the session began: input + cache + output.'):
   text('Gerçek fatura veya abonelik harcaması değildir. Fiyatı/kullanımı eksik oturumlarda uyarı bekletilir.',
    'Not an actual bill or subscription spend. Alerts pause when pricing or usage is incomplete.');buildPresets();}
  select.addEventListener('change',()=>{syncMetric();input.value=presets.firstElementChild?.dataset.limit||(select.value==='tokens'?'100000':'5');syncLimit();message.textContent='';keepDraft();});input.addEventListener('input',()=>{syncLimit();message.textContent='';keepDraft();});
  if(draft){select.value=draft.metric;input.value=draft.limit;}
  syncMetric();showDraft();
  discard.addEventListener('click',()=>{select.value=saved.metric;syncMetric();input.value=saved.limit;syncLimit();drafts.delete(session.id);showDraft();input.focus();});
  const metricGroup=el('div','budget-field');metricGroup.append(metricLabel,select);const limitGroup=el('div','budget-field');limitGroup.append(limitLabel,input);
  const save=el('button','primary',text('Uyarıyı kaydet','Save alert'));save.type='submit';
  fieldset.append(metricGroup,limitGroup,echo,presets,helper,warning,unsaved,save,discard);form.append(fieldset);
  const off=el('button','quiet budget-off',text('Uyarıyı kapat','Turn off alert'));off.type='button';
  const ownPanel=panel;
  off.addEventListener('click',()=>change(session.id,null,null,ownPanel.dataset.revision||null,off));
  form.addEventListener('submit',event=>{event.preventDefault();if(!input.reportValidity())return;change(session.id,select.value,typed(),ownPanel.dataset.revision||null,save);});
  const message=el('p','budget-message');message.setAttribute('role','status');
  const connection=el('p','section-note budget-connection');connection.hidden=true;
  const help=el('details','budget-help');help.append(el('summary','',text('Uyarı nasıl çalışır?','How does the alert work?')),
   el('p','section-note',text('Yaklaşık 10 saniyede bir kontrol edilir. Kayıt gecikebilir, eşik aşılabilir. Reasoning ikinci kez eklenmez; token eşiği bağlam penceresi veya hesap kotası değildir. Değişen eşik bildirimleri yeniden etkinleştirir. Roodof kapanınca izleme durur.',
    'Checked about every 10 seconds. Logs may arrive late and usage may exceed the threshold. Reasoning is not counted twice; a token threshold is not a context window or account quota. Changing the threshold re-enables notifications. Closing Roodof stops monitoring.')));
  editor.append(form,off,help);if(draft)editor.open=true;panel.append(heading,description,summary,editor,message,connection);
  const anchor=container.querySelector('.wb-session-usage,.wb-session-metrics');if(anchor)anchor.after(panel);else container.prepend(panel);
  render();load();
 }
 window.plerOpenBudgetSession=id=>{if(/^[a-f0-9]{24}$/.test(id))inspectUsageSession(id);};
 const timer=setInterval(load,5000);load();
 window.addEventListener('pagehide',()=>{stopped=true;clearInterval(timer);},{once:true});
 return {open,close(){current=null;panel=null;},load};
}
