const { createRequire } = require('module');
const { resolve, join } = require('path');
const { chromium } = createRequire(resolve('package.json'))('playwright');
(async () => {
  const browser = await chromium.launch({ channel: 'msedge', headless: true });
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
  const base = process.env.ERP_TEST_URL;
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
    const codes = await page.evaluate(async () => {
      const values = [];
      for (let i = 0; i < 125; i++) values.push((await fetch('/api/v1/auth/csrf/')).status);
      return values;
    });
    if (!codes.includes(429)) throw new Error('Expected auth throttle was not triggered');
    await page.route('**/api/v1/auth/logout/', route => route.fulfill({ status: 503, contentType: 'application/json', body: '{"detail":"Unavailable"}' }));
    await page.getByRole('button', { name: 'Sign out', exact: true }).click();
    const alert = page.getByText('Could not sign out. Check your connection and retry.');
    await alert.waitFor();
    const visible = await alert.evaluate(el => { const r = el.getBoundingClientRect(); return r.top >= 0 && r.bottom <= innerHeight; });
    if (!visible) throw new Error('Sign-out error is outside the viewport');
    await page.screenshot({ path: join(process.env.QA_EVIDENCE, 'auth-error-fixed.png'), mask: [page.locator('.identity')] });
    await page.unroute('**/api/v1/auth/logout/');
    const logout = page.waitForResponse(r => r.url().endsWith('/api/v1/auth/logout/'));
    await page.getByRole('button', { name: 'Sign out', exact: true }).click();
    if ((await logout).status() !== 204) throw new Error('Logout failed after CSRF throttling');
    await page.getByRole('heading', { name: 'Sign in' }).waitFor();
    console.log('Visible error and logout after CSRF throttling verified.');
  } finally { await browser.close(); }
})().catch(error => { console.error(error); process.exitCode = 1; });
