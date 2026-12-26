# ERP test plan

Test the local checkout only. Use the Django test runner's separate PostgreSQL test database for data-changing automated and browser workflows; do not reset the development database, post real payments or send external communications. The test suite creates temporary synthetic credentials and destroys its test database on normal completion.

1. Inventory roles, navigation and core entities before execution.
2. Run the existing integration and browser suites with PostgreSQL's tools on PATH. Record actual outcomes and distinguish environment failures.
3. Exercise additional browser data entry with synthetic values and assertions on saved records, including HR and finance workflows.
4. Check role navigation, isolation and reports; avoid equating page load with feature coverage.
5. Record observed failures and retest before classifying defects. Mark unavailable or unexecuted scenarios explicitly.

Release decisions require all critical workflows, security and permissions, data integrity and each requested tab action to be verified. This report records a bounded assessment; unexecuted cases are not passes. No application source changes or bug fixes are authorized during the initial test phase.

The form sweep checks only controls already invalid in a newly opened owner creation form. It verifies that the form remains open and no POST is observed immediately after the click. It does not exercise all field combinations, server-side validation or forms unavailable to that role.
