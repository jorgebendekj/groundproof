// End-to-end UI test for the pilot-driving flows (pre-audit, pipeline, admin, public intake).
// Needs a running API (demo data is fine). Usage: NODE_PATH=$(npm root -g) node console/tests/pilot.spec.cjs
const { chromium, devices } = require('playwright');
const fs = require('fs'), path = require('path'), os = require('os');
const BASE = process.env.GP_URL || 'http://localhost:8000', SHOTS = process.env.SHOTS || fs.mkdtempSync(path.join(os.tmpdir(), 'gp-pilot-'));
const ok = (c, m) => { if (!c) throw new Error('ASSERT: ' + m); console.log('  ✓', m); };
const RUN = Date.now().toString(36);

function ring(lon, lat, s = 0.01) {
  const pts = [[0, 0], [1.0, 0.1], [1.15, 0.6], [0.8, 1.1], [0.3, 0.95], [-0.1, 0.55], [0, 0]];
  return pts.map(([x, y]) => [+(lon + x * s + 0.0000013).toFixed(7), +(lat + y * s + 0.0000017).toFixed(7)]);
}
function batch(withNames) {
  const m = { producer: 'Farm X', country: 'BR', harvest_year: 2024 };
  const f = (r, p) => ({ type: 'Feature', properties: { ...m, ...p }, geometry: { type: 'Polygon', coordinates: [r] } });
  const feats = [f(ring(-53, -13), { id: 'OK-1', supplier: withNames ? 'Fazenda Boa' : 'S1', scenario: 'stable_crop' }),
    f(ring(-53, -13), { id: 'DUP-1', supplier: withNames ? 'Fazenda Outra' : 'S2', scenario: 'stable_crop' }),
    f(ring(-52.5, -13), { id: 'CLR-1', supplier: 'S1', scenario: 'cleared_post_2020', clear_date: '2022-04-01' }),
    f(ring(-52.0, -13), { id: 'OK-2', supplier: 'S1', scenario: 'stable_crop' })];
  return JSON.stringify({ type: 'FeatureCollection', features: feats });
}

