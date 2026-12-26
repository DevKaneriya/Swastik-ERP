const { createRequire } = require('module');
const { resolve, join } = require('path');
const fs = require('fs');
const { chromium } = createRequire(resolve('package.json'))('playwright');
(async () => {
  const browser = await chromium.launch({ channel: 'msedge', headless: true });
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
  const base = process.env.ERP_TEST_URL;
  const results = [];
  try {
    await page.route(base + '/**', route => {
      const path = new URL(route.request().url()).pathname;
      return path.startsWith('/api/') ? route.continue() : route.fulfill({ path: resolve('dist/frontend/browser', path.slice(1) || 'index.html') });
    });
    await page.goto(base);
    await page.getByLabel('Username').fill(process.env.QA_OWNER_USERNAME);
    await page.getByLabel('Password').fill(process.env.DEMO_TRADERS_PASSWORD);
    await page.getByRole('button', { name: 'Sign in', exact: true }).click();
    await page.getByRole('button', { name: /Demo Traders/ }).click();
    const nav = page.locator('nav[aria-label="Operations"]');
    const names = (await nav.locator('button').allTextContents()).map(s => s.trim());
    for (const name of names) {
      try {
        await nav.getByRole('button', { name, exact: true }).click();
        const add = page.locator('main').getByRole('button', { name: /^(New (entry|unit|product|variant|warehouse|supplier|customer|purchase order|sales order)|Issue invoice|Record bill|Record payment|Upload file)$/i });
        if (!(await add.count())) { results.push({ tab: name, status: 'NOT TESTED', detail: 'No eligible new-entry control visible for owner' }); continue; }
        await add.first().waitFor({ state: 'visible', timeout: 5000 });
        for (let i = 0; i < 50 && !(await add.first().isEnabled()); i++) await page.waitForTimeout(100);
        await add.first().click({ timeout: 5000 });
        const form = page.locator('main form.editor');
        await form.waitFor({ timeout: 5000 });
        const invalid = await form.evaluate(el => [...el.querySelectorAll(':invalid')].map(e => e.name || e.type));
        if (!invalid.length) { results.push({ tab: name, status: 'NOT TESTED', detail: 'Form had no currently invalid required controls; no save attempted' }); continue; }
        const save = form.getByRole('button', { name: 'Save', exact: true });
        if (!(await save.count())) { results.push({ tab: name, status: 'NOT TESTED', detail: 'No Save button in creation form' }); continue; }
        let writes = 0;
        const onRequest = request => { if (request.method() === 'POST' && request.url().includes('/api/')) writes++; };
        page.on('request', onRequest);
        await save.click();
        await page.waitForTimeout(150);
        page.off('request', onRequest);
        const remains = await form.isVisible();
        results.push({ tab: name, status: remains && writes === 0 ? 'PASS' : 'FAIL', detail: `Invalid required controls: ${invalid.join(', ')}; form remained: ${remains}; POSTs: ${writes}` });
      } catch (error) { results.push({ tab: name, status: 'BLOCKED', detail: String(error).slice(0, 400) }); }
    }
    fs.writeFileSync(join(process.env.QA_EVIDENCE, 'form-required.json'), JSON.stringify(results, null, 2));
    console.log(JSON.stringify(results.reduce((a, x) => (a[x.status] = (a[x.status] || 0) + 1, a), {})));
    if (results.some(x => x.status === 'FAIL')) throw new Error('At least one required-field validation failed; see form-required.json');
  } finally { await browser.close(); }
})().catch(error => { console.error(error); process.exitCode = 1; });
