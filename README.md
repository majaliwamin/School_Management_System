# Abubaker Tayob Girls Islamic Education Center — School Management System
Independent Phase 6 application (v0.6.0), configured for the girls' school in Salima, Malawi. Python / FastAPI backend, SQLite demo / PostgreSQL production storage, responsive JavaScript web interface, and Flutter/Dart client source for Android, iOS, web and desktop.

## Run the web app
```bash
cd backend
python -m venv .venv
# activate .venv (Windows: .venv\Scripts\activate; Linux/macOS: source .venv/bin/activate)
pip install -r requirements.txt
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```
Open http://127.0.0.1:8000. Demo usernames: admin, headteacher, teacher, bursar, student, parent. All demo passwords: tayob. Demo records are fictional and stored in backend/data/school.sqlite3. The API documentation is at /docs.

## Flutter client
Flutter SDK was not present in the build environment. The Dart source is supplied, but native builds have not been compiled or verified. Install Flutter, then from flutter_client:

```bash
flutter create --project-name school_management_system --platforms=android,ios,web,windows,linux,macos .
flutter pub get
flutter run -d chrome --web-port 8080 --dart-define=SMS_API_URL=http://127.0.0.1:8000/api
```
For this separate Flutter web development origin, set SMS_CORS_ORIGINS=http://localhost:8080,http://127.0.0.1:8080 on the backend before starting. Use an HTTPS backend for real devices. On Android emulator the host address is commonly 10.0.2.2. For platform compilation, configure platform-specific network entitlements/permissions and HTTPS as required. Do not distribute demo credentials or run demo mode for real student data.

## Included
- Live dashboard with enrolment, staff, class count, attendance, collections and timetable.
- Students, classes, personnel, attendance, assessments and timetable: list, search, create, edit and delete. School finance includes dedicated billing, instalment, receipt, spending and reporting workflows.
- Academic terms, active subject catalogue, class-wide attendance marking and scoped term reports (print / save PDF in the web client).
- Shared API catalog, foreign keys, unique constraints, assessment and payment validation, timetable clash checks.
- Six roles with server-side read/write and record-level scope enforcement, account management, class and learner assignments, password changes, salted PBKDF2 hashing, expiring revocable sessions, and audit log. See docs/ROLE_PERMISSIONS.md.
- Fictional female learner and staff names, three demonstration learners in each of Forms 1–4, and MWK currency. All names and school operational data are synthetic; no actual learners or employees were sourced.
- School identification uses the owner-supplied name, location and exact PNG crest. The crest appears in the web and Flutter login/navigation, browser favicon, and web printable school documents. The original asset is preserved unchanged.

## Academic workflows
- Admins and headteachers configure non-overlapping academic terms and activate or archive subjects. Existing subject names in results and timetables are migrated into the catalogue automatically. Subjects in use cannot be deleted or renamed; archived subjects remain in historical records.
- Teachers can mark active learners in their assigned classes using Class register. Admins and headteachers can mark all classes. Unmarked learners stay unmarked. All submitted marks are validated and saved in one transaction; repeated saves do not duplicate attendance.
- Report cards are available to administrators, headteachers, assigned-class teachers, and families with linked learners. Reports include only dated assessment and attendance records within the selected term (inclusive). Percentages are total marks obtained / total maximum marks; present and late records are attended, and recorded excused days are included in the denominator. No missing assessments or attendance marks are fabricated. The academic report uses the recorded historical form for a progressed learner when that academic year's progression history exists. Formal examinations have an independent configured grade scale.
- The Flutter source includes term/subject forms, class register, and reporting; print/export is provided by the responsive web client.

## Formal examinations and results

- Admin/headteacher create a formal examination for a term and form, select active subject papers and specify maximum marks. The roster is captured from active learners at creation.
- Teachers enter scores or explicit absences for their assigned forms. Zero is a valid scored mark; unmarked and absent are different. Marks are saved atomically, and submission is blocked until every learner and paper has a score or absence.
- A headteacher or administrator reviews submitted results, publishes them, or returns them for correction. Families can see only published results for their linked learners. A withdrawal hides results until re-approved. Previously viewed or printed results cannot be recalled. Drafts can be deleted, including their marks.
- Subject percentages and grades use each paper's maximum. The overall percentage is total earned marks / total available marks, only for fully scored learners. The class mean includes only fully scored learners; absences are not assumed to be zero. Grades use inclusive percentage thresholds, based on the displayed percentage rounded to two decimals. The scale freezes at submission and remains fixed through publication. Configure the real school scale before use. Demo bands and examinations are illustrative, fictional data, not MANEB or actual school policy. Production starts without a configured exam grading scale.
- Formal examinations remain separate from existing continuous assessment records and reports. The formal results view supports print / PDF in the responsive web client; Flutter has source for the same workflows but native compilation is unverified.
- Session creation captures historical learner names/admission numbers and class/subject labels. Workflow actions are audited; complete revision snapshots of withdrawn results and formal production retention policy remain future work.

