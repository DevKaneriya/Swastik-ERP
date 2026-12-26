# Workflow validation

## Follow-up

`evidence/release-followup-tests.xml` records 60 passing project tests, including the new browser cross-role handoff. In a disposable database it covers purchase approval and receipt, sale and dispatch, invoicing and payment, excessive-payment rejection, report reconciliation and CSV contents, return with quarantine, credit note, and owner-approved stock transfer with a rejected incorrect receipt count. The final database checks cover stock, availability, payment and credit. Selected role and company denials were also exercised from the browser. The table below records the original assessment; these specific handoffs are now covered but the remaining exhaustive variants still apply.

Environment: local checkout `9c43c7c`, PostgreSQL test database, Edge through Playwright. The 59-case project suite and expanded browser test ran against disposable Django test databases. Test accounts in these automated runs were synthetic, with passwords generated at runtime.

| Workflow | Evidence and outcome | Remaining coverage |
|---|---|---|
| Purchase to pay | Project browser test creates supplier/product/order, approves and partially receives 60 + 40, issues supplier bill; API/integration tests also exercise settlement and reconciliation. PASS for asserted cases. | The exact requested cross-role owner → warehouse → accountant browser handoff was not completed. |
| Order to cash | Project browser test creates customer and sales order, confirms, dispatches 20 + 10, invoices ₹4,500, receives ₹2,000 + ₹2,500 and verifies stock 70. PASS for asserted cases. | Full cross-role handoff, every cancellation variant and every UI action remain untested in browser. |
| Returns, transfers, stock integrity | Integration tests create and verify lots, returns, credits, transfers, duplicate receipt and competing reservations. PASS for asserted API cases. | Full UI and cross-role transfer/return flows not verified. |
| Expenses and accounting | Expanded browser test creates an expense, monthly budget and account. Integration tests cover approval restrictions, manual entries, tax, double-entry balance and settlement. PASS for those cases. | Complete multi-user UI approval and all export variants remain untested. |
| People and payroll | Expanded browser test creates employee, holiday, attendance and unpaid leave, approves leave and prepares a payslip. Pending leave correctly blocked preparation. Integration tests assert payroll arithmetic and privacy. PASS for those cases. | Full employee self-service, every denial and final payout via browser remain untested. |
| Projects and work | Expanded browser test creates project, milestone and task. Integration tests cover nested tasks, documents and privacy. PASS for those cases. | Every ticket/document action and cross-user handoff not verified in browser. |
| Organization isolation | Existing project browser test switches company and verifies product absence; expanded isolated browser test confirms a project created in one company is absent from another. Integration tests cover additional scoped records and memberships. PASS for asserted cases. | Not every entity, ID manipulation and export combination has been tested. |
| Reports | Fourteen report types opened and ran without immediate alert in a prior browser smoke check. Integration tests validate selected totals and export/privacy cases. | Not every report/filter/export has been reconciled to controlled data in browser. |
| Authentication | Isolated browser sessions logged in/out for selected membership roles; invalid owner login and ordinary-user denial of Django admin were checked; isolated Django admin login succeeded. BUG-001 reproduced an inability to sign out while the shared authentication throttle is exhausted. BUG-002 confirms the resulting message appears below the initial desktop viewport. FAIL for the throttled sign-out scenario. | Full account-by-account invalid-password, expiry, reset and all session scenarios are not complete. |

No release-wide workflow pass percentage is asserted: these workflows have different scopes and many requested cases are untested.
