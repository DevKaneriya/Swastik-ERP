# ERP module inventory

Snapshot: 26 December 2026. Local commit `9c43c7c`. The local tracking reference reports this checkout one commit behind `origin/main`; the remote has not been fetched for this review. Source inventory is not proof that an operation works.

The Angular client uses one shared company workspace with role-filtered navigation, plus the separate Django admin. There are seven membership roles: owner, manager, warehouse, sales, accountant, HR and employee. Two owner accounts belong to separate companies. A Django superuser is a separate global administration identity; it does not itself confer company membership. The nine supplied accounts are identities, not nine independently implemented dashboards.

Backend apps: accounts, catalog, common, finance, inventory, organizations, partners, people, purchasing, reporting, sales and work. Company membership scopes records and may include a branch grant; user, company, branch and membership are distinct entities.

Owner navigation observed in the browser (58 tabs):

- Inventory: Stock balances, Stock movements, Batches, Dispatch trace, Transfers, Returns, Stock counts.
- Purchasing: Purchase orders, Goods receipts, Quote requests, Supplier offers.
- Sales: Sales orders, Shipments, Leads, Quotes.
- Master data: Products, Variants, Units, Warehouses, Suppliers, Customers, Price lists, Product images.
- Insights: Reports, containing 14 report types.
- Administration: Company settings, Members, Invitations, Audit history, Branches.
- Work: Milestones, Projects, Tasks, Time entries, Support tickets, Ticket messages, Documents, Reminder preferences, Notifications.
- Finance: Chart of accounts, Manual entries, Customer advances, Monthly budgets, Recurring expenses, Supplier returns, Overview, Invoices, Supplier bills, Payments, Refunds, Credit notes, Journal, Aging, Expenses.
- People: Employees, Attendance, Holidays, Leave, Payslips.

The visible navigation differs by role. The matrix workbook records observed visibility counts and selected tested permissions; it does not assert a complete permission policy. The optional assistant is disabled in the local configuration. Recruitment, factory production and external payment processing were not established as implemented by this inventory and should not be treated as passed.
