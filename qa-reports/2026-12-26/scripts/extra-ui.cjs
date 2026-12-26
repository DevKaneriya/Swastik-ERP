const { createRequire } = require('module');
const { resolve } = require('path');
const requireFrontend = createRequire(resolve('package.json'));
const { chromium } = requireFrontend('playwright');

(async () => {
  const browser = await chromium.launch({ channel: 'msedge', headless: true });
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
  const base = process.env.ERP_TEST_URL;
  page.setDefaultTimeout(12000);
  await page.route(base + '/**', route => {
    const path = new URL(route.request().url()).pathname;
    if (path.startsWith('/api/')) return route.continue();
    return route.fulfill({ path: resolve('dist/frontend/browser', path.slice(1) || 'index.html') });
  });
  const button = name => page.getByRole('button', { name, exact: true });
  const fill = (label, value) => page.getByLabel(label, { exact: true }).fill(value);
  const open = async name => { await button(name).click(); await button('New entry').click(); };
  const save = async expected => {
    await page.locator('form.editor').getByRole('button', { name: 'Save', exact: true }).click();
    try { await page.getByRole('cell', { name: expected, exact: true }).first().waitFor(); }
    catch (error) { console.error('SCREEN:', await page.locator('main').innerText()); throw error; }
    console.log('PASS ' + expected);
  };
  try {
    await page.goto(base);
    if (await button('Sign in').isEnabled()) throw new Error('Empty credentials unexpectedly allowed');
    await fill('Username', process.env.QA_OWNER_USERNAME);
    await fill('Password', 'invalid-synthetic-password');
    await button('Sign in').click();
    await page.locator('[role="alert"]').waitFor();
    await fill('Password', process.env.DEMO_TRADERS_PASSWORD);
    await button('Sign in').click();
    await page.getByRole('button', { name: /Demo Traders/ }).click();
    await open('Projects');
    await page.locator('form.editor').getByRole('button', { name: 'Save', exact: true }).click();
    if (await page.getByLabel('Project name', { exact: true }).evaluate(el => el.validity.valid)) throw new Error('Empty project name unexpectedly valid');
    await fill('Project name', 'Isolated UI project');
    await fill('Budget (INR)', '5000');
    await save('Isolated UI project');
    await open('Monthly budgets');
    await fill('Month', '2027-01');
    await fill('Category', 'UI Travel');
    await fill('Amount (INR)', '1500');
    await save('ui travel');
    await open('Expenses');
    await fill('Description', 'Isolated taxi');
    await fill('Category (optional)', 'UI Travel');
    await fill('Amount (INR)', '250');
    await save('Isolated taxi');
    await open('Chart of accounts');
    await fill('Name', 'UI Equipment');
    await page.locator('form.editor select[name="kind"]').selectOption('asset');
    await save('UI Equipment');
    await open('Leads');
    await fill('Name', 'Isolated lead');
    await save('Isolated lead');
    await open('Holidays');
    await fill('Holiday date', '2027-01-26');
    await fill('Name', 'Isolated holiday');
    await save('Isolated holiday');
    await open('Milestones');
    await page.getByRole('combobox', { name: 'Project', exact: true }).selectOption({ index: 1 });
    await fill('Milestone', 'Isolated milestone');
    await fill('Due date', '2027-03-01');
    await save('Isolated milestone');
    await open('Tasks');
    await page.getByRole('combobox', { name: 'Project', exact: true }).selectOption({ index: 1 });
    await fill('Task', 'Isolated task');
    await fill('Assignee username', process.env.QA_OWNER_USERNAME);
    await fill('Due date', '2027-02-01');
    await save('Isolated task');
    await button('Sign out').click();
    await fill('Username', 'ui_hr');
    await fill('Password', process.env.QA_HR_PASSWORD);
    await button('Sign in').click();
    await page.getByRole('button', { name: /Demo Traders/ }).click();
    await open('Employees');
    await fill('Full name', 'Isolated employee');
    await fill('Staff number', 'UI-001');
    await fill('Monthly salary (INR)', '30000');
    await fill('Annual paid leave days', '12');
    await save('Isolated employee');
    await open('Attendance');
    await page.getByRole('combobox', { name: 'Employee', exact: true }).selectOption({ index: 1 });
    await fill('Clock in (IST)', '2027-01-04T09:00');
    await fill('Clock out (IST)', '2027-01-04T17:00');
    await save('Isolated employee');
    await open('Leave');
    await page.getByRole('combobox', { name: 'Employee', exact: true }).selectOption({ index: 1 });
    await fill('Start', '2027-01-05');
    await fill('End', '2027-01-05');
    await page.locator('form.editor select').nth(1).selectOption('no');
    await page.locator('form.editor select').nth(2).selectOption('no');
    await page.locator('form.editor select').nth(3).selectOption('no');
    await save('Isolated employee');
    await page.locator('tbody').getByRole('button', { name: /^approve$/i }).click();
    await page.locator('form.editor').getByRole('button', { name: /^approve$/i }).click();
    await page.getByRole('cell', { name: 'approved', exact: true }).waitFor();
    await open('Payslips');
    await page.getByRole('combobox', { name: 'Employee', exact: true }).selectOption({ index: 1 });
    await fill('Salary month', '2027-01');
    await save('Isolated employee');
    await page.getByRole('cell', { name: '29032.26', exact: true }).waitFor();
    console.log('PASS unpaid leave payroll calculation');
    const roles = [
      ['qa_manager', 'QA_MANAGER_PASSWORD', 'Demo Traders'],
      ['qa_warehouse', 'QA_WAREHOUSE_PASSWORD', 'Demo Traders'],
      ['qa_sales', 'QA_SALES_PASSWORD', 'Demo Traders'],
      ['qa_accountant', 'QA_ACCOUNTANT_PASSWORD', 'Demo Traders'],
      ['qa_employee', 'QA_EMPLOYEE_PASSWORD', 'Demo Traders'],
      [process.env.QA_SUPPLY_USERNAME, 'DEMO_SUPPLY_PASSWORD', 'Demo Supply'],
    ];
    // Preserve the real auth throttle and allow the test traffic window to expire.
    await new Promise(resolve => setTimeout(resolve, 61000));
    for (const [index, [user, key, company]] of roles.entries()) {
      if (index === 3) await new Promise(resolve => setTimeout(resolve, 61000));
      const context = await browser.newContext({ viewport: { width: 1440, height: 900 } });
      const other = await context.newPage();
      await other.route(base + '/**', route => {
        const path = new URL(route.request().url()).pathname;
        return path.startsWith('/api/') ? route.continue() : route.fulfill({ path: resolve('dist/frontend/browser', path.slice(1) || 'index.html') });
      });
      await other.goto(base);
      await other.getByLabel('Username').fill(user);
      await other.getByLabel('Password').fill(process.env[key]);
      await other.getByRole('button', { name: 'Sign in', exact: true }).click();
      await other.getByRole('button', { name: new RegExp(company) }).click();
      await other.locator('nav[aria-label="Operations"]').waitFor();
      if (company === 'Demo Traders' && await other.locator('nav').getByRole('button', { name: 'Members', exact: true }).count()) throw new Error(user + ' unexpectedly sees Members');
      if (company === 'Demo Supply') {
        await other.locator('nav').getByRole('button', { name: 'Projects', exact: true }).click();
        await other.getByText('No projects yet', { exact: true }).waitFor();
        if (await other.getByText('Isolated UI project', { exact: true }).count()) throw new Error('Company project isolation failed');
      }
      await other.getByRole('button', { name: 'Sign out', exact: true }).click();
      await other.getByRole('button', { name: 'Sign in', exact: true }).waitFor();
      console.log('PASS role session ' + user);
      await context.close();
    }
    const adminContext = await browser.newContext();
    const admin = await adminContext.newPage();
    await admin.goto(base + '/admin/');
    await admin.locator('#id_username').fill('qa_employee');
    await admin.locator('#id_password').fill(process.env.QA_EMPLOYEE_PASSWORD);
    await admin.locator('input[type="submit"]').click();
    await admin.locator('.errornote').waitFor();
    console.log('PASS normal user denied Django admin');
    await admin.locator('#id_username').fill('qa_admin');
    await admin.locator('#id_password').fill(process.env.QA_ADMIN_PASSWORD);
    await admin.locator('input[type="submit"]').click();
    await admin.getByText('Site administration').waitFor();
    console.log('PASS Django administrator login');
    await adminContext.close();
  } catch (error) {
    console.error('CURRENT SCREEN:', await page.locator('main').innerText());
    if (process.env.QA_EVIDENCE) await page.screenshot({ path: resolve(process.env.QA_EVIDENCE, 'expanded-browser-failure.png'), mask: [page.locator('input[type="password"]'), page.locator('.identity')] });
    throw error;
  }
  finally { await browser.close(); }
})().catch(error => { console.error(error); process.exitCode = 1; });