## Weekly teaching timetable

The responsive web master timetable opens to the current teaching weekday (Malawi time; Monday on weekends), with Form 1–4 across the top and defined period/time rows down the left. The compact layout fits all four form columns on phones without horizontal scrolling. MON–FRI and WEEK buttons switch between daily and full-week views. Existing lesson times remain unchanged; unmatched ranges appear as custom time rows. Break and lunch rows are shaded. The form headers and both left-hand axes remain pinned while scrolling. The Options drawer contains form and teacher filters, lesson search, weekly/single-day views, period configuration and print/PDF. Authorized users can select a free cell to prefill the form, day and time, or select an existing lesson to edit it. Filtering preserves the period structure and access remains role-scoped. The Flutter source also uses the master form-column orientation; native compilation remains unverified. The demo includes 140 complete, clash-checked weekly lessons (35 per form) covering 12 sample subjects and fictional specialist teachers. Shared science and computer labs and agricultural practical lessons are scheduled without overlaps. Subject codes (Mat, Eng, Agr, etc.) appear in the timetable while full names remain in the subject catalogue and editor. The seed is illustrative, not the school's official curriculum; the one-time demo upgrade replaces only the exact untouched original 15-lesson seed and standard period template. User-edited and production schedules are preserved.

## School finance (MWK)

- Open **School finance** in the Admin or Bursar portal. Create an individual term invoice or issue the same amount to every active learner in a form. Bulk billing skips existing term invoices. A newly issued invoice starts with zero paid. The original invoice and cumulative payment fields remain available to the existing dashboard and legacy fee-read API.
- Set up to 24 distinct instalment due dates, with amounts that sum exactly to the invoice. Payment credits allocate to the earliest due date first; arrears mean an unpaid amount with a due date strictly before today (Malawi time). Outstanding includes amounts not yet due. Schedules can be changed and those actions are audited; the system does not retain a complete previous-plan snapshot. Original billing details are locked after payment history or a plan exists. Individual unpaid invoices without financial history can be corrected or deleted.
- Record actual received amounts against an outstanding invoice; cash, bank transfer, mobile money, cheque, and other methods are supported as **recorded methods**, not payment integrations. Bank, mobile money and cheque require a reference. Overpayments, duplicate non-cash references and conflicting retry keys are rejected. Transaction amounts use integer MWK hundredths. The application creates unique receipt and expense voucher numbers within a database, captures the learner/form/term and balance at posting, and supports printing or saving to PDF through the web browser.
- Existing paid totals are migrated exactly once as undated opening credits. No historical receipt numbers or payment dates are invented, so these credits count toward fee balances but not date-filtered cash collections. All new receipts are posted individually; a void with a required reason preserves the original record and reverses its amount. The void is a bookkeeping correction, not an actual refund or transfer. Expenditure is handled the same way, with category, payee, description and voucher.
- Financial reports include date-filtered cash postings and voids, category totals, net cash movement, current balances by form/term, and a current arrears register. Cash report dates refer to transaction and void dates, while balances are explicitly as of today, not historical balance snapshots. Net cash movement is neither a bank balance nor profit. Reports support print/PDF and transaction CSV from the web interface.
- Admin/bursar can post and void; headteacher can read school-wide finance reports but cannot change finance records. Families see their own linked learners' invoices, instalments and receipts, but never the school expense ledger or school-wide reports. Teachers have no finance access. Posted financial entries cannot be edited or deleted through the legacy API.
- The Flutter source includes fee billing, instalment editing, payment and expenditure posting, voids, linked receipt history and reports. Native builds remain unverified; web print/PDF and CSV are provided by the responsive web client. No real school data is seeded or collected. Use private credentials and persistent storage before production use.

## Deployment and data safety
The hosted preview remains **demo-only on the free Render plan**. Six synthetic portal accounts retain password tayob. The portal offers account requests for teachers, students and parents/guardians. Requests remain Pending approval in User accounts; an administrator must verify the requester, select Active, and assign classes or learners before sign-in. Administrator, headteacher and bursar accounts are administrator-created only. The demo is for fictional account requests only. New or reset passwords require eight characters; no symbols, uppercase letters or numbers are compulsory, and obvious common passwords are blocked. Production must never use shared demo accounts. Login attempts are throttled, password changes revoke sessions, and administrative actions and successful sign-ins are audited.

