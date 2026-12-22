'use strict';
const test=require('node:test');
const assert=require('node:assert/strict');
const {create,coalesce,chartSessions}=require('../src/pler/web/ui-state.js');
test('an alert threshold keeps its meaning in either notation, and an ambiguous one is refused',async()=>{
 const {thresholdNumber:read,thresholdText:show}=await import('./threshold.mjs');
 for(const raw of ['4321000','4.321.000','4,321,000','4 321 000',"4'321'000"])assert.equal(read(raw,'tokens'),4321000,raw);
 for(const raw of ['4.32','4.321.00','4.321,000','','-5','1e6','abc'])assert.ok(Number.isNaN(read(raw,'tokens')),raw);
 for(const [raw,value] of [['12.5',12.5],['12,50',12.5],['0.125',.125],['1.234,5',1234.5],['1,234.50',1234.5],['1.234.567',1234567]])assert.equal(read(raw,'usd'),value,raw);
 assert.ok(Number.isNaN(read('1.000','usd')));
 for(const limit of [5,2.5,2.125,1000])assert.equal(read(show(limit,'usd'),'usd'),limit);
});
test('a chart link drops the old text search and quality filter, and keeps the chosen scope',()=>{
 assert.deepEqual(chartSessions({agent:'codex',days:'7',search:'shop',quality:true}),{agent:'codex',days:'7',search:'',quality:false});
});
test('one canonical filter patch gives one notification; unchanged values are silent',()=>{
 const store=create();let calls=0;store.subscribe(['filters'],state=>{calls++;assert.equal(state.filters.agent,'codex');assert.equal(state.filters.days,'7');});
 assert.equal(store.publish('filters',{agent:'codex',days:'7'}),true);assert.equal(calls,1);
 assert.equal(store.publish('filters',{agent:'codex',days:'7'}),false);assert.equal(calls,1);
 assert.equal(store.get().filters.project,'all');assert.ok(Object.isFrozen(store.get().filters));
});
test('only supported screens and bounded filter fields enter runtime state',()=>{
 const store=create();store.publish('filters',{agent:'bad',days:'bad',project:'private/path',search:'x'.repeat(500),quality:'yes',token:'private'});
 assert.equal(store.get().filters.search.length,160);assert.equal(store.get().filters.agent,'all');assert.equal(store.get().filters.quality,false);assert.equal(store.get().filters.token,undefined);
 assert.equal(store.publish('screen','private/path'),false);assert.equal(store.get().screen,'sessions');assert.throws(()=>store.publish('token','private'));
});
test('topics and unsubscribe isolate consumers; restored snapshot data does not get copied',()=>{
 const store=create();let events=0;const remove=store.subscribe(['data'],()=>events++);const data={sessions:[]};
 store.publish('loading',true);assert.equal(events,0);store.publish('data',data);assert.equal(store.get().data,data);remove();store.publish('data',{});assert.equal(events,1);
});
test('same-turn changes coalesce; a later mutation still gets a new read',async()=>{
 let calls=0;const run=coalesce(()=>++calls);const a=run(),b=run(),c=run();assert.equal(a,b);assert.equal(b,c);assert.equal(await a,1);assert.equal(await run(),2);assert.equal(calls,2);
});
test('a rejected read does not poison the next queued read',async()=>{
 let fail=true;const run=coalesce(()=>{if(fail)throw new Error('invented');return 7;});await assert.rejects(run(),/invented/);fail=false;assert.equal(await run(),7);
});
