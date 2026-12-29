"""Storage and deterministic demo data for formal examinations."""

import json

DEFAULT_BANDS = [
    {'label': 'A', 'minimum': 80},
    {'label': 'B', 'minimum': 70},
    {'label': 'C', 'minimum': 60},
    {'label': 'D', 'minimum': 50},
    {'label': 'E', 'minimum': 40},
    {'label': 'F', 'minimum': 0},
]


def init_examinations(con, demo):
    schema="""
    CREATE TABLE IF NOT EXISTS exam_grade_bands (
        label TEXT PRIMARY KEY, minimum REAL NOT NULL UNIQUE CHECK(minimum>=0 AND minimum<=100)
    );
    CREATE TABLE IF NOT EXISTS exam_sessions (
        id INTEGER PRIMARY KEY,
        term_id INTEGER NOT NULL REFERENCES terms(id) ON DELETE RESTRICT,
        class_id INTEGER NOT NULL REFERENCES classes(id) ON DELETE RESTRICT,
        name TEXT NOT NULL, exam_date TEXT NOT NULL,
        term_label TEXT NOT NULL, class_name TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'Draft' CHECK(status IN ('Draft','Submitted','Published')),
        grade_snapshot TEXT, published_at TEXT,
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        UNIQUE(term_id,class_id,name)
    );
    CREATE TABLE IF NOT EXISTS exam_papers (
        id INTEGER PRIMARY KEY,
        session_id INTEGER NOT NULL REFERENCES exam_sessions(id) ON DELETE CASCADE,
        subject_id INTEGER NOT NULL REFERENCES subjects(id) ON DELETE RESTRICT,
        subject TEXT NOT NULL, max_score REAL NOT NULL CHECK(max_score>0),
        UNIQUE(session_id,subject_id)
    );
    CREATE TABLE IF NOT EXISTS exam_roster (
        session_id INTEGER NOT NULL REFERENCES exam_sessions(id) ON DELETE CASCADE,
        student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE RESTRICT,
        admission_no TEXT NOT NULL, first_name TEXT NOT NULL, last_name TEXT NOT NULL,
        PRIMARY KEY(session_id,student_id)
    );
    CREATE TABLE IF NOT EXISTS exam_marks (
        paper_id INTEGER NOT NULL REFERENCES exam_papers(id) ON DELETE CASCADE,
        student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE RESTRICT,
        status TEXT NOT NULL CHECK(status IN ('Scored','Absent')),
        score REAL,
        CHECK((status='Scored' AND score IS NOT NULL AND score>=0) OR (status='Absent' AND score IS NULL)),
        PRIMARY KEY(paper_id,student_id)
    );
    """
    for sql in schema.split(";"):
        if sql.strip():
            con.execute(sql)
    if not demo or con.execute("SELECT 1 FROM app_meta WHERE key='formal_exams_demo_v1'").fetchone():
        return
    if not con.execute('SELECT 1 FROM exam_grade_bands LIMIT 1').fetchone():
        con.executemany('INSERT INTO exam_grade_bands VALUES(?,?)', [(b['label'], b['minimum']) for b in DEFAULT_BANDS])
    # No inferred real school examinations or grading policy: these are fictional.
    term=con.execute('SELECT * FROM terms ORDER BY id LIMIT 1').fetchone()
    subjects=list(con.execute("SELECT id,name FROM subjects WHERE status='Active' ORDER BY name LIMIT 3"))
    if term and subjects and not con.execute('SELECT 1 FROM exam_sessions LIMIT 1').fetchone():
        for cls in con.execute('SELECT id,name FROM classes ORDER BY id LIMIT 4').fetchall():
            roster=con.execute("SELECT id,admission_no,first_name,last_name FROM students WHERE class_id=? AND status='Active' ORDER BY id",(cls['id'],)).fetchall()
            if not roster:
                continue
            for published in ([True, False] if cls['id']==1 else [True]):
                name='Demo end-of-term examination' if published else 'Demo practice examination'
                sid=con.execute("""INSERT INTO exam_sessions(term_id,class_id,name,exam_date,term_label,class_name,status,grade_snapshot,published_at)
                  VALUES(?,?,?,?,?,?,?,?,CASE WHEN ? THEN CURRENT_TIMESTAMP ELSE NULL END)""",
                  (term['id'],cls['id'],name,term['end_date'],term['academic_year']+' · '+term['name'],cls['name'],
                   'Published' if published else 'Draft',json.dumps(DEFAULT_BANDS) if published else None,published)).lastrowid
                con.executemany('INSERT INTO exam_roster VALUES(?,?,?,?,?)',
                                [(sid,r['id'],r['admission_no'],r['first_name'],r['last_name']) for r in roster])
                for j,sub in enumerate(subjects):
                    pid=con.execute('INSERT INTO exam_papers(session_id,subject_id,subject,max_score) VALUES(?,?,?,?)',
                                    (sid,sub['id'],sub['name'],100)).lastrowid
                    if published:
                        con.executemany("INSERT INTO exam_marks VALUES(?,?,'Scored',?)",
                                        [(pid,r['id'],50+(r['id']*7+j*9)%46) for r in roster])
    con.execute("INSERT INTO app_meta VALUES('formal_exams_demo_v1','yes')")
