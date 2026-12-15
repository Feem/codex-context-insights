// Optional end-to-end smoke test. Supply Playwright on NODE_PATH and a local Chrome.
const { chromium } = require('playwright');
const assert = require('node:assert/strict');
const path = require('node:path');
const os = require('node:os');
const fs = require('node:fs');
const { pathToFileURL } = require('node:url');
const { execFileSync } = require('node:child_process');

(async () => {
  const script = path.resolve(__dirname, '../plugins/context-insights/scripts/insights.py');
  const root = fs.mkdtempSync(path.join(os.tmpdir(),'insight-test-'));
  const fixture = path.join(root,'fixture.html');
  execFileSync('python3',['-B',script,'report','--demo','--output',fixture]);
  const browser = await chromium.launch({executablePath:process.env.CHROME_BIN,headless:true});
  try {
    const page = await browser.newPage({viewport:{width:1300,height:940},colorScheme:'light'});
    const errors = [];
    page.setDefaultTimeout(5000);
    page.on('pageerror',err=>errors.push(err.message));
    await page.goto(pathToFileURL(fixture).href);
    const click = (action,value) => page.locator('[data-action="'+action+'"]'+
      (value != null ? '[data-value="'+value+'"]' : '')).first().click();
    const layout = async widths => {
      for (const width of widths) {
        await page.setViewportSize({width,height:900});
        assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),width);
      }
    };
    assert.equal(await page.locator('.cells button').count(),56);
    await layout([1300,970,850,610,520,390,360]);
    await click('range',1);
    await click('range',30);
    await click('day');
    assert.ok(await page.locator('.tag').count());
    await click('range',7);
    await click('filter');
    await click('rank','skills');
    await click('rank','commands');
    await page.fill('#query','not-a-real-title');
    assert.equal(await page.locator('.session-row').count(),0);
    await page.fill('#query','');
    await click('group');
    await click('config');
    for (const rate of await page.locator('.rate-grid input').all()) await rate.fill('1');
    await page.check('#reviews');
    await page.click('button[type="submit"]');
    assert.match(await page.locator('.kpi small').first().innerText(),/估算/);
    await click('current');
    await layout([375,510,695,980,1280]);
    await click('peak');
    assert.match(await page.locator('.insight').innerText(),/较上一步/);
    await click('delta','yes');
    await click('units','turn');
    await click('step');
    await click('log','outputs');
    assert.ok(await page.locator('.log-line').count()>0);
    await click('logstep');
    await click('view','fleet');
    await layout([395,1250]);
    assert.equal(await page.locator('.family .session-row').count(),4);
    await click('theme');
    await click('view','overview');
    await layout([560]);
    assert.deepEqual(errors,[]);
    console.log('Passed dashboard navigation, filters, layout, timeline, rates and agent family');
  } finally {
    await browser.close();
    fs.unlinkSync(fixture);
    fs.rmdirSync(root);
  }
})().catch(err=>{ console.error(err); process.exitCode=1; });