The production configuration accepts a dedicated PostgreSQL URL via SMS_DATABASE_URL or DATABASE_URL; it never silently falls back if a configured database is unavailable. To initialize an empty production database set SMS_DEMO_MODE=0 and SMS_ADMIN_PASSWORD to a unique non-default password. The production web startup refuses local SQLite unless explicitly enabled for an independently durable local installation. A demo database cannot be converted into a real school database by changing the flag. See [Production activation and recovery](docs/PRODUCTION_READINESS.md).

Administrative web workspaces include School settings (academic year and term activation, promotion/retention/graduation, lesson period templates, form/term fee defaults, shortcuts to subjects and exam grading), Audit history (administrator-only read-only filters), and Backups & recovery (manual encrypted download, scheduled backup status). The progression action requires explicit learner decisions, validates capacity and preserves historical academic form and invoice labels. Fee templates never create an invoice by themselves. Lesson periods are optional choices when creating or editing lessons. Scheduled encrypted copies run daily while the process is active when a separate durable destination and backup key are supplied. Recover only into an empty database; restore has no live destructive HTTP endpoint.

This remains a development preview, not a claim of production certification. Verify privacy, authorized institutional access, backup retention/offsite storage and real operational procedures before admitting student records. The finance subledger is not a general ledger, bank reconciliation system or audited financial statement.

## Architecture
backend/app/modules/catalog.py defines each module's schema independently, and the common route layer exposes consistent CRUD APIs. The browser and Flutter clients consume the same metadata and API; new modules can be added without duplicating form validation across clients. Database initialization and audit logging are in db.py. Authentication is in auth.py.

## Deferred
Enhanced guardian/student portals, subject-specific teacher assignments, messaging, password recovery, multi-school tenancy, learning materials, payroll, general ledger, bank reconciliation, arbitrary mid-year transfers/history beyond recorded progression, subject-specific grading scales, offline synchronization, and live production hosting.

## Validation
Run `python -m unittest discover -s tests -p "smoke.py" -v` from backend. Run `python -m unittest discover -s tests -p "roles.py" -v`, `python -m unittest discover -s tests -p "demo_credentials.py" -v`, and `python -m unittest discover -s tests -p "academic.py" -v`. Run `python -m unittest discover -s tests -p "school_brand.py" -v` and `python -m unittest discover -s tests -p "examinations.py" -v`. Run `python -m unittest discover -s tests -p "finance.py" -v` for the finance suite. Run `python -m unittest discover -s tests -p "timetable.py" -v` for timetable CRUD and role scope, and `node --test tests/timetable-view.cjs` for the weekly layout model and safe rendering. Run the new operations and recovery suite with `python -m unittest discover -s tests -p "operations.py" -v`. The Node startup regression also passed. The timetable browser workflow is in `backend/tests/timetable-browser-smoke.cjs` and is intended only for a disposable local database. JavaScript syntax was checked. A Playwright workflow is supplied in backend/tests/browser-smoke.cjs; visual testing could not run because a functioning Chromium binary was not installed in this environment. Run it only against a disposable demo database with the web app on port 8000; it creates, edits and deletes a fictional test student.

The startup scripts are start.bat (Windows) and start.sh (Linux/macOS). Dockerfile is supplied for containerization; Docker build has not been verified here.

## Hosted preview (Render)
Configure one Python web service on the free plan; root directory `backend`, build command `pip install -r requirements.txt`, start command `python -m uvicorn app.main:app --host 0.0.0.0 --port $PORT`, health-check path `/api/health`, and environment variable `SMS_DEMO_MODE=1`. The hosted preview uses a local SQLite database that can reset on free-plan sleep, restart or redeploy. PostgreSQL activation is prepared but no paid or expiring database is provisioned. Manual encrypted recovery downloads are available; automatic offsite backup configuration is not active on the free preview. Do not enter real school information until a persistent database, private accounts and the production-readiness controls are in place.

### Admission application
The school portal links to a responsive application form with learner, academic and guardian details, consent and a printable reference. While the hosted app remains in demo mode, the public form is a fictional-data-only preview: test submissions stay in the browser and never create records. In an explicitly enabled production deployment, submission creates an audited Pending application in School services → Admissions applications. Management reviews the request and separately enrolls approved applicants. Existing admissions and older recovery files remain compatible.
