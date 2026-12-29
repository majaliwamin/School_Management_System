# Abubaker Tayob Girls Islamic Education Center — School Management System
Independent Phase 3 application (v0.3.1), configured for the girls' school in Salima, Malawi. Python / FastAPI backend, SQLite data store, responsive JavaScript web interface, and Flutter/Dart client source for Android, iOS, web and desktop.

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
- Students, classes, personnel, attendance, school fees, assessments and timetable: list, search, create, edit and delete.
- Academic terms, active subject catalogue, class-wide attendance marking and scoped term reports (print / save PDF in the web client).
- Shared API catalog, foreign keys, unique constraints, assessment and payment validation, timetable clash checks.
- Six roles with server-side read/write and record-level scope enforcement, account management, class and learner assignments, password changes, salted PBKDF2 hashing, expiring revocable sessions, and audit log. See docs/ROLE_PERMISSIONS.md.
- Fictional female learner and staff names, three demonstration learners in each of Forms 1–4, and MWK currency. All names and school operational data are synthetic; no actual learners or employees were sourced.
- School identification uses the owner-supplied name and location. No crest or logo is displayed until the school provides its authentic artwork.

## Academic workflows
- Admins and headteachers configure non-overlapping academic terms and activate or archive subjects. Existing subject names in results and timetables are migrated into the catalogue automatically. Subjects in use cannot be deleted or renamed; archived subjects remain in historical records.
- Teachers can mark active learners in their assigned classes using Class register. Admins and headteachers can mark all classes. Unmarked learners stay unmarked. All submitted marks are validated and saved in one transaction; repeated saves do not duplicate attendance.
- Report cards are available to administrators, headteachers, assigned-class teachers, and families with linked learners. Reports include only dated assessment and attendance records within the selected term (inclusive). Percentages are total marks obtained / total maximum marks; present and late records are attended, and recorded excused days are included in the denominator. No missing assessments or attendance marks are fabricated. No grading scale or historical class promotion model is configured yet; the class displayed is the learner's current class.
- The Flutter source includes term/subject forms, class register, and reporting; print/export is provided by the responsive web client.

## Deployment and data safety
This is a single-school, multi-role development version, not production-ready. For any deployment with real records, start with an empty database and set SMS_DEMO_MODE=0, SMS_ADMIN_PASSWORD to a unique strong secret and SMS_DB_PATH to the persistent database location. Use TLS, backups/restore testing, rate limiting, retention policies, strong identity verification and privacy review before actual school use. A demo database cannot be started with SMS_DEMO_MODE=0; create a separate production database. Changing SMS_ADMIN_PASSWORD does not rotate credentials in an existing database. The current fee module tracks cumulative payment totals; it is not an accounting ledger.

## Architecture
backend/app/modules/catalog.py defines each module's schema independently, and the common route layer exposes consistent CRUD APIs. The browser and Flutter clients consume the same metadata and API; new modules can be added without duplicating form validation across clients. Database initialization and audit logging are in db.py. Authentication is in auth.py.

## Deferred
Enhanced guardian/student portals, subject-specific teacher assignments, messaging, password recovery, multi-school tenancy, learning materials, payroll, full payment ledger and receipts, historical class transfers, subject-specific grading scales, offline synchronization, and production hosting.

## Validation
Run `python -m unittest discover -s tests -p "smoke.py" -v` from backend. Run `python -m unittest discover -s tests -p "roles.py" -v`, `python -m unittest discover -s tests -p "demo_credentials.py" -v`, and `python -m unittest discover -s tests -p "academic.py" -v`. All 20 integration tests passed for Phase 3. JavaScript syntax was checked. A Playwright workflow is supplied in backend/tests/browser-smoke.cjs; visual testing could not run because a functioning Chromium binary was not installed in this environment. Run it only against a disposable demo database with the web app on port 8000; it creates, edits and deletes a fictional test student.

The startup scripts are start.bat (Windows) and start.sh (Linux/macOS). Dockerfile is supplied for containerization; Docker build has not been verified here.

## Hosted preview (Render)
Configure one Python web service on the free plan; root directory `backend`, build command `pip install -r requirements.txt`, start command `python -m uvicorn app.main:app --host 0.0.0.0 --port $PORT`, health-check path `/api/health`, and environment variable `SMS_DEMO_MODE=1`. The hosted preview uses a local SQLite database that can reset on free-plan sleep, restart or redeploy. Do not enter real school information until a persistent database, private accounts and the production-readiness controls are in place.
