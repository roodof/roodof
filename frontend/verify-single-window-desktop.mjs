// One window, seen on the normal desktop: a second start must bring the first window back and to the front.
// Needs ROOT from tools/update_rehearsal.py and ROODOF_QA_VISIBLE=1; the window appears on the screen for some seconds.
// The number of windows, their identity and the focus are separate results: Windows may refuse the focus to a program,
// and a person using the computer can take it away again. A refusal is reported, not hidden.
import {writeFile} from 'node:fs/promises';
import assert from 'node:assert/strict';
import {profile,settled,native,launch,nextWindow,ready,main,sessions,sleep,until,note,finish} from './desktop-rehearsal.mjs';
assert.equal(process.env.ROODOF_QA_VISIBLE,'1','the focus can be judged on the normal desktop only');
let failure=null;
try{
 await writeFile(profile,settled);const first=launch(),at=await nextWindow();await ready(at.page);
 const [one]=main(await native('windows')),processes=await sessions();
 for(let round=1;round<=2;round++){
  await native('minimize',one.hwnd);await until('minimized',async()=>main(await native('windows'))[0].minimized,10000);
  assert.equal(main(await native('windows'))[0].foreground,false);
  const clicked=Date.now(),second=launch();let front=null,restored=null,most=0;
  while(Date.now()-clicked<4000&&!(front&&restored)){
   const list=main(await native('windows'));most=Math.max(most,list.length);
   if(!list[0].minimized)restored??=Date.now()-clicked;if(list[0].foreground)front??=Date.now()-clicked;await sleep(40);
  }
  assert.equal(await second.done,0);const list=main(await native('windows'));
  assert.equal(Math.max(most,list.length),1,'number of windows');assert.deepEqual([list[0].hwnd,list[0].pid],[one.hwnd,one.pid],'the same window');
  assert.ok(restored,'restored');assert.equal(await sessions(),processes,'no second window process');
  note('second start '+round,{windows:1,same_window:true,restored_ms:restored,foreground:front!==null,foreground_ms:front});
 }
 await native('close',one.hwnd);assert.equal(await first.done,0);
}catch(error){failure=error;}
await finish(failure);
