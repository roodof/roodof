// Run against an isolated Roodof demo server. No user logs or external requests.
import {chromium} from 'playwright';
import {readFile} from 'node:fs/promises';
import path from 'node:path';
import assert from 'node:assert/strict';
const root = path.resolve(process.env.PLER_TERMS_ROOT);
const url = new URL((await readFile(path.join(root,'access.tmp'),'utf8')).trim());
assert.equal(url.hostname,'127.0.0.1');
const browser=await chromium.launch({channel:'msedge',headless:true});
try {
  for(const lang of ['tr','en']){
    const page=await browser.newPage({viewport:{width:1366,height:850},reducedMotion:'reduce'});
    const errors=[];
    page.setDefaultTimeout(10000);
    page.on('pageerror',err=>errors.push(err.message));
    await page.route('**/*',route=>{
      if(new URL(route.request().url()).origin===url.origin)return route.continue();
      errors.push('remote request');
      return route.abort();
    });
    url.searchParams.set('lang',lang);
    await page.goto(url.href);
    await page.waitForFunction(()=>usageState.data?.has_snapshot&&!usageState.loading);
    assert.ok(await page.evaluate(()=>usageState.data.demo));
    if(await page.locator('#first-use').isVisible())await page.locator('#first-use-next').click();
    await page.locator('[data-route=quota]').click();
    await page.locator('.ws-gauge-card').first().waitFor();
    await page.screenshot({path:path.join(root,lang+'-demo.png')});
    await page.locator('.ws-quota-details summary').first().click();
    assert.ok(await page.locator('#usage-plans').isVisible());
    await page.locator('.ws-quota-details summary').first().click();
    await page.locator('#usage-live-watch').check();
    await page.locator('#usage-live-watch').uncheck();
    await page.evaluate(()=>{
      const stamp=mins=>new Date(Date.now()+mins*60000).toISOString();
      const base={agent:'codex',state:'no_pace',window_minutes:300,at:stamp(-2),resets_at:stamp(120),used_percent:71};
      const data={...usageState.data,outlook:[
        {...base,state:'fills_before_reset',full_at:stamp(-1)},
        {...base,window_minutes:10080,resets_at:stamp(4100),used_percent:57,state:'lasts_until_reset',percent_per_day:4,history_days:7,full_at:stamp(14400)},
        {...base,agent:'claude-code',at:stamp(-60),used_percent:99},
        {...base,agent:'claude-code',window_minutes:10080,resets_at:stamp(-1),used_percent:100}
      ]};
      usageState.data=data;renderUsage(data);publishUsage();
    });
    await page.waitForFunction(()=>document.querySelector('.ws-remaining')?.value===29);
    const cards=page.locator('.ws-gauge-card');
    assert.equal(await cards.count(),4);
    assert.equal(await page.locator('.ws-remaining').count(),2);
    assert.equal(await cards.nth(1).locator('progress').evaluate(el=>el.value),43);
    assert.ok(!(await cards.nth(2).innerText()).includes('99'));
    assert.ok(!(await cards.nth(3).innerText()).includes('100%'));
    for(const width of [1366,1000,390]){
      await page.setViewportSize({width,height:844});
      await page.screenshot({path:path.join(root,lang+'-'+width+'.png'),fullPage:true});
      assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),lang+' '+width);
    }
    await page.locator('[data-route=sessions]').click();
    await page.locator('[data-route=quota]').click();
    assert.equal(await page.locator('.ws-remaining').count(),2);
    assert.deepEqual(errors,[]);
    console.log(lang+' quota checks passed');
    await page.close();
  }
} finally { await browser.close(); }
