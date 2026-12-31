# Production activation and recovery

## Current deployment
The existing Render web service remains a fictional demo on the free plan. Its SQLite database can reset. No paid services, separate database or backup storage have been provisioned. Do not enter real school records into this shared demo.

## Prepare a clean production deployment
1. Arrange a dedicated persistent PostgreSQL database, not a database belonging to another application. For an external provider use its TLS-required connection string. For a same-region hosting service use its authorized private connection string. Keep credentials out of GitHub and logs.
2. Set the school's service environment variables `SMS_DATABASE_URL` (or `DATABASE_URL`), `SMS_DEMO_MODE=0`, and `SMS_ADMIN_PASSWORD`. Choose a unique easy-to-remember password (at least 8 characters, no mandatory symbol/case rules); a longer memorable passphrase is preferable for privileged accounts. Existing accounts are not changed by changing this variable. Use HTTPS.
3. Deploy, check `/api/health`, then sign in privately as admin and configure individual accounts and scope assignments. An empty database starts with only admin. Create Forms 1–4, the actual years/terms, subjects, actual school fee templates, periods and grading policy. No real data is invented. The demo seed and known demo credentials are deliberately refused when switching the same database to production.
4. Verify learner/family/teacher scope, billing and backup restore on a separate test database. Set institutional privacy and retention policy and ensure the service is not accessible through shared demo credentials.

## Recovery files
Admin → Backups & recovery → Download encrypted backup. Enter the current sign-in password and an independent recovery passphrase (8+ characters). Store the resulting .smsbackup file in a safe separate location; keep its passphrase separately. Files are authenticated-encrypted using Fernet with a fresh per-file salt and PBKDF2-HMAC-SHA256 (600,000 rounds). They contain user password hashes and financial/academic records, never active session tokens or rate-limit entries. Treat the files as sensitive. A lost passphrase cannot be recovered by the app.

For scheduled backups set both `SMS_BACKUP_DIR` to an independently durable, access-controlled backup destination and `SMS_BACKUP_KEY` to a private randomly generated recovery secret of at least 16 characters. The worker checks hourly and writes one encrypted copy per UTC date while the app is awake. A sleeping service cannot run scheduled work; use a separately operated scheduler invoking `python -m app.backups scheduled` if daily uptime-independent execution is required. Provider database backups are complementary; verify restore and retention separately. The free Render filesystem is not a durable backup destination. No automatic deletion of recovery files is performed.

### Offline restore (never overwrite a live database)
From backend, with the **new empty** target database connection configured and matching demo/production mode:
```bash
python -m app.backups restore /secure/path/school-backup.smsbackup
```
The CLI prompts for the recovery passphrase unless SMS_BACKUP_KEY is configured. The target must be empty; it rejects a populated target and mismatching demo/production modes. The restore preserves IDs, academic history and receipts, resets PostgreSQL identity sequences, and starts with no sessions. Test login and sample reports before switching any production traffic. To export an existing initialized local SQLite installation, configure its database path and mode and run:
```bash
python -m app.backups export /secure/path/school-backup.smsbackup
```
This is also the migration route from SQLite to an empty PostgreSQL database of the same mode. A new production school database must not be seeded from the demo. After installation, use a separate durable backup provider/destination; do not rely solely on the application filesystem.

## Calendar progression
Create the next academic year and its terms in School settings. Before activating its first term, preview promotion and choose which learners to advance, retain, or graduate. Verify capacity and decisions. Form 4 graduation retains the student's records and prior form. A student cannot be progressed twice from the same year. Unprocessed learners remain in their current forms if a manager explicitly confirms the term transition. Earlier forms are preserved in academic reports where progression history exists; existing formal exam rosters and payment receipts already hold their own snapshots.

## School services release (0.8.0)
The web workspace groups 17 new record modules in School services, including teacher assignments and cover, learner history, dormitory and boarding registers, leave and visitors, notices and events, learning tasks and text submissions, library copies and loans, inventory, budget lines and payroll planning. Teaching workload compares weekly timetable periods against active-term teacher allocations; performance analytics uses published examination results only. The server validates key conflicts and class/learner scopes. Encrypted exports include these tables and older exports can be restored with empty new tables.

These workflows are registers and planning tools: they do not send messages, process salaries or payments, reconcile bank statements, handle file uploads or support offline synchronization. A persistent production database, durable scheduled backup destination and institutional account-recovery process remain separate activation tasks. Test production storage and mobile/native clients before relying on them.
