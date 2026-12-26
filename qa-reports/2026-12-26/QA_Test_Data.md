# Synthetic test data record

All data below was created in pytest-django's disposable PostgreSQL test database. Passwords were generated at runtime and are not recorded here. The test database was removed by pytest after the runs; the normal development database was not reset.

- Core trade: one synthetic company, unit, product and variant, warehouse, supplier and customer. Purchase 100 units at ₹100, receive 60 and 40, sell 30 at ₹150, dispatch 20 and 10, invoice ₹4,500, receive ₹2,000 and ₹2,500; selected tests also create bills, supplier payments, returns and journals.
- Additional browser test: an isolated project with ₹5,000 budget, a ₹1,500 monthly expense budget, ₹250 expense, asset account, lead, holiday, project milestone and task.
- People: a synthetic HR member and employee with ₹30,000 monthly salary, one 8-hour attendance record and one approved unpaid day in January 2027; the expected browser-visible payslip net was ₹29,032.26.
- Separate generated test identities were created for manager, warehouse, salesperson, accountant, HR, employee and a global admin. Separate browser contexts were used for the selected role tests.
- One project was created under the first synthetic company and checked absent under the second synthetic company. This is one isolation scenario, not proof for every entity or export.

The source scripts generate credentials afresh. They do not use the real supplied account passwords.
