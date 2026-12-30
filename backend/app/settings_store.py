"""Academic calendar, configuration and immutable progression history."""
from datetime import date

# Illustrative timetable only. Administrators can replace every time and name.
DEMO_PERIODS = (
    ("Period 1", "08:00", "08:45"), ("Period 2", "09:00", "09:45"),
    ("Period 3", "10:00", "10:45"), ("Break", "10:45", "11:00"),
    ("Period 4", "11:00", "11:45"), ("Period 5", "11:45", "12:30"),
    ("Lunch", "12:30", "13:30"), ("Period 6", "13:30", "14:15"),
    ("Period 7", "14:15", "15:00"),
)

def init_demo_periods(con):
    # Never replace administrator-configured periods, or re-seed after removal.
    if con.execute("SELECT 1 FROM app_meta WHERE key='demo_period_schedule_v1'").fetchone():return
    if not con.execute("SELECT 1 FROM school_periods LIMIT 1").fetchone() and not con.execute("SELECT 1 FROM audit_log WHERE module='lesson_periods' AND action='configure' LIMIT 1").fetchone():
        con.executemany("INSERT INTO school_periods(name,start_time,end_time) VALUES(?,?,?)", DEMO_PERIODS)
    con.execute("INSERT INTO app_meta(key,value) VALUES(?,?)", ("demo_period_schedule_v1","yes"))

def init_settings(con,bootstrap=True):
    schema="""
    CREATE TABLE IF NOT EXISTS school_years(
        id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE,
        start_date TEXT NOT NULL, end_date TEXT NOT NULL, configured INTEGER NOT NULL DEFAULT 1);
    CREATE TABLE IF NOT EXISTS school_settings(key TEXT PRIMARY KEY,value TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS school_periods(
        id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE, start_time TEXT NOT NULL, end_time TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS school_fee_templates(
        id INTEGER PRIMARY KEY, class_id INTEGER NOT NULL REFERENCES classes(id) ON DELETE CASCADE,
        term_id INTEGER NOT NULL REFERENCES terms(id) ON DELETE CASCADE,
        amount_minor INTEGER NOT NULL CHECK(amount_minor>0), due_date TEXT NOT NULL, UNIQUE(class_id,term_id));
    CREATE TABLE IF NOT EXISTS promotions(
        id INTEGER PRIMARY KEY, student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE RESTRICT,
        source_year_id INTEGER NOT NULL REFERENCES school_years(id) ON DELETE RESTRICT,
        target_year_id INTEGER NOT NULL REFERENCES school_years(id) ON DELETE RESTRICT,
        from_class_id INTEGER NOT NULL REFERENCES classes(id) ON DELETE RESTRICT,
        to_class_id INTEGER REFERENCES classes(id) ON DELETE RESTRICT,
        from_form TEXT NOT NULL, to_form TEXT, decision TEXT NOT NULL,
        actor TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        UNIQUE(student_id,source_year_id), UNIQUE(student_id,target_year_id));
    CREATE TABLE IF NOT EXISTS fee_form_history(
        fee_id INTEGER PRIMARY KEY REFERENCES fees(id) ON DELETE CASCADE, form TEXT NOT NULL);
    """
    for sql in schema.split(';'):
        if sql.strip(): con.execute(sql)
    con.execute('CREATE INDEX IF NOT EXISTS audit_log_module_id ON audit_log(module,id)')
    con.execute('CREATE INDEX IF NOT EXISTS promotions_student ON promotions(student_id)')
    if not bootstrap:return
    sync_years(con)
    if not con.execute("SELECT 1 FROM school_settings WHERE key='active_term_id'").fetchone():
        now=date.today().isoformat()
        term=con.execute('SELECT id,academic_year FROM terms WHERE start_date<=? AND end_date>=? ORDER BY start_date DESC LIMIT 1',(now,now)).fetchone()
        if term:
            set_setting(con,'active_term_id',term['id'])
            yr=con.execute('SELECT id FROM school_years WHERE name=?',(term['academic_year'],)).fetchone()
            if yr:set_setting(con,'active_year_id',yr['id'])

def sync_years(con):
    for r in con.execute('SELECT academic_year,MIN(start_date) start_date,MAX(end_date) end_date FROM terms GROUP BY academic_year').fetchall():
        existing=con.execute('SELECT * FROM school_years WHERE name=?',(r['academic_year'],)).fetchone()
        if not existing:
            con.execute('INSERT INTO school_years(name,start_date,end_date,configured) VALUES(?,?,?,0)',
                (r['academic_year'],r['start_date'],r['end_date']))
        elif not existing['configured']:
            con.execute('UPDATE school_years SET start_date=?,end_date=? WHERE id=?',(min(existing['start_date'],r['start_date']),max(existing['end_date'],r['end_date']),existing['id']))

def set_setting(con,key,value):
    con.execute('INSERT INTO school_settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value',(key,str(value)))

def current_calendar(con):
    values={r['key']:r['value'] for r in con.execute('SELECT * FROM school_settings')}
    yr=con.execute('SELECT * FROM school_years WHERE id=?',(int(values.get('active_year_id','0')),)).fetchone()
    term=con.execute('SELECT * FROM terms WHERE id=?',(int(values.get('active_term_id','0')),)).fetchone()
    return {'active_year':dict(yr) if yr else None,'active_term':dict(term) if term else None}

def historical_form(con,student_id,year):
    row=con.execute('''SELECT p.from_form FROM promotions p JOIN school_years y ON y.id=p.source_year_id
                      WHERE p.student_id=? AND y.name=?''',(student_id,year)).fetchone()
    if row:return row[0]
    row=con.execute('''SELECT p.to_form FROM promotions p JOIN school_years y ON y.id=p.target_year_id
                      WHERE p.student_id=? AND y.name=?''',(student_id,year)).fetchone()
    return row[0] if row else None
