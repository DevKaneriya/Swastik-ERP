# Database validation

The project suite ran against pytest-django's separate PostgreSQL database. No reset or destructive test was applied to the existing development database. The automated tests include primary/foreign-key and membership uniqueness checks, company scoping, duplicate requests, transaction rollback, competing stock reservations, duplicate receipts, journal balance, financial totals, payroll and populated backup/restore. See `evidence/project-tests.xml` for individual test names and results.

The purchase/sale browser journey asserted a final balance of 70 available units after receiving 100 and dispatching 30. The API release test independently asserted invoice ₹4,500, after a ₹2,000 receipt receivable ₹2,500, payable ₹10,000, cost of sales ₹3,000 and inventory cost ₹7,000. The expanded HR browser check produced a payslip with gross ₹30,000, one unpaid calendar day, payable days 30 and net ₹29,032.26 for January 2027. These are test fixtures, not production accounting certification.

Not verified: every model constraint, every record transition, all combinations of concurrency, large datasets, destructive operations in admin, or database-level inspection for every browser form. Existing demo business data was preserved.
