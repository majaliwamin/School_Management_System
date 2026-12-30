"""Fictional weekly timetable for the demo school, never official school records.

The one-time upgrade replaces only the exact original 15-row demo schedule.
Custom lessons, period settings, catalogue entries and production databases
are deliberately not overwritten.
"""
import re
from collections import Counter
from itertools import combinations

from ..school import SCHOOL_FORMS
from ..settings_store import DEMO_PERIODS

DAYS = ('Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday')
SUBJECTS = (
    ('Mathematics', 'Mat', 'ST-003'),
    ('English', 'Eng', 'ST-004'),
    ('Chichewa', 'Chi', 'ST-006'),
    ('Biology', 'Bio', 'ST-002'),
    ('Physics', 'Phy', 'ST-007'),
    ('Chemistry', 'Chem', 'ST-008'),
    ('Agriculture', 'Agr', 'ST-009'),
    ('Geography', 'Geo', 'ST-010'),
    ('History', 'Hist', 'ST-011'),
    ('Islamic Studies', 'Isl', 'ST-012'),
    ('Life Skills', 'LS', 'ST-013'),
    ('Computer Studies', 'Comp', 'ST-014'),
)
# Invented female teachers, not a representation of the real school's employees.
ADDITIONAL_STAFF = (
    ('ST-006', 'Asma Mhone', 'Teacher', 'Chichewa'),
    ('ST-007', 'Maryam Gondwe', 'Teacher', 'Physics'),
    ('ST-008', 'Amina Tembo', 'Teacher', 'Chemistry'),
    ('ST-009', 'Fatima Mwale', 'Teacher', 'Agriculture'),
    ('ST-010', 'Zainab Kachale', 'Teacher', 'Geography'),
    ('ST-011', 'Khadija Manda', 'Teacher', 'History'),
    ('ST-012', 'Safiya Jere', 'Teacher', 'Islamic Studies'),
    ('ST-013', 'Halima Banda', 'Teacher', 'Life Skills'),
    ('ST-014', 'Sumayya Phiri', 'Teacher', 'Computer Studies'),
)
# Seven distinct subjects per form-day. Rotate each daily sequence across
# forms, varying the starting period each day, so teachers never overlap.
DAILY_SUBJECTS = (
    ('Mat', 'Eng', 'Chi', 'Bio', 'Phy', 'Agr', 'Isl'),
    ('Eng', 'Chem', 'Geo', 'Mat', 'Hist', 'Chi', 'Comp'),
    ('Bio', 'Isl', 'Mat', 'Eng', 'Agr', 'Phy', 'Chem'),
    ('Chi', 'Mat', 'Agr', 'Geo', 'Eng', 'LS', 'Hist'),
    ('Geo', 'Phy', 'Eng', 'Chem', 'Isl', 'Mat', 'Bio'),
)
# Share a single science lab across departments, with a different subject's
# practical day for each science. Other lessons take place in form classrooms.
PRACTICAL_ROOMS = {
    ('Monday','Bio'): 'Science Lab',
    ('Tuesday','Chem'): 'Science Lab',
    ('Wednesday','Phy'): 'Science Lab',
    ('Thursday','Agr'): 'Agriculture Plot',
    ('Tuesday','Comp'): 'Computer Lab',
}
WEEKLY_LOAD = Counter({'Mat':5,'Eng':5,'Chi':3,'Bio':3,'Phy':3,'Chem':3,'Agr':3,
                       'Geo':3,'Hist':2,'Isl':3,'LS':1,'Comp':1})
MARKER = 'demo_full_timetable_v1'
COLUMNS = ('class_id', 'subject', 'teacher_id', 'day', 'start_time', 'end_time', 'room')
TEACHING_PERIODS = tuple((start,end) for name,start,end in DEMO_PERIODS if name.startswith('Period '))


def normalized_room(room):
    value=' '.join((room or '').strip().casefold().split())
    block=re.fullmatch(r'(?:block\s+)?([a-z])\s*[·.\-]?\s*(\d+)',value)
    return block[1]+str(int(block[2])) if block else value


def build_schedule(classes, teachers):
    """Return complete records using actual database IDs, not assumed IDs."""
    subjects={code:(name,staff_no) for name,code,staff_no in SUBJECTS}
    rows=[]
    for day_index,day in enumerate(DAYS):
        sequence=DAILY_SUBJECTS[day_index]
        for form_index,form in enumerate(SCHOOL_FORMS):
            klass=classes[form]
            offset=(form_index*2+day_index)%7
            for period_index,(start,end) in enumerate(TEACHING_PERIODS):
                code=sequence[(period_index+offset)%7]
                name,staff_no=subjects[code]
                rows.append(dict(zip(COLUMNS,(klass['id'],name,teachers[staff_no],day,start,end,
                                                 PRACTICAL_ROOMS.get((day,code),klass['room'])))))
    validate_schedule(rows,classes)
    return rows


