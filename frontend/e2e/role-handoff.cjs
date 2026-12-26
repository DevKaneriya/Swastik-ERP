const { chromium } = require('playwright');
const { resolve } = require('path');

(async () => {
  const browser = await chromium.launch({
    channel: process.env.ERP_BROWSER || 'msedge',
    headless: true,
  });
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
  const base = process.env.ERP_TEST_URL;
  let authorization = '';
  page.on('request', (request) => {
    if (request.headers().authorization) authorization = request.headers().authorization;
  });
  page.setDefaultTimeout(12000);
  await page.route(base + '/**', (route) => {
    const path = new URL(route.request().url()).pathname;
    return path.startsWith('/api/')
      ? route.continue()
      : route.fulfill({ path: resolve('dist/frontend/browser', path.slice(1) || 'index.html') });
  });
  const button = (name) => page.getByRole('button', { name, exact: true });
  const menu = async (group, name) => {
    const nav = page.getByRole('navigation', { name: 'Operations' });
    const toggle = nav.getByRole('button', { name: group, exact: true });
    if ((await toggle.getAttribute('aria-expanded')) !== 'true') await toggle.click();
    await nav.getByRole('button', { name, exact: true }).click();
  };
  const fill = (label, value) => page.getByLabel(label, { exact: true }).fill(value);
  const choose = (label, value) =>
    page.getByRole('combobox', { name: label, exact: true }).selectOption({ label: value });
  const login = async (user, password) => {
    await fill('Username', user);
    await fill('Password', password);
    await button('Sign in').click();
    await page.getByRole('button', { name: /Demo Traders/ }).click();
    await page.locator('nav[aria-label="Operations"]').waitFor();
  };
  const switchTo = async (role) => {
    await button('Sign out').click();
    authorization = '';
    await login(
      role === 'owner' ? 'traders_owner' : 'handoff_' + role,
      role === 'owner'
        ? process.env.DEMO_TRADERS_PASSWORD
        : process.env['QA_' + role.toUpperCase() + '_PASSWORD'],
    );
  };
  const denied = async (company, resource, expected) => {
    if (!authorization) throw new Error('No authenticated browser request captured');
    const status = await page.evaluate(
      async ({ company, resource, authorization }) =>
        (
          await fetch(`/api/v1/companies/${company}/${resource}/`, {
            headers: { Authorization: authorization },
          })
        ).status,
      { company, resource, authorization },
    );
    if (status !== expected)
      throw new Error(`${resource} returned ${status}, expected ${expected}`);
  };
  const act = async (name, quantity) => {
    await page
      .locator('article')
      .getByRole('button', { name: new RegExp('^' + name + '$', 'i') })
      .click();
    if (quantity) await page.getByRole('spinbutton', { name: /remaining/ }).fill(quantity);
    await page.locator('.editor .primary').click();
    await page.locator('.editor').waitFor({ state: 'detached' });
  };
  try {
    await page.goto(base);
    await login('traders_owner', process.env.DEMO_TRADERS_PASSWORD);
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
      await page.getByRole('cell', { name: value, exact: true }).waitFor();
    }
    await menu('Master data', 'Warehouses');
    await button('New warehouse').click();
    await fill('Name', 'Secondary');
    await choose('Branch', 'Main');
    await button('Save').click();
    await page.getByRole('cell', { name: 'Secondary', exact: true }).waitFor();
    await menu('Purchasing', 'Purchase orders');
    await button('New purchase order').click();
    await choose('Supplier', 'River Works');
    await choose('Warehouse', 'Main');
    await choose('SKU', 'BOTTLE-750 · Bottle');
    await fill('Units', '100');
    await fill('Unit price (₹)', '100');
    await button('Save').click();
    await act('approve');
    await switchTo('warehouse');
    await denied(process.env.QA_COMPANY_ID, 'members', 403);
    await denied(process.env.QA_COMPANY_ID, 'invoices', 403);
    await denied(process.env.QA_OTHER_COMPANY_ID, 'products', 404);
    await menu('Purchasing', 'Purchase orders');
    await act('receive', '100');
    await switchTo('sales');
    await denied(process.env.QA_COMPANY_ID, 'members', 403);
    await denied(process.env.QA_COMPANY_ID, 'invoices', 403);
    await denied(process.env.QA_OTHER_COMPANY_ID, 'products', 404);
    await menu('Sales', 'Sales orders');
    await button('New sales order').click();
    await choose('Customer', 'Maple Shop');
    await choose('Warehouse', 'Main');
    await choose('SKU', 'BOTTLE-750 · Bottle');
    await fill('Units', '30');
    await fill('Unit price (₹)', '150');
    await button('Save').click();
    await act('confirm');
    await switchTo('warehouse');
    await menu('Sales', 'Sales orders');
    await act('dispatch', '30');
    await switchTo('accountant');
    await menu('Finance', 'Invoices');
    await button('Issue invoice').click();
    await page.getByRole('combobox', { name: 'Order', exact: true }).selectOption({ index: 1 });
    await fill('Due date', '2027-01-01');
    await button('Save').click();
    await page.getByText('4500.00', { exact: true }).first().waitFor();
    await menu('Finance', 'Payments');
    await button('Record payment').click();
    await fill('Payment reference', 'HANDOFF-001');
    await fill('Amount (INR)', '4501');
    await page.getByRole('combobox', { name: 'Open document' }).selectOption({ index: 0 });
    await fill('Allocate (INR)', '4501');
    await button('Save').click();
    await page
      .getByRole('alert')
      .getByText(/excessive allocation/i)
      .waitFor();
    await fill('Amount (INR)', '4500');
    await fill('Allocate (INR)', '4500');
    await button('Save').click();
    await page.getByText('HANDOFF-001').waitFor();
    await menu('Finance', 'Invoices');
    await page.getByRole('cell', { name: 'paid', exact: true }).waitFor();
    await button('Reports').click();
    await page.getByRole('heading', { name: /Receivables ·/ }).waitFor();
    await page.locator('select[name="report"]').selectOption('sales');
    await page.getByRole('heading', { name: /Sales ·/ }).waitFor();
    await page.locator('.metrics').getByText('4500.00', { exact: true }).waitFor();
    await page.locator('.metrics').getByText('3000.00', { exact: true }).waitFor();
    await page.locator('.metrics').getByText('1500.00', { exact: true }).waitFor();
    const download = page.waitForEvent('download');
    await button('CSV').click();
    const file = await download;
    if (!file.suggestedFilename().endsWith('.csv')) throw new Error('Sales report CSV missing');
    const chunks = [];
    for await (const chunk of await file.createReadStream()) chunks.push(chunk);
    const csv = Buffer.concat(chunks).toString('utf8');
    for (const value of ['BOTTLE-750', '4500.00', '3000.00', '1500.00']) {
      if (!csv.includes(value)) throw new Error('Sales CSV missing ' + value);
    }
    await page.locator('select[name="report"]').selectOption('stock');
    await page.getByRole('heading', { name: /Stock ·/ }).waitFor();
    await page
      .getByRole('row')
      .filter({ hasText: 'BOTTLE-750' })
      .getByText('70', { exact: true })
      .first()
      .waitFor();
    await switchTo('warehouse');
    await menu('Inventory', 'Returns');
    await button('New entry').click();
    await page.getByRole('combobox', { name: 'Dispatch and batch' }).selectOption({ index: 1 });
    await fill('Units', '2');
    await fill('Quarantine units', '1');
    await fill('Reason', 'Damaged test item');
    await page.locator('form.editor').getByRole('button', { name: 'Save', exact: true }).click();
    await page.getByRole('cell', { name: 'Damaged test item', exact: true }).waitFor();
    await switchTo('accountant');
    await menu('Finance', 'Credit notes');
    await button('New entry').click();
    await page.getByRole('combobox', { name: 'Approved return' }).selectOption({ index: 1 });
    await page.locator('form.editor').getByRole('button', { name: 'Save', exact: true }).click();
    await page.getByRole('cell', { name: '300.00', exact: true }).waitFor();
    await switchTo('warehouse');
    await menu('Inventory', 'Transfers');
    await button('New entry').click();
    await page.getByRole('combobox', { name: 'Batch and location' }).selectOption({ index: 1 });
    const destination = page.getByRole('combobox', { name: 'Destination' });
    const secondary = await destination
      .locator('option')
      .filter({ hasText: 'Secondary' })
      .getAttribute('value');
    await destination.selectOption(secondary);
    await fill('Units', '5');
    await page.locator('form.editor').getByRole('button', { name: 'Save', exact: true }).click();
    await page.getByRole('cell', { name: 'draft', exact: true }).waitFor();
    await switchTo('owner');
    await menu('Inventory', 'Transfers');
    await page
      .locator('tbody')
      .getByRole('button', { name: /^approve$/i })
      .click();
    await page
      .locator('form.editor')
      .getByRole('button', { name: /^approve$/i })
      .click();
    await page.getByRole('cell', { name: 'approved', exact: true }).waitFor();
    await switchTo('warehouse');
    await menu('Inventory', 'Transfers');
    await page
      .locator('tbody')
      .getByRole('button', { name: /^send$/i })
      .click();
    await page
      .locator('form.editor')
      .getByRole('button', { name: /^send$/i })
      .click();
    await page.getByRole('cell', { name: /in[_ ]transit/i }).waitFor();
    await page
      .locator('tbody')
      .getByRole('button', { name: /^receive$/i })
      .click();
    await fill('Units received', '4');
    await page
      .locator('form.editor')
      .getByRole('button', { name: /^receive$/i })
      .click();
    await page
      .getByRole('alert')
      .getByText(/count differs/i)
      .waitFor();
    await fill('Units received', '5');
    await page
      .locator('form.editor')
      .getByRole('button', { name: /^receive$/i })
      .click();
    await page.getByRole('cell', { name: 'received', exact: true }).waitFor();
    console.log('Cross-role purchase, stock, sale, invoicing and payment completed.');
  } finally {
    await browser.close();
  }
})().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
