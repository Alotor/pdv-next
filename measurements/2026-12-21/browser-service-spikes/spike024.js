const { chromium } = require('/home/penpot/penpot/frontend/node_modules/playwright');
const BASE = process.argv[2] || 'https://localhost:3449';
(async () => {
  const t0 = Date.now();
  const browser = await chromium.connectOverCDP('http://127.0.0.1:9222');
  const ctx = browser.contexts()[0];
  const page = await ctx.newPage();
  await page.setViewportSize({ width: 1440, height: 900 });
  const log = (...a) => console.log(`[${((Date.now()-t0)/1000).toFixed(1)}s]`, ...a);
  page.on('console', m => { if (m.type() === 'error') log('console.error', m.text().slice(0, 160)); });
  await page.goto(`${BASE}/#/auth/login`, { waitUntil: 'networkidle' });
  log('login page', page.url());
  await page.fill('input[type=email]', 'spike-0-24@example.com');
  await page.fill('input[type=password]', 'spike-0-24-pass');
  await page.keyboard.press('Enter');
  await page.waitForURL(/dashboard/, { timeout: 30000 });
  log('dashboard', page.url());
  const created = await page.evaluate(async () => {
    const post = async (cmd, body) => {
      const r = await fetch(`/api/main/methods/${cmd}`, { method: 'POST', credentials: 'include',
        headers: { 'content-type': 'application/json', 'accept': 'application/json' }, body: JSON.stringify(body || {}) });
      return { status: r.status, body: await r.json().catch(() => null) };
    };
    const prof = await post('get-profile');
    const file = await post('create-file', { name: 'spike 0.24 public', projectId: prof.body.defaultProjectId });
    return { prof: prof.status, team: prof.body.defaultTeamId, file: file.status, id: file.body && file.body.id,
             page: file.body && file.body.data && file.body.data.pages && file.body.data.pages[0], err: file.status !== 200 ? file.body : null };
  });
  log('created', JSON.stringify(created).slice(0, 300));
  await page.goto(`${BASE}/#/workspace?team-id=${created.team}&file-id=${created.id}&page-id=${created.page}`, { waitUntil: 'networkidle' });
  await page.waitForSelector('canvas#render, .viewport', { timeout: 60000 });
  await page.waitForTimeout(3000);
  log('workspace', await page.title());
  const gl = await page.evaluate(() => {
    const c = document.createElement('canvas');
    const g = c.getContext('webgl2');
    if (!g) return { webgl2: false };
    const d = g.getExtension('WEBGL_debug_renderer_info');
    return { webgl2: true, vendor: d ? g.getParameter(d.UNMASKED_VENDOR_WEBGL) : null,
             renderer: d ? g.getParameter(d.UNMASKED_RENDERER_WEBGL) : null,
             render: !!document.querySelector('canvas#render'), label: document.body.innerText.includes('WebGL rendering') };
  });
  log('gl', JSON.stringify(gl));
  await page.keyboard.press('r');
  const box = await page.locator('.viewport, canvas#render').first().boundingBox();
  const x = box.x + box.width / 2 - 100, y = box.y + box.height / 2 - 80;
  await page.mouse.move(x, y); await page.mouse.down();
  await page.mouse.move(x + 200, y + 160, { steps: 20 }); await page.mouse.up();
  await page.waitForTimeout(1500);
  const layers = await page.evaluate(() => (document.body.innerText.match(/Rectangle/g) || []).length);
  log('rectangles in the layers', layers);
  await page.screenshot({ path: '/tmp/spike024.png' });
  log('screenshot /tmp/spike024.png');
  if (process.env.HOLD) { log('holding'); await page.waitForTimeout(+process.env.HOLD); }
  await page.close();
  await browser.close().catch(() => {});
})().catch(e => { console.error('FAILED', e.message.slice(0, 500)); process.exit(1); });
