// Spike 0.30: does a penpotFlags change in config.js reach the page and
// its worker with a reload? Run inside the container, against the
// browser service: node spike030.js BASE LABEL
const { chromium } = require('/home/penpot/penpot/frontend/node_modules/playwright');
const BASE = process.argv[2] || 'https://localhost:3449';
const LABEL = process.argv[3] || 'run';
const PROBE = `(() => {
  const k = (n) => cljs.core.keyword(n);
  const has = (n) => cljs.core.contains_QMARK_(app.config.flags, k(n));
  return {
    penpotFlags: typeof self.penpotFlags === 'undefined' ? null : self.penpotFlags,
    templates: has('dashboard-templates-section'),
    dpr: has('render-wasm-dpr'),
    mcp: has('mcp'),
    count: cljs.core.count(app.config.flags),
  };
})()`;
(async () => {
  const browser = await chromium.connectOverCDP('http://127.0.0.1:9222');
  const ctx = browser.contexts()[0];
  const page = await ctx.newPage();
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto(`${BASE}/#/auth/login`, { waitUntil: 'networkidle' });
  if (page.url().includes('/auth/login')) {
    await page.fill('input[type=email]', 'spike-0-24@example.com');
    await page.fill('input[type=password]', 'spike-0-24-pass');
    await page.keyboard.press('Enter');
  }
  await page.waitForURL(/dashboard/, { timeout: 30000 });
  await page.waitForTimeout(3000);
  const configJs = await page.evaluate(async () => {
    const r = await fetch('/js/config.js');
    return { cache: r.headers.get('cache-control'), body: (await r.text()).trim() };
  });
  const pageFlags = await page.evaluate(PROBE);
  const workers = page.workers();
  const workerFlags = [];
  for (const w of workers) workerFlags.push({ url: w.url().replace(BASE, ''), flags: await w.evaluate(PROBE).catch(e => 'ERR ' + e.message.slice(0, 120)) });
  const templatesShown = await page.locator('.dashboard-templates-section, [class*="dashboard-templates-section"]').count();
  await page.screenshot({ path: `/tmp/spike030-${LABEL}.png` });
  console.log(JSON.stringify({ label: LABEL, configJs, page: pageFlags, templatesShown, workers: workerFlags }, null, 2));
  await page.close();
  await browser.close().catch(() => {});
})().catch(e => { console.error('FAILED', e.message.slice(0, 500)); process.exit(1); });
