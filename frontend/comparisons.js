import {createElement, GitCompareArrows, Link2, Plus, CalendarDays, History} from 'lucide';

// Keep a single owner for work selection, draft changes and link writes. These
// controls are also usable in the plain page when the desktop bundle isn't loaded.
export function mountComparisons({tr,page,ui,show,workView}){
  const $=id=>document.getElementById(id);
  const label=(en,local)=>tr?local:en;
  const el=(tag,cls,text)=>{
    const node=document.createElement(tag);
    if(cls)node.className=cls;
    if(text)node.textContent=text;
    return node;
  };
  const button=(text,icon,cls,action)=>{
    const node=el('button',cls);node.type='button';
    node.append(createElement(icon,{width:16,height:16,'aria-hidden':'true'}),el('span','',text));
    node.addEventListener('click',action);
    return node;
  };
  const original=$('usage-work-select'),create=$('usage-work-create-form');
  const createHome=create.parentNode,createTitle=$('usage-work-create-title');
  const defaultPlaceholder=createTitle.placeholder;
  const past=$('usage-compare'),weekly=$('usage-work-followups');
  const shortcut=button(label('Compare usage','Kullanımı karşılaştır'),GitCompareArrows,'secondary cmp-shortcut',()=>show('compare',true));
  past.before(shortcut);
  const scope=el('section','cmp-scope usage-panel');
  const heading=el('h2','',label('Which sessions belong together?','Hangi oturumlar aynı işe ait?'));
  const hint=el('p','section-note');
  const actions=el('div','cmp-actions'),select=el('select');
  select.setAttribute('aria-label',label('Choose work','İş seç'));
  select.addEventListener('change',()=>{
    original.value=select.value;
    original.dispatchEvent(new Event('change',{bubbles:true}));
  });
  const count=el('span','cmp-count');
  const link=button(label('Link sessions','Oturumları bağla'),Link2,'secondary',workView.openPicker);
  const add=button(label('New work','Yeni iş'),Plus,'quiet',()=>{
    creating=!creating;paint();
    if(creating)createTitle.focus();
  });
  const manage=button(label('Manage work','İşleri yönet'),GitCompareArrows,'quiet',()=>show('work',true));
  actions.append(select,count,link,add,manage);
  scope.append(heading,actions,hint);

  const modes=el('div','cmp-modes');
  modes.setAttribute('role','group');
  modes.setAttribute('aria-label',label('Comparison type','Karşılaştırma türü'));
  const history=button(label('Past change','Geçmiş değişiklik'),History,'',()=>choose('past'));
  const tracking=button(label('Track a change','Değişiklik takibi'),CalendarDays,'',()=>choose('weekly'));
  modes.append(history,tracking);
  const panels=el('div','cmp-panels');panels.id='comparison-content';
  const guide=el('section','cmp-guide usage-panel');
  const guideHeading=el('h2'),guideText=el('p','section-note');
  guide.append(guideHeading,guideText);
  panels.append(modes,guide,past,weekly);
  for(const panel of [past,weekly]){
    const summary=panel.querySelector('summary');
    summary.hidden=true;
    panel.setAttribute('aria-label',summary.textContent);
  }
  page.append(scope,panels);
  history.setAttribute('aria-controls',past.id);tracking.setAttribute('aria-controls',weekly.id);
  let mode=weekly.open?'weekly':'past',creating=false,previous='',optionsKey='';
  function choose(next){
    mode=next;
    const active=mode==='past';
    history.setAttribute('aria-pressed',String(active));tracking.setAttribute('aria-pressed',String(!active));
    const ready=guide.hidden&&!panels.hidden;
    past.hidden=!ready||!active;weekly.hidden=!ready||active;
    past.open=ready&&active;
    weekly.open=ready&&!active&&ui.get().screen==='compare';
    if(!guide.hidden){
      guideHeading.textContent=active
        ?label('Already changed your workflow?','Çalışma şeklini daha önce mi değiştirdin?')
        :label('Trying a change today?','Bugün yeni bir şey mi deniyorsun?');
      guideText.textContent=active
        ?label('Link at least 3 similar sessions from the 7 days before the change and 3 from the 7 days after it. Then enter the date and time to compare tokens per response.',
          'Değişiklikten önceki 7 günden ve sonraki 7 günden en az üçer benzer oturum bağla. Ardından değişikliğin tarihini ve saatini girerek yanıt başına token kullanımını karşılaştır.')
        :label('Link at least 3 similar sessions from the last 7 days and save what you are changing. Link 3 or more similar sessions over the next 7 days to review the difference.',
          'Son 7 günden en az 3 benzer oturum bağla ve neyi değiştirdiğini kaydet. Farkı görebilmek için önümüzdeki 7 gün içinde en az 3 benzer oturum daha bağla.');
    }
    if(weekly.open&&!workBlocked())loadFollowups();
  }

  // The backend uses half-open UTC intervals. Show exact local endpoints, even
  // across a daylight-saving boundary, rather than subtracting calendar days.
  const timeline=el('div','cmp-timeline');
  const when=$('usage-compare-at'),week=7*24*60*60*1000;
  // The native field follows the system's own day/month order. Repeat the chosen moment in words.
  const chosen=el('output','cmp-chosen');chosen.htmlFor=when.id;when.after(chosen);
  const zone=new Intl.DateTimeFormat('en-GB',{timeZoneName:'shortOffset'});
  const sections=['compare_before','compare_after'].map(key=>{
    const section=el('div'),range=el('span');
    section.append(el('strong','',t(key)),range);timeline.append(section);
    return range;
  });
  const pivot=el('span','cmp-pivot',label('Change','Değişiklik'));
  sections[0].parentNode.after(pivot);
  function dates(){
    const at=new Date(when.value).getTime();
    const valid=Number.isFinite(at);
    chosen.textContent=valid?followDate(at)+' · '+label('local time','yerel saat')+' ('+zone.formatToParts(at).find(part=>part.type==='timeZoneName').value.replace('GMT','UTC')+')':'';
    sections[0].textContent=valid?followDate(at-week)+' – '+followDate(at):label('Previous 7 days','Önceki 7 gün');
    sections[1].textContent=valid?followDate(at)+' – '+followDate(at+week):label('Next 7 days','Sonraki 7 gün');
  }
  when.addEventListener('input',dates);
  $('usage-compare-form').querySelector('.check-label').before(timeline);
  const title=el('h2','',label('When did your workflow change?','Çalışma şeklin ne zaman değişti?'));
  past.querySelector('summary').after(title);
  const weeklyTitle=el('h2','',label('Weekly comparisons','Haftalık karşılaştırmalar'));
  weekly.querySelector('summary').after(weeklyTitle);
  function paint(){
    const state=ui.get();
    if(state.screen!=='compare'){
      if(create.parentNode!==createHome){createHome.prepend(create);createTitle.placeholder=defaultPlaceholder;createTitle.disabled=workBlocked();}
      if(weekly.open)weekly.open=false;
      return;
    }
    const data=state.data,projection=data?.work_items;
    const readable=projection?.readable===true,items=readable?projection.items:[];
    const item=readable?selectedWork():null,locked=workBlocked();
    const key=JSON.stringify(items.map(item=>[item.id,item.title]));
    if(key!==optionsKey){
      optionsKey=key;
      select.replaceChildren(...items.map(item=>new Option(item.title+' · #'+item.id.slice(0,8),item.id)));
    }
    if(previous!==item?.id){
      previous=item?.id;creating=false;
    }
    select.value=item?.id||'';
    const needsTitle=readable&&(!item||creating);
    if(needsTitle&&create.parentNode!==scope)scope.append(create);
    create.hidden=!needsTitle;
    if(!needsTitle&&create.parentNode!==createHome)createHome.prepend(create);
    createTitle.placeholder=needsTitle?label('For example, reviewing pull requests','Örneğin, kod değişikliklerini inceleme'):defaultPlaceholder;
    createTitle.disabled=locked;
    select.hidden=count.hidden=link.hidden=add.hidden=!item;
    manage.hidden=readable&&!item;
    actions.hidden=readable&&!item;
    link.disabled=add.disabled=select.disabled=locked;
    add.setAttribute('aria-expanded',String(creating&&!!item));
    count.textContent=label((item?.linked_sessions||0)+' linked',(item?.linked_sessions||0)+' bağlı oturum');
    link.className=item?.linked_sessions?'secondary':'primary';
    panels.hidden=!readable;
    guide.hidden=Boolean(item?.linked_sessions||item?.followup_count);
    if(!readable)hint.textContent=t('work_unreadable');
    else if(!item)hint.textContent=label('Name a task you repeat. Then link sessions from the same project, agent and model.','Tekrarladığın bir işe ad ver. Ardından aynı projede, aynı araç ve modelle yaptığın oturumları bağla.');
    else if(!item.linked_sessions)hint.textContent=label('Choose similar sessions from the same project, agent and model. Adjust the filters above to find older sessions.','Aynı proje, araç ve modelle yaptığın benzer oturumları seç. Eski oturumları bulmak için üstteki filtreleri kullan.');
    else if(item.missing_sessions)hint.textContent=label('Some linked sessions are missing. Check the links in My work.','Bazı bağlı oturumlar eksik. İşlerim bölümünden bağlantıları kontrol et.');
    else hint.textContent=label('The picker shows up to 400 sessions from the current filters. Comparisons use all linked sessions.','Seçici geçerli filtrelerden en fazla 400 oturum gösterir. Karşılaştırma tüm bağlı oturumları kapsar.');
    dates();
    choose(mode);
  }
  ui.subscribe(['work','screen','data','loading'],paint);
  paint();
}