def validate_schedule(rows,classes):
    """Fail atomically if any generated lesson, teaching period or resource conflicts."""
    ids={c['id'] for c in classes.values()}
    expected={(cid,day,start,end) for cid in ids for day in DAYS for start,end in TEACHING_PERIODS}
    actual={(r['class_id'],r['day'],r['start_time'],r['end_time']) for r in rows}
    if len(rows)!=140 or actual!=expected or len(actual)!=len(rows):
        raise ValueError('Incomplete or duplicated demo timetable')
    codes={name:code for name,code,_ in SUBJECTS}
    for cid in ids:
        if Counter(codes[r['subject']] for r in rows if r['class_id']==cid)!=WEEKLY_LOAD:
            raise ValueError('Invalid weekly subject allocation')
    for a,b in combinations(rows,2):
        if a['day']!=b['day'] or a['end_time']<=b['start_time'] or b['end_time']<=a['start_time']:
            continue
        if (a['class_id']==b['class_id'] or a['teacher_id']==b['teacher_id'] or
            normalized_room(a['room'])==normalized_room(b['room'])):
            raise ValueError('Demo timetable resource clash')


def init_demo_timetable(con):
    if con.execute('SELECT 1 FROM app_meta WHERE key=?',(MARKER,)).fetchone():
        return
    def finish(status):
        con.execute('INSERT INTO app_meta(key,value) VALUES(?,?)',(MARKER,status))
    # Recognize only the original untouched seed, including original periods.
    # Respect even deliberate deletion of all lessons or a user edit subsequently reverted.
    if con.execute("SELECT 1 FROM audit_log WHERE module IN ('timetable','lesson_periods') LIMIT 1").fetchone():
        return finish('skipped_custom')
    period_rows=[tuple(r) for r in con.execute('SELECT name,start_time,end_time FROM school_periods ORDER BY start_time')]
    if period_rows!=list(DEMO_PERIODS):
        return finish('skipped_custom')
    classes={r['name']:dict(r) for r in con.execute('SELECT id,name,room FROM classes') if r['name'] in SCHOOL_FORMS}
    if set(classes)!=set(SCHOOL_FORMS) or len({normalized_room(c['room']) for c in classes.values()})!=4 or any(not normalized_room(c['room']) for c in classes.values()):
        return finish('skipped_custom')
    existing_staff={r['staff_no']:dict(r) for r in con.execute('SELECT id,staff_no,name,role,department,status FROM staff')}
    baseline=('ST-002','ST-003','ST-004')
    if any(no not in existing_staff or existing_staff[no]['role']!='Teacher' or existing_staff[no]['status']!='Active' for no in baseline):
        return finish('skipped_custom')
    old_rows={(classes[form]['id'],subject,existing_staff[staff]['id'],day,start,end,room)
              for day in DAYS for form,subject,staff,start,end,room in (
                  ('Form 1','Mathematics','ST-003','08:00','08:45','A01'),
                  ('Form 2','Biology','ST-002','09:00','09:45','Lab'),
                  ('Form 3','English','ST-004','10:00','10:45','B01'))}
    found=[tuple(r) for r in con.execute('SELECT '+','.join(COLUMNS)+' FROM timetable')]
    if len(found)!=15 or set(found)!=old_rows:
        return finish('skipped_custom')
    for no,name,role,department in ADDITIONAL_STAFF:
        if no in existing_staff:
            existing=existing_staff[no]
            if (existing['name'],existing['role'],existing['department'],existing['status'])!=(name,role,department,'Active'):
                return finish('skipped_custom')
    catalogue={r['name'].casefold():dict(r) for r in con.execute('SELECT name,code,status FROM subjects')}
    for name,_,_ in SUBJECTS:
        if name.casefold() in catalogue:
            old=catalogue[name.casefold()]
            if old['name']!=name or old['status']!='Active':
                return finish('skipped_custom')
    # All guards passed: only fill missing catalogue/staff rows and blank subject codes.
    for name,code,_ in SUBJECTS:
        if name.casefold() not in catalogue:
            con.execute("INSERT INTO subjects(name,code,status) VALUES(?,?,'Active')",(name,code))
        elif not (catalogue[name.casefold()]['code'] or '').strip():
            con.execute('UPDATE subjects SET code=? WHERE name=?',(code,name))
    for no,name,role,department in ADDITIONAL_STAFF:
        if no not in existing_staff:
            con.execute("INSERT INTO staff(staff_no,name,role,department,email,status) VALUES(?,?,?,?,?,'Active')",
                        (no,name,role,department,''))
    teachers={r['staff_no']:r['id'] for r in con.execute('SELECT id,staff_no FROM staff')}
    planned=build_schedule(classes,teachers)
    con.execute('DELETE FROM timetable')
    con.executemany('INSERT INTO timetable('+','.join(COLUMNS)+') VALUES(?,?,?,?,?,?,?)',
                    [tuple(row[k] for k in COLUMNS) for row in planned])
    finish('seeded')
