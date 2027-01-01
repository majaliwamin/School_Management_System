import os, sqlite3, secrets, hashlib, hmac
from datetime import date, timedelta
from pathlib import Path
from .modules.catalog import MODULES
from .school import SCHOOL_FORMS, DEMO_LEARNERS, DEMO_STAFF
from .modules.exam_store import init_examinations
from .modules.finance_store import init_finance
from .storage import connect_storage
from .security import password_error
from .settings_store import init_settings, init_demo_periods
from .modules.demo_timetable import init_demo_timetable

DEMO_PASSWORD='tayob'
DEMO_ROLES=('admin','headteacher','teacher','bursar','student','parent')
DB = Path(os.environ.get('SMS_DB_PATH', Path(__file__).resolve().parents[1]/'data'/'school.sqlite3'))
def connect():
    return connect_storage(DB)

def password_hash(password, salt=None):
    salt=salt or secrets.token_hex(16)
    return salt + ':' + hashlib.pbkdf2_hmac('sha256',password.encode(),bytes.fromhex(salt),600_000).hex()

def init_db(schema_only=False):
    with connect() as con:
        con.execute('BEGIN IMMEDIATE')
        con.execute('CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL, password_hash TEXT NOT NULL, role TEXT NOT NULL)')
        if 'active' not in {r['name'] for r in con.execute('PRAGMA table_info(users)')}:
            con.execute('ALTER TABLE users ADD COLUMN active INTEGER NOT NULL DEFAULT 1 CHECK(active IN (0,1))')
        con.execute('CREATE TABLE IF NOT EXISTS sessions(token_hash TEXT PRIMARY KEY,user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE, expires INTEGER NOT NULL)')
        con.execute('CREATE TABLE IF NOT EXISTS audit_log(id INTEGER PRIMARY KEY, actor TEXT NOT NULL, action TEXT NOT NULL, module TEXT NOT NULL, record_id INTEGER NOT NULL, created_at TEXT DEFAULT CURRENT_TIMESTAMP)')
        con.execute('CREATE TABLE IF NOT EXISTS app_meta(key TEXT PRIMARY KEY, value TEXT NOT NULL)')
        for m in MODULES:
            cols=['id INTEGER PRIMARY KEY','created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP']
            for f in m.fields:
                typ={'integer':'INTEGER','relation':'INTEGER','number':'REAL'}.get(f['kind'],'TEXT')
                spec=f"{f['key']} {typ}" + (' NOT NULL' if f['required'] else '')
                if f['relation']: spec+=f" REFERENCES {f['relation']}(id) ON DELETE RESTRICT"
                cols.append(spec)
            if m.unique: cols.append('UNIQUE ('+', '.join(m.unique)+')')
            con.execute('CREATE TABLE IF NOT EXISTS '+m.slug+' ('+', '.join(cols)+')')
        # Preserve existing applications and older recovery files when expanding the form.
        admission_columns={r['name'] for r in con.execute('PRAGMA table_info(admissions)')}
        for name in ('date_of_birth','academic_year','previous_school','guardian_relationship','guardian_email','district'):
            if name not in admission_columns:
                con.execute(f'ALTER TABLE admissions ADD COLUMN {name} TEXT')
        con.execute('CREATE TABLE IF NOT EXISTS user_class_links(user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,class_id INTEGER NOT NULL REFERENCES classes(id) ON DELETE RESTRICT, PRIMARY KEY(user_id,class_id))')
        con.execute('CREATE TABLE IF NOT EXISTS user_student_links(user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE RESTRICT, PRIMARY KEY(user_id,student_id))')
        con.execute('CREATE TABLE IF NOT EXISTS login_attempts(attempt_key TEXT PRIMARY KEY, failures INTEGER NOT NULL, until_at INTEGER NOT NULL)')
        con.execute('CREATE TABLE IF NOT EXISTS recovery_codes(user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,code_hash TEXT NOT NULL UNIQUE,expires INTEGER NOT NULL)')
        con.execute("CREATE TABLE IF NOT EXISTS notification_dispatches(draft_id INTEGER PRIMARY KEY REFERENCES notification_queue(id) ON DELETE RESTRICT,state TEXT NOT NULL,provider_status TEXT NOT NULL,provider_sid TEXT,created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)")
        if schema_only:
            init_examinations(con,False)
            init_finance(con,migrate=False)
            init_settings(con,bootstrap=False)
            return
        existing=con.execute('SELECT 1 FROM users LIMIT 1').fetchone()
        demo=os.environ.get('SMS_DEMO_MODE','1')=='1'
        if not demo and con.execute("SELECT 1 FROM app_meta WHERE key IN ('seeded','role_demo_seeded')").fetchone():
            raise RuntimeError('Demo database cannot be used in production mode. Use a new persistent database.')
        if not existing:
            password=os.environ.get('SMS_ADMIN_PASSWORD')
            if not password and not demo: raise RuntimeError('Set SMS_ADMIN_PASSWORD before production startup.')
            if not demo and (error:=password_error(password,'admin')): raise RuntimeError(error)
            con.execute('INSERT INTO users(username,password_hash,role) VALUES(?,?,?)',('admin',password_hash(password or DEMO_PASSWORD),'admin'))
        if demo and not con.execute("SELECT 1 FROM app_meta WHERE key='seeded'").fetchone():
            if not con.execute('SELECT 1 FROM students LIMIT 1').fetchone(): seed(con)
            con.execute("INSERT INTO app_meta VALUES('seeded','yes')")
        if demo and not con.execute("SELECT 1 FROM app_meta WHERE key='role_demo_seeded'").fetchone():
            seed_demo_roles(con)
            con.execute("INSERT INTO app_meta VALUES('role_demo_seeded','yes')")
        if demo and not con.execute("SELECT 1 FROM app_meta WHERE key='demo_simple_password_v1'").fetchone():
            # Upgrade only the original demo credentials, never custom passwords or production accounts.
            for role in (DEMO_ROLES if existing else ()):
                if role=='admin' and os.environ.get('SMS_ADMIN_PASSWORD'): continue
                row=con.execute('SELECT id,password_hash FROM users WHERE username=? AND role=?',(role,role)).fetchone()
                if row and hmac.compare_digest(password_hash('SchoolDemo!2026',row['password_hash'].split(':')[0]),row['password_hash']):
                    con.execute('UPDATE users SET password_hash=? WHERE id=?',(password_hash(DEMO_PASSWORD),row['id']))
                    con.execute('DELETE FROM sessions WHERE user_id=?',(row['id'],))
            con.execute("INSERT INTO app_meta VALUES('demo_simple_password_v1','yes')")
        # Upgrade legacy subject labels without modifying historical results or lessons.
        if not con.execute("SELECT 1 FROM app_meta WHERE key='academic_catalog_v1'").fetchone():
            con.execute("INSERT OR IGNORE INTO subjects(name,status) SELECT subject,'Active' FROM exams UNION SELECT subject,'Active' FROM timetable")
            if demo and not con.execute('SELECT 1 FROM terms LIMIT 1').fetchone():
                now=date.today()
                con.execute('INSERT INTO terms(name,academic_year,start_date,end_date) VALUES(?,?,?,?)',
                            ('Demo term',str(now.year),(now-timedelta(days=60)).isoformat(),(now+timedelta(days=30)).isoformat()))
            con.execute("INSERT INTO app_meta VALUES('academic_catalog_v1','yes')")
        if demo and not con.execute("SELECT 1 FROM app_meta WHERE key='tayob_demo_brand_v1'").fetchone():
            migrate_demo_school(con)
            con.execute("INSERT INTO app_meta VALUES('tayob_demo_brand_v1','yes')")
        init_examinations(con, demo)
        init_finance(con)
        init_settings(con)
        if demo:
            init_demo_periods(con)
            init_demo_timetable(con)



