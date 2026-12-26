# ERP QA report — 26 December 2026

## Follow-up after fixes

### Release follow-up

The current follow-up remains **not ready for release**: the intended deployment environment and the scope of optional portals/factory planning have not been confirmed, and the outstanding coverage listed below remains incomplete. The original test-case workbook records the initial assessment; broad GAP rows have not been reclassified as complete.

- The full project suite, including the new cross-role browser test and the existing backup/restore integration test, passed: **60 tests** (`evidence/release-followup-tests.xml`). The database and accounts were disposable and synthetic.
- The new browser test exercised an owner creating and approving a purchase, warehouse receiving stock, sales confirming an order, warehouse dispatching, and accounting invoicing and receiving payment. It rejected an excessive payment and accepted a corrected payment. The sales report showed revenue 4,500, cost 3,000 and margin 1,500; downloaded CSV contents and stock report quantity were checked.
- Warehouse returned two units (one quarantined), accounting issued a 300 credit note, and a five-unit warehouse transfer proceeded through warehouse creation, owner approval, warehouse dispatch and receipt. An incorrect received count was rejected. The final database checks verified the balances, available stock, payment and credit note.
- Browser-originated requests verified that the warehouse and sales users were denied members and invoices in their own company and product access in a different company. These are selected checks, not exhaustive permissions coverage.
- Django's deployment check passed with `config.production`; an actual production HTTPS proxy, host, operating procedures and workload were not tested. A check against base settings yielded HTTPS/HSTS warnings, which do not apply to the production configuration check.
- The bug workbook marks BUG-001 and BUG-002 fixed with a targeted browser regression. The initial-finding descriptions below are retained as historical evidence. The spreadsheets were reopened to check changed values; visual rendering remains unverified.

BUG-001 and BUG-002 were changed after this initial report. A browser regression (`evidence/auth-fix.xml`) passed: after exhausting the CSRF endpoint rate limit, sign-out succeeded, and a simulated sign-out failure displayed its error within the viewport. Separate CSRF and logout limits remain in place. This does not establish exhaustive authentication or accessibility coverage. The historical findings and counts below describe the initial test run; the remaining coverage gaps still apply.

After the changes, the existing project suite passed again: 59 tests, including its browser purchase-to-payment and sales workflow (`evidence/post-fix-project-tests.xml`). The sign-out regression additionally checked refresh-token revocation in the test database. No new comprehensive per-tab or cross-role coverage was completed in this follow-up.

## Decision: NOT READY FOR RELEASE

This is an incomplete assessment, not a certification. Two medium-severity defects are confirmed and extensive requested coverage remains unexecuted. It would be misleading to claim that every button, endpoint, role, workflow or data combination has passed.

## Scope and results

- Version: local commit `9c43c7c`; the local tracking reference says one commit behind `origin/main`. Remote freshness was not checked.
- Architecture: one Angular company workspace with seven membership roles and separate Django administration. Nine supplied identities do not represent nine distinct implementations.
- Inventory: 12 backend app directories and 58 owner navigation tabs; Reports contains 14 report types. Counts are from source/browser inventory, not a count of all possible sub-actions or API endpoints.
- Existing project suite: **59 passed, 0 failed** using a separate PostgreSQL test database (`evidence/project-tests.xml`).
- Expanded browser workflow: **1 automated test passed** (`evidence/browser-final.xml`) covering project, budget, expense, account, lead, holiday, milestone, task, employee, attendance, leave approval and payroll preparation, plus selected separate-role sessions, invalid login, required project name, payroll calculation, normal-user admin denial, Django admin login and a company-isolation check. This is one test with multiple checks, not 12 independent test results.
- Deliberate defect reproduction: the reproduction test passed by detecting the defect; the product scenario itself **failed** (BUG-001, medium severity). Its earlier unpaced exploratory run also hit the 429 limit. A passing reproduction test does not mean the bug is fixed.
- Previously observed navigation smoke: all 58 owner tabs, the visible tabs for the other supplied membership roles, and 14 report selections loaded without immediate alerts; these checks do not validate every action or business result.
- An isolated owner browser sweep checked 58 tabs for eligible creation forms: **42** invalid forms stayed open without issuing a POST; **16** tabs/forms were not tested by this specific sweep because no eligible control or currently invalid required field was available. The 16 are not automatically classified as absent features. Details are in `evidence/form-required.json`.

The test-case workbook contains 241 recorded rows: 160 PASS, 2 FAIL, 77 NOT TESTED and 2 NOT APPLICABLE. Of 162 executed rows, 160 passed (98.8%); the denominator mixes broad automated tests, navigation and narrow empty-form checks and is **not** a measure of overall ERP coverage or release readiness. The Dashboard summary's percentages apply only to initial tab navigation. Workflow-wide completion percentages cannot be computed reliably without an approved complete case inventory.

## Confirmed defect

BUG-001: the shared authentication rate limit can also block sign-out; HTTP 429 leaves a signed-in user in the workspace until a successful retry. BUG-002: the resulting error is below the initial viewport at the tested desktop size, so the user must scroll to see it. See `ERP_Security_Test_Report.md` and `ERP_Bug_Report.xlsx`. No critical/high finding was confirmed in the checks performed; that is not evidence that none exists.

## Missing, skipped and untested

- CSRF exists and selected tests ran; it was not skipped.
- The optional offline assistant was disabled in the local configuration; assistant behavior was not tested.
- Supplier/customer portal logins, recruitment, factory planning and real banking/payment execution were not established as supported workflows. Do not treat these as passed or assume they are required without a product decision.
- Not completed: every dashboard form and action; all nine supplied accounts under every condition; all Django admin models and destructive actions; all API endpoints; exhaustive access-control, cross-organization and export permutations; load/performance benchmarking; all UI/mobile/accessibility checks; every report reconciliation; and all requested negative/security tests.
- A temporary browser run failed because the intentionally rapid authentication activity exhausted the real 30/minute limit; a paced rerun passed the selected role checks. This is evidence for BUG-001, not a data-entry failure.

## Next actions

1. Agree whether logout must remain available when login/CSRF traffic is throttled; fix and regress BUG-001 and BUG-002 with approval.
2. Complete a case-by-case role/permission and UI action matrix, including actual supplied accounts, direct object access, exports and admin restrictions.
3. Run controlled cross-role transactions and verify database effects and reconciliation for every major workflow.
4. Test invalid inputs, repeated submissions, concurrent activity, accessible/mobile views and performance under an agreed workload.
5. Confirm product requirements for unsupported or disabled features, then repeat against the intended release commit and deployment configuration.

No application business logic was modified. Reports and scripts are local QA artifacts; test data was created in disposable test databases.

The three spreadsheets were reopened and their row counts and statuses checked programmatically. A spreadsheet rendering engine was unavailable, so visual layout in Excel was not independently verified.
