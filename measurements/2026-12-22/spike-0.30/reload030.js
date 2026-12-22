// Spike 0.30, the reload case: one open tab, config.js rewritten while
// it is open, then page.reload(). Run inside the container:
// node reload030.js BASE "NEW FLAGS"
const { chromium } = require('/home/penpot/penpot/frontend/node_modules/playwright');
const fs = require('fs');
const BASE = process.argv[2];
const NEW = process.argv[3];
const FILE = '/home/penpot/penpot/frontend/resources/public/js/config.js';
const PROBE = `(() => ({
  penpotFlags: typeof self.penpotFlags === 'undefined' ? null : self.penpotFlags,
  templates: cljs.core.contains_QMARK_(app.config.flags, cljs.core.keyword('dashboard-templates-section')),
  dpr: cljs.core.contains_QMARK_(app.config.flags, cljs.core.keyword('render-wasm-dpr')),
}))()`;
(async () => {
  const browser = await chromium.connectOverCDP('http://127.0.0.1:9222');
  const page = await browser.contexts()[0].newPage();
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto(`${BASE}/#/dashboard/recent`, { waitUntil: 'networkidle' });
  await page.waitForTimeout(3000);
  const probe = async (label) => ({
    label, page: await page.evaluate(PROBE),
    workers: await Promise.all(page.workers().map(w => w.evaluate(PROBE))),
    templatesShown: await page.locator('[class*="dashboard-templates-section"]').count(),
  });
  const out = [await probe('open')];
  const old = fs.readFileSync(FILE, 'utf8');
  fs.writeFileSync(FILE, `var penpotFlags = "${NEW}";\n`);
  await page.waitForTimeout(2000);
  out.push(await probe('changed, not reloaded'));
  await page.reload({ waitUntil: 'networkidle' });
  await page.waitForTimeout(3000);
  out.push(await probe('reloaded'));
  fs.writeFileSync(FILE, old);
  await page.reload({ waitUntil: 'networkidle' });
  await page.waitForTimeout(3000);
  out.push(await probe('restored, reloaded'));
  console.log(JSON.stringify(out, null, 1));
  await page.close();
  await browser.close().catch(() => {});
})().catch(e => { console.error('FAILED', e.message.slice(0, 500)); process.exit(1); });