def migrate_demo_school(con):
    # Only change untouched records from the previous fictional seed. Keep IDs,
    # attendance, marks, accounts, class links, and user-authored changes intact.
    legacy = (
        ('Tadala','Banda','Female'), ('Chikondi','Phiri','Male'),
        ('Memory','Zulu','Female'), ('Thoko','Mbewe','Female'),
        ('Praise','Chirwa','Male'), ('Blessings','Kumwenda','Male'),
        ('Ruth','Mwale','Female'), ('Daniel','Tembo','Male'),
        ('Loveness','Kachale','Female'), ('Faith','Manda','Female'),
        ('Peter','Jere','Male'), ('Hope','Gondwe','Male'),
    )
    for i, ((first,last,gender),(new_first,new_last)) in enumerate(zip(legacy, DEMO_LEARNERS),1):
        con.execute('UPDATE students SET first_name=?,last_name=?,gender=? WHERE admission_no=? AND first_name=? AND last_name=? AND gender=?',
                    (new_first,new_last,'Female',f'SMS-26-{i:03}',first,last,gender))
    for name in SCHOOL_FORMS:
        if not con.execute('SELECT 1 FROM classes WHERE name=?',(name,)).fetchone():
            con.execute("UPDATE classes SET name=? WHERE name=? AND level='Secondary'",(name,name+'A'))
    old_staff=('Grace Banda','Daniel Phiri','Martha Zulu','Eliya Mbewe','Ruth Chirwa')
    for old,(staff_no,new,_,_) in zip(old_staff,DEMO_STAFF):
        con.execute('UPDATE staff SET name=? WHERE staff_no=? AND name=?',(new,staff_no,old))


