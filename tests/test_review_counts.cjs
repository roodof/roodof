'use strict';
// Counts, totals and dates that several parts of the page must state in the same way. Synthetic data only.
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict'),test=require('node:test');
const {execFileSync}=require('node:child_process');
const source=fs.readFileSync(require('node:path').join(__dirname,'../src/pler/web/app.js'),'utf8');
const table=JSON.parse(source.split('/*I18N*/')[1].split('/*END*/')[0]);
const take=name=>{const start=source.indexOf('function '+name+'(');assert.ok(start>=0,name);return source.slice(start,source.indexOf('\n}\n',start)+3);};
const page=(lang,...names)=>{const context=vm.createContext({I18N:table,LANG:lang,number:n=>n.toLocaleString('en-US'),quotaWindowNow:row=>row,
  t:(key,values={})=>table[lang][key].replace(/\{(\w+)\}/g,(_,name)=>values[name])});vm.runInContext(names.map(take).join('\n'),context);return context;};

test('three notices, one quality reason and two observation warnings are six traceable warnings',()=>{
  const {reviewItems}=page('en','reviewItems');
  const value=reviewItems({coverage:{notices:[{code:'source_access'},{code:'retained_history'},{code:'archive_old_parser'},{code:'from_the_future'}]},quality:{issues:[{detail:'a'}]},
    insights:[{kind:'limits',level:'warn'},{kind:'quota',level:'warn',evidence:{state:'full'}},{kind:'quota',level:'warn',evidence:{state:'stale'}},{kind:'concentration',level:'info'},
      {kind:'subsequent_edit',level:'info',evidence:{eligible_sessions:0}}]});
  assert.deepEqual([value.notices.length,value.issues.length,value.alerts.length,value.warnings],[3,1,2,6]);
  assert.equal(value.observations.length,1);assert.equal(value.unmeasured.length,1);
});
test('zero matches stay an observation when at least one session could be evaluated',()=>{
  const value=page('en','reviewItems').reviewItems({insights:[{kind:'subsequent_edit',level:'info',evidence:{eligible_sessions:1,matches:0}}]});
  assert.equal(value.observations.length,1);assert.equal(value.unmeasured.length,0);
});
test('the whole total and its dated part are named together, with only the reasons that apply',()=>{
  const {datedRelation}=page('en','datedRelation'),data=extra=>({totals:{total_tokens:4067708},dated_usage:{total_tokens:3543741,...extra}});
  const partial=datedRelation(data({outside_period_calls:9}));
  assert.equal(partial.length,2);assert.match(partial[1],/523,967 tokens could not be matched/);for(const part of ['4,067,708','3,543,741','523,967'])assert.ok(partial[0].includes(part),part);
  const outside=datedRelation(data({selected_before_period_tokens:523967}));
  assert.equal(outside.length,2);assert.match(outside[1],/523,967 tokens.*before the period/);
  const both=datedRelation(data({selected_before_period_tokens:500000}));
  assert.match(both[1],/500,000/);assert.match(both[2],/23,967/);  // the two parts add up to the difference
  assert.equal(datedRelation({totals:{total_tokens:5},dated_usage:{total_tokens:5}}).length,1);
  assert.deepEqual([...datedRelation({totals:{total_tokens:5},dated_usage:{total_tokens:6}})],[]);
});
test('one instant reads as the same local time in both languages, whatever the system locale',()=>{
  const code=take('followDate'),run=(lang,zone)=>execFileSync(process.execPath,['-e',`const LANG=${JSON.stringify(lang)},LOCALE=LANG==='tr'?'tr-TR':'en-US';const t=k=>k;${code};process.stdout.write(followDate(1793534400000))`],{env:{...process.env,TZ:zone,LANG:'de_DE'}}).toString();
  assert.match(run('tr','Europe/Istanbul'),/1 Kas 2026.*15:00/);assert.match(run('en','Europe/Istanbul'),/1 Nov 2026.*15:00/);
  assert.match(run('en','America/New_York'),/1 Nov 2026.*07:00/);assert.doesNotMatch(run('tr','Europe/Istanbul'),/UTC/);
});