(async () => {
  const b = await chromium.launch(); const errs = [];
  const ctx = await b.newContext({ viewport: { width: 1360, height: 860 }, acceptDownloads: true });
  const p = await ctx.newPage();
  p.on('pageerror', e => errs.push(e.message));
  p.on('console', m => m.type() === 'error' && !/401|403|404|409|422|429|Failed to load resource/.test(m.text()) && errs.push(m.text()));
  fs.writeFileSync(SHOTS + '/batch.geojson', batch(true));

  console.log('public intake (Polish, then status page)');
  await p.goto(BASE + '/request/'); await p.waitForSelector('#h');
  await p.click('[data-l="pl"]'); ok(/Bezpłatny pre-audyt/.test(await p.textContent('#h')), 'page switches to Polish');
  await p.screenshot({ path: SHOTS + '/p1-intake-pl.png' });
  await p.click('#go'); await p.waitForSelector('.toast.err'); ok(true, 'empty form is rejected with a message');
  await p.fill('#company', 'Playwright Feed ' + RUN); await p.fill('#contact_name', 'Tester'); await p.fill('#email', 'tester@example.com');
  await p.setInputFiles('#file', SHOTS + '/batch.geojson'); await p.check('#consent'); await p.click('#go');
  await p.waitForSelector('#done:not([hidden])'); const link = await p.getAttribute('#done a', 'href');
  ok(/status\.html\?t=/.test(link) && /lang=pl/.test(link), 'status link issued');
  await p.goto(link); await p.waitForSelector('.card');
  ok(/W toku/.test(await p.textContent('#m')), 'status page (Polish) shows in progress, nothing leaked');
  await p.screenshot({ path: SHOTS + '/p2-status-wait.png' });

  console.log('console (admin): pre-audit review and delivery');
  await p.goto(BASE + '/console/'); await p.waitForSelector('#login:not([hidden])');
  await p.fill('#em', 'admin@example.com'); await p.fill('#pw', process.env.GP_ADMIN_PW || 'change-me-admin'); await p.click('#lgo');
  await p.waitForSelector('[data-t="pipeline"]');
  const tabs = await p.locator('#tabs .tab').allTextContents(); ok(['Pre-audit', 'Pipeline', 'Admin'].every(t => tabs.includes(t)), 'admin sees Pre-audit, Pipeline, Admin tabs');
  await p.click('[data-t="preaudit"]'); await p.waitForSelector('#panel .item');
  ok(/inbound/.test(await p.textContent('#panel')) && /Playwright Feed/.test(await p.textContent('#panel')), 'inbound request is in the queue');
  await p.screenshot({ path: SHOTS + '/p3-queue.png' });
  await p.click('#panel .item >> nth=0'); await p.waitForSelector('#pdf');
  const txt = await p.textContent('#panel');
  ok(/review/.test(txt) && /Exceptions/.test(txt) && /PA\d+-00\d/.test(txt), 'detail shows exceptions with pseudonyms');
  ok(!/Fazenda/.test(txt), 'no supplier names in the anonymised view');
  ok(/Duplicate of/.test(txt) || /Duplikat|DUPLICATE/i.test(txt), 'duplicate flagged');
  await p.screenshot({ path: SHOTS + '/p4-detail.png' });
  await p.selectOption('#lg', 'de'); await p.waitForTimeout(500); ok(/Duplikat von/.test(await p.textContent('#panel')), 'findings re-rendered in German');
  const [pdf] = await Promise.all([p.waitForEvent('download'), p.click('#pdf')]); ok(/\.pdf$/.test(pdf.suggestedFilename()), 'report PDF downloads');
  const [geo] = await Promise.all([p.waitForEvent('download'), p.click('#geo')]); ok(/\.geojson$/.test(geo.suggestedFilename()), 'DDS GeoJSON downloads');
  await p.click('#qt'); await p.waitForSelector('#qres table'); ok(/Total/.test(await p.textContent('#qres')) && /€2,500/.test(await p.textContent('#qres')), 'pilot quote priced from the result (minimum package)');
  await p.fill('#qp', '75'); await p.waitForFunction(() => /€4,250/.test(document.querySelector('#qres').textContent)); ok(true, 'quote updates live (75 plots = €4,250)');
  await p.click('#dl'); await p.waitForSelector('.toast:has-text("Delivered")'); ok(true, 'delivered to client');
  await p.fill('#dds', '26PLTEST123'); await p.click('#ds'); await p.waitForSelector('.toast:has-text("Saved")'); ok(true, 'DDS reference saved');

  console.log('public status page after delivery');
  const pg2 = await ctx.newPage(); await pg2.goto(link); await pg2.waitForSelector('a.btn.primary');
  ok(/Pobierz raport/.test(await pg2.textContent('#m')) && /zgodne|niezgodne/.test(await pg2.textContent('#m')), 'client now sees the Polish report');
  const [cdl] = await Promise.all([pg2.waitForEvent('download'), pg2.click('a.btn.primary')]); ok(/\.pdf$/.test(cdl.suggestedFilename()), 'client downloads the PDF');
  await pg2.screenshot({ path: SHOTS + '/p5-status-done.png' }); await pg2.close();

  console.log('staff upload with names, then pipeline');
  await p.click('#bk'); await p.click('#new'); await p.waitForSelector('#pf');
  await p.setInputFiles('#pff', SHOTS + '/batch.geojson'); await p.fill('#pfn', 'Named batch'); await p.uncheck('#pfa'); await p.click('#pfb');
  await p.waitForSelector('#pdf', { timeout: 15000 }); ok(/Fazenda/.test(await p.textContent('#panel')) || /OK-1|DUP-1/.test(await p.textContent('#panel')), 'non-anonymised batch shows real identifiers');
  await p.click('[data-t="pipeline"]'); await p.waitForSelector('#panel h2:has-text("Pipeline")');
  await p.click('#sd2'); await p.waitForSelector('#panel .item:has-text("De Heus")');
  ok((await p.locator('#panel .item').count()) >= 10, 'pipeline lists the research targets');
  await p.fill('#sq', 'De Heus'); await p.waitForFunction(() => document.querySelectorAll('#panel .item').length === 1); ok(await p.evaluate(() => document.activeElement.id === 'sq'), 'search keeps focus while typing');
  await p.screenshot({ path: SHOTS + '/p6-pipeline.png' });
  await p.click('#panel .item >> nth=0'); await p.waitForSelector('#sv');
  await p.selectOption('#ps', 'contacted'); await p.fill('#pn', 'Follow up Monday'); await p.fill('#pc', 'Krzysztof | Procurement | k@example.com'); await p.click('#sv');
  await p.waitForSelector('.toast:has-text("Saved")'); await p.waitForSelector('#panel :text("status: new -> contacted")'); ok(true, 'status change is logged in the activity trail');
  await p.click('#tm'); await p.waitForSelector('#panel :text("Outreach kit")'); ok(/4% of annual EU turnover|at least 4%/.test(await p.textContent('#panel')), 'outreach kit keeps the legal wording');
  await p.screenshot({ path: SHOTS + '/p7-templates.png' });
  await p.click('#bk'); await p.waitForSelector('#sv'); await p.click('#ws'); await p.fill('#we', `client-${RUN}@example.com`); await p.click('#wb');
  await p.waitForSelector('#wr code'); const pw = await p.textContent('#wr code'); ok(pw.length >= 10, 'workspace + first client login created, temp password shown once');
  await p.click('#pl'); await p.waitForSelector('#qres table'); await p.fill('#qp', '60'); await p.click('#cpl'); await p.waitForSelector('.toast:has-text("Pilot created")');
  await p.waitForSelector('[data-pp]'); ok(true, 'pilot created from the prospect'); const [pr] = await Promise.all([p.waitForEvent('download'), p.click('[data-pp]')]); ok(/proposal/.test(pr.suggestedFilename()), 'proposal PDF downloads');
  await p.click('[data-dp]'); await p.waitForSelector('.toast:has-text("Deposit")'); ok(true, 'deposit recorded');

  console.log('admin: users');
  await p.click('[data-t="admin"]'); await p.waitForSelector('#uf2');
  await p.fill('#ue', `u-${RUN}@example.com`); await p.selectOption('#ur2', 'analyst'); await p.click('#ub2'); await p.waitForSelector('#res code');
  ok(/Temporary password/.test(await p.textContent('#res')), 'new user gets a one-time temporary password');
  await p.screenshot({ path: SHOTS + '/p8-admin.png' });
  const tmp = await p.textContent('#res code');

  console.log('first login with temporary password forces a change');
  await p.click('#out'); await p.fill('#em', `u-${RUN}@example.com`); await p.fill('#pw', tmp); await p.click('#lgo');
  await p.waitForSelector('#cf2'); ok(/temporary password/.test(await p.textContent('#panel')), 'forced to the change-password screen');
  await p.fill('#cp0', tmp); await p.fill('#cp1', 'Brand-new-pass-77'); await p.click('#cpb'); await p.waitForSelector('.toast:has-text("Password changed")'); ok(true, 'password changed');
  ok(!(await p.locator('[data-t="admin"]').count()), 'analyst has no Admin tab');

  console.log('buyer sees only delivered work, no staff tabs');
  await p.click('#out'); await p.fill('#em', 'buyer@example.com'); await p.fill('#pw', 'demo-buyer'); await p.click('#lgo'); await p.waitForSelector('[data-t="preaudit"]');
  ok(!(await p.locator('[data-t="pipeline"]').count()) && !(await p.locator('[data-t="admin"]').count()), 'buyer has no Pipeline/Admin tabs');
  await p.click('[data-t="preaudit"]'); await p.waitForSelector('#new'); ok(!/inbound/.test(await p.textContent('#panel')), 'buyer sees no inbound/other-org batches');

  console.log('phone: intake form fits without sideways scrolling');
  const ph = await b.newContext({ ...devices['iPhone 13'] }); const mp = await ph.newPage();
  await mp.goto(BASE + '/request/'); await mp.waitForSelector('#h');
  ok(await mp.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1), 'no horizontal scroll on phone');
  await mp.screenshot({ path: SHOTS + '/p9-phone.png', fullPage: true });

  ok(errs.length === 0, 'no console/page errors' + (errs.length ? ': ' + errs.join(' | ') : ''));
  await b.close(); console.log('\nALL PILOT UI CHECKS PASSED  (screenshots in ' + SHOTS + ')');
})().catch(e => { console.error('\nFAILED:', e.message); process.exit(1); });