def seed_demo_roles(con):
    for role in ('headteacher','teacher','bursar','student','parent'):
        cur=con.execute('INSERT OR IGNORE INTO users(username,password_hash,role) VALUES(?,?,?)',(role,password_hash(DEMO_PASSWORD),role))
        if cur.rowcount:
            uid=cur.lastrowid
            if role=='teacher':
                for row in con.execute('SELECT id FROM classes ORDER BY id LIMIT 2'):
                    con.execute('INSERT INTO user_class_links VALUES(?,?)',(uid,row['id']))
            if role in ('student','parent'):
                for row in con.execute('SELECT id FROM students ORDER BY id LIMIT ?',(1 if role=='student' else 2,)):
                    con.execute('INSERT INTO user_student_links VALUES(?,?)',(uid,row['id']))


def seed(con):
    today=date.today()
    con.executemany('INSERT INTO classes(name,level,room,capacity) VALUES(?,?,?,?)',[
        (name,'Secondary',room,capacity) for name,room,capacity in
        zip(SCHOOL_FORMS,('Block A · 01','Block A · 02','Block B · 01','Block B · 02'),(45,45,40,40))])
    con.executemany('INSERT INTO staff(staff_no,name,role,department,email,status) VALUES(?,?,?,?,?,?)',[
        (*row,'','Active') for row in DEMO_STAFF])
    for i,(first,last) in enumerate(DEMO_LEARNERS,1):
        con.execute('INSERT INTO students(admission_no,first_name,last_name,class_id,gender,guardian,phone,status) VALUES (?,?,?,?,?,?,?,?)',(f'SMS-26-{i:03}',first,last,(i-1)%4+1,'Female','','','Active'))
        con.execute('INSERT INTO fees(student_id,term,amount_due,amount_paid,due_date) VALUES(?,?,?,?,?)',(i,'2026 · Term 3',75000,75000 if i%3==0 else (40000 if i%3==1 else 0),(today+timedelta(days=14)).isoformat()))
        con.execute('INSERT INTO exams(student_id,subject,assessment,score,max_score,date) VALUES(?,?,?,?,?,?)',(i,'Mathematics','End of term',55+i*3,100,today.isoformat()))
        for d in range(7):
            day=today-timedelta(days=d)
            if day.weekday()<5:
                status='Absent' if (i+d)%11==0 else ('Late' if (i+d)%13==0 else 'Present')
                con.execute('INSERT INTO attendance(student_id,date,status,note) VALUES(?,?,?,?)',(i,day.isoformat(),status,''))
    for day in ['Monday','Tuesday','Wednesday','Thursday','Friday']:
        for c,sub,teacher,start,end,room in [(1,'Mathematics',3,'08:00','08:45','A01'),(2,'Biology',2,'09:00','09:45','Lab'),(3,'English',4,'10:00','10:45','B01')]:
            con.execute('INSERT INTO timetable(class_id,subject,teacher_id,day,start_time,end_time,room) VALUES(?,?,?,?,?,?,?)',(c,sub,teacher,day,start,end,room))
