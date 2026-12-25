import { test, expect } from '@playwright/test';
import { resolve } from 'node:path';

test.use({
  channel: process.env['ERP_BROWSER'] || 'msedge',
  viewport: { width: 1440, height: 900 },
});
test('receive, reserve, dispatch and deliver', async ({ page }) => {
  test.setTimeout(105000);
  page.setDefaultTimeout(12000);
  const base = process.env['ERP_TEST_URL'];
  if (!base) throw new Error('Run via backend: uv run pytest e2e');
  const errors: string[] = [];
  page.on('pageerror', (error) => errors.push(error.message));
  await page.route(base + '/**', (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path.startsWith('/api/')) return route.continue();
    return route.fulfill({ path: resolve('dist/frontend/browser', path.slice(1) || 'index.html') });
  });
  await page.goto(base);
  const button = (name: string) => page.getByRole('button', { name, exact: true });
  const menu = async (group: string, name: string) => {
    const nav = page.getByRole('navigation');
    const toggle = nav.getByRole('button', { name: group, exact: true });
    if ((await toggle.getAttribute('aria-expanded')) !== 'true') await toggle.click();
    await nav.getByRole('button', { name, exact: true }).click();
  };
  const fill = (label: string, value: string) =>
    page.getByLabel(label, { exact: true }).fill(value);
  const choose = async (label: string, value: string) => {
    await page.getByRole('combobox', { name: label, exact: true }).selectOption({ label: value });
  };
  const capture = async (name: string) => {
    await page.screenshot({ path: test.info().outputPath(name + '.png') });
  };
  await page.getByLabel('Username').waitFor();
  await capture('signin');
  await fill('Username', 'traders_owner');
  await fill('Password', process.env['DEMO_TRADERS_PASSWORD']!);
  await button('Sign in').click();
  await page.getByRole('button', { name: /Demo Traders/ }).click();
  await expect(page.getByRole('heading', { name: 'Overview', exact: true })).toBeVisible();
  await expect(page.getByRole('navigation').getByRole('button').first()).toHaveText('Overview');
  await expect(page.locator('nav [aria-current=page]')).toHaveText('Overview');
  await menu('Inventory', 'Stock balances');
  await page.getByText('No stock balances yet').waitFor();
  await button('Inventory').click();
  await expect(page.locator('nav [aria-expanded=true]')).toHaveCount(0);
  await capture('empty');
  await page.getByLabel('Search navigation').fill('invoice');
  await expect(
    page.getByRole('navigation').getByRole('button', { name: 'Invoices' }),
  ).toBeVisible();
  await page.getByLabel('Search navigation').press('Escape');
  await expect(page.locator('nav [aria-expanded=true]')).toHaveCount(0);
  for (const [name, value] of [
    ['unit', 'Each'],
    ['product', 'Bottle'],
    ['warehouse', 'Main'],
    ['supplier', 'River Works'],
    ['customer', 'Maple Shop'],
  ]) {
    await menu('Master data', name[0].toUpperCase() + name.slice(1) + 's');
    await button('New ' + name).click();
    await fill('Name', value);
    if (name === 'product') {
      await fill('SKU', 'BOTTLE-750');
      await choose('Unit', 'Each');
    }
    if (name === 'warehouse') await choose('Branch', 'Main');
    await button('Save').click();
    await expect(page.getByRole('cell', { name: value, exact: true })).toBeVisible();
  }
  async function order(purchase: boolean) {
    const type = purchase ? 'Purchase' : 'Sales';
    await menu(purchase ? 'Purchasing' : 'Sales', type + ' orders');
    await button('New ' + type.toLowerCase() + ' order').click();
    await choose(purchase ? 'Supplier' : 'Customer', purchase ? 'River Works' : 'Maple Shop');
    await choose('Warehouse', 'Main');
    await choose('SKU', 'BOTTLE-750 · Bottle');
    await fill('Units', purchase ? '100' : '30');
    await fill('Unit price (₹)', purchase ? '100' : '150');
    await button('Save').click();
  }
  async function act(name: string, quantity?: string) {
    await page
      .locator('article')
      .getByRole('button', { name: new RegExp('^' + name + '$', 'i') })
      .click();
    if (quantity) await page.getByRole('spinbutton', { name: /remaining/ }).fill(quantity);
    await page.locator('.editor .primary').click();
    await expect(page.locator('.editor')).toHaveCount(0);
  }
  await order(true);
  await act('approve');
  await act('receive', '60');
  await act('receive', '40');
  await order(false);
  await act('confirm');
  await act('dispatch', '20');
  await page.getByText('partly dispatched', { exact: true }).waitFor();
  await capture('partial');
  await act('dispatch', '10');
  await menu('Sales', 'Shipments');
  await button('Confirm delivery').first().click();
  await page.locator('.editor .primary').click();
  await expect(page.getByText('Delivered', { exact: true })).toBeVisible();
  await menu('Inventory', 'Stock movements');
  await page.getByRole('button', { name: /^SH-/ }).first().click();
  await page.getByRole('button', { name: /^SO-/ }).first().click();
  await expect(page.locator('article .state')).toHaveText('dispatched');
  await menu('Finance', 'Invoices');
  await button('Issue invoice').click();
  await page.getByRole('combobox', { name: 'Order', exact: true }).selectOption({ index: 1 });
  await fill('Due date', '2027-01-01');
  await button('Save').click();
  await expect(page.getByText('4500.00', { exact: true }).first()).toBeVisible();
  const download = page.waitForEvent('download');
  await button('PDF').click();
  expect((await download).suggestedFilename()).toMatch(/^INV-.*[.]pdf$/);
  async function settle(reference: string, amount: string) {
    await menu('Finance', 'Payments');
    await button('Record payment').click();
    await fill('Payment reference', reference);
    await fill('Amount (INR)', amount);
    await page.getByRole('combobox', { name: 'Open document' }).selectOption({ index: 0 });
    await fill('Allocate (INR)', amount);
    await button('Save').click();
    await expect(page.getByText(reference)).toBeVisible();
  }
  await settle('WIRE-101', '2000');
  await page.getByRole('button', { name: /^INV-.*2000/ }).click();
  await page.locator('tbody').getByRole('button', { name: 'Batches', exact: true }).last().click();
  await expect(page.getByRole('heading', { name: 'Dispatch trace' })).toBeVisible();
  await page.locator('tbody button').last().click();
  await expect(page.getByRole('heading', { name: 'Goods receipts' })).toBeVisible();
  await page.getByRole('navigation').getByRole('button', { name: 'Overview' }).click();
  await expect(page.locator('.kpis .kpi').first().locator('dd').first()).toHaveText('₹2,500.00');
  await button('Receivable').click();
  await expect(page.locator('.sources').getByRole('button', { name: /^INV-/ })).toBeVisible();
  await expect(page.locator('.sources tbody .num').first()).toHaveText('2500.00');
  await capture('overview');
  await button('Reports').click();
  await expect(page.getByText(/1 open document/)).toBeVisible();
  await capture('report');
  await page.getByText('Saved views and schedules').click();
  await fill('View name', 'Open balances');
  await button('Save current result filters').click();
  await expect(button('Open balances')).toBeVisible();
  await page.getByRole('button', { name: /^INV-/ }).click();
  await expect(page.getByRole('heading', { name: 'Invoices', exact: true })).toBeVisible();
  await settle('WIRE-102', '2500');
  await menu('Finance', 'Invoices');
  await expect(page.getByRole('cell', { name: 'paid', exact: true })).toBeVisible();
  await menu('Finance', 'Supplier bills');
  await button('Record bill').click();
  const po = await page
    .getByRole('combobox', { name: 'Order' })
    .locator('option')
    .nth(1)
    .textContent();
  const number = po?.match(/PO-\d+-\d+/)?.[0];
  expect(number).toBeTruthy();
  await page.locator('input[type=file]').setInputFiles({
    name: 'demo.txt',
    mimeType: 'text/plain',
    buffer: Buffer.from('Invoice: TEST-123\n' + number + '\nDue: 2027-02-01\nTotal: INR 10,000.00'),
  });
  await expect(page.getByText(/Draft only/)).toBeVisible();
  await page.getByRole('checkbox').check();
  await button('Save').click();
  await expect(page.getByRole('cell', { name: 'TEST-123' })).toBeVisible();
  await menu('Inventory', 'Stock balances');
  await expect(page.locator('.available')).toHaveText('70');
  for (const width of [1440, 900, 390]) {
    await page.setViewportSize({ width, height: 850 });
    await expect(page.locator('.available')).toBeInViewport();
    await capture('balance' + width);
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(
      width,
    );
  }
  await page.setViewportSize({ width: 1440, height: 900 });
  await button('Switch company').click();
  await page.getByRole('button', { name: /Demo Supply/ }).click();
  await expect(page.locator('.kpis .kpi').first().locator('dd').first()).toHaveText('₹0.00');
  await menu('Inventory', 'Stock balances');
  await expect(page.getByText('No stock balances yet')).toBeVisible();
  await expect(page.getByText('BOTTLE-750')).toHaveCount(0);
  await button('Sign out').click();
  await expect(button('Sign in')).toBeVisible();
  expect(errors).toEqual([]);
});
