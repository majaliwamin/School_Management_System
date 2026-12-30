# Phase 3 — role permissions

All authorization is applied on the API, independent of web or Flutter UI controls.

| Role | Read | Create/update/delete | Record scope |
|---|---|---|---|
| Administrator | All modules, including accounts | All school records; account create/edit/deactivate/reset (no hard delete) | Entire school |
| Headteacher | All school modules; not accounts | Students, classes, staff, attendance, assessments, timetable, academic terms, subjects | Entire school; fees read-only |
| Teacher | Classes, learner directory, attendance, assessments, timetable, academic terms, subjects, reports | Attendance and assessments | Assigned classes; teachers only see associated timetable staff names |
| Bursar | Classes, learner directory, fees | Fees | Entire school; no student contact fields |
| Student | Own enrolment, attendance, assessments, fees, class/timetable, academic terms, subjects, reports | None | One linked learner |
| Parent/guardian | Linked learner enrolment, attendance, assessments, fees, class/timetable, academic terms, subjects, reports | None | One or more linked learners |

Admin creates a username, selects a role, supplies a password of at least 8 characters (no special-character or uppercase requirement), and assigns classes for teachers or learners for students/parents. Student accounts require exactly one learner. Parent accounts may link several. Admins can disable accounts and reset passwords. Changing username, role, status, scope or password revokes existing sessions for that account. Account changes are audited. An administrator cannot demote or deactivate their own account; accounts are deactivated instead of hard deleted.

Passwords are stored only as salted PBKDF2-HMAC-SHA256 hashes. Public API results never return hashes or passwords. The API filters restricted lists and dashboards and checks both the original and requested target record when a teacher edits an attendance/result record. Student/parent/teacher/bursar student directory responses omit guardian and phone fields. Account assignments use foreign keys. API responses are marked no-store.

Teacher access is class-based, not subject- or period-specific. There is no multi-school tenancy, parental identity verification, password recovery by email, MFA or distributed login throttling yet. These remain required considerations before production deployment.

## Demo sign-in

All six fictional demo roles use the same password `tayob`: `admin`, `headteacher`, `teacher`, `bursar`, `student`, `parent`. Admin can create additional accounts. Demo data is prohibited when SMS_DEMO_MODE=0. Use a separate clean production database and a unique secret.

## Validation

The five Phase 1 smoke tests and eight new authorization integration tests pass. Tests cover role catalog, tenant-like per-learner scope (within one school), cross-class writes, read-only restrictions, account creation, assignment validation, session revocation, deactivation, self-demotion protection and password rotation. The database migration was exercised against an actual Phase 1 database; existing student records survived, and repeated initialization was idempotent. Native Flutter compilation and visual browser testing remain unverified because neither SDK nor functional Chromium binary is available.

The login page uses one compact portal dropdown. In demo mode selecting a portal fills the corresponding demo username automatically; the shared password is `tayob`. The backend validates the optional portal against the account's actual role. Existing unmodified demo passwords are upgraded once; customized credentials are preserved. Production initialization still requires a unique administrator password of at least 8 characters (no special-character or uppercase requirement) and never seeds demo accounts.

## Academic operations

Admins and headteachers manage academic terms and subjects. Teachers, students and guardians can read the catalogue. The bulk attendance API requires attendance write permission and validates every learner against the selected active class roster before any changes. Report cards require assessment and attendance read permission and enforce linked-student or assigned-class scope; the bursar has no access. Reports use the selected term date range and current class, not historical class membership.


## Phase 4 — formal examinations

Administrators and headteachers can create exam sessions, configure the illustrative grade scale, review and publish submitted results, reopen or withdraw results, and delete drafts. Teachers can read, enter marks and submit sessions only for forms currently assigned to them. Students and parents can only access published results of their linked learners and cannot read class aggregates, draft details, or grade-scale settings. Bursars cannot access formal examinations. Examination roster capture is independent of subsequent enrolment changes; the historical form is used for examination access.

Formal exam records are separate from existing continuous assessments. Mark-sheet transactions validate the complete submitted batch before saving, and a session cannot be submitted until all papers are scored or explicitly marked absent. The applied grading scale is frozen at submission. Published results must be withdrawn before correction, and the withdrawal is audited.


## Phase 5 — school finance

The finance API independently enforces roles: admin and bursar may issue and adjust unpaid fee invoices, configure instalments, post receipts and expense vouchers, and void transactions with a correction reason. A headteacher may read the entire finance subledger and reports but cannot write. Students and parents can only read invoices, instalments and receipt details for their linked learners; they cannot see all-school totals or expenses. Teachers are denied all finance API endpoints. Legacy fee updates cannot overwrite paid amounts, and invoices with any posted or opening payment history cannot be deleted. Old totals are imported as undated opening credits, never fictitious dated receipts. The audit log records billing, posting, plan and void actions. Receipt/voucher identifiers are durable only within the actual database; the free demo filesystem can reset. Financial records require production storage and unique personal accounts before real use.
