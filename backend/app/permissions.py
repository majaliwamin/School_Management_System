"""Server-side role and row permissions; clients never determine authorization."""
from fastapi import HTTPException

ROLES=('admin','headteacher','teacher','bursar','student','parent')
ALL={'classes','students','staff','attendance','fees','exams','timetable','terms','subjects'}
READ={
 'admin':ALL|{'accounts'}, 'headteacher':ALL,
 'teacher':{'classes','students','attendance','exams','timetable','terms','subjects'},
 'bursar':{'classes','students','fees'},
 'student':{'classes','students','attendance','fees','exams','timetable','terms','subjects'},
 'parent':{'classes','students','attendance','fees','exams','timetable','terms','subjects'},
}
WRITE={
 'admin':ALL|{'accounts'}, 'headteacher':ALL-{'fees'},
 'teacher':{'attendance','exams'}, 'bursar':{'fees'},
 'student':set(), 'parent':set(),
}
# Management records are not exposed to families or teachers; only the
# class-scoped published content is shared with them.
READ={role:set(value) for role,value in READ.items()}
WRITE={role:set(value) for role,value in WRITE.items()}
EXTENSIONS={'teacher_assignments','substitutions','learner_events','dormitories','boarding','boarding_roll','leave_register','visitors','school_events','notices','learning_tasks','library_copies','library_loans','assets'}
EXTENSIONS.update({'admissions','staff_attendance','discipline','exam_preparation','guardian_contacts','notification_queue'})
FINANCE_EXTENSIONS={'budget_lines','payroll_plans','bank_entries','payroll_disbursements'}
SHARED_CONTENT={'school_events','notices','learning_tasks'}
for role in ('admin','headteacher'):
    READ[role]|=EXTENSIONS
    WRITE[role]|=EXTENSIONS
READ['admin']|=FINANCE_EXTENSIONS
WRITE['admin']|=FINANCE_EXTENSIONS
# Headteacher has read-only school budget access, not private payroll.
READ['headteacher'].add('budget_lines')
for role in ('teacher','student','parent'):
    READ[role]|=SHARED_CONTENT|{'assignment_submissions'}
READ['admin'].add('assignment_submissions')
READ['headteacher'].add('assignment_submissions')
WRITE['student'].add('assignment_submissions')
# Bursar retains financial scope without access to staff personal records.
READ['bursar'].update({'budget_lines','terms'})
WRITE['bursar'].update({'budget_lines','bank_entries'})
READ['bursar'].add('bank_entries')

def require(user, slug, write=False):
    # Scoped staff names are necessary to resolve timetable references; no staff record details.
    allowed=(WRITE if write else READ).get(user['role'],set())
    if slug not in allowed and not (not write and slug=='staff' and user['role'] in ('teacher','student','parent')):
        raise HTTPException(403,'You do not have permission to access this module')

def scope(user, slug, alias=''):
    """Return parameterized SQL WHERE expression for the given table or alias."""
    role=user['role']; uid=user['id']; p=alias+'.' if alias else ''
    if role in ('admin','headteacher','bursar'): return '1=1',()
    if role=='teacher':
        classes='SELECT class_id FROM user_class_links WHERE user_id=?'
        args=(uid,)
        students='SELECT id FROM students WHERE class_id IN ('+classes+')'
    elif role in ('student','parent'):
        students='SELECT student_id FROM user_student_links WHERE user_id=?'
        classes='SELECT DISTINCT class_id FROM students WHERE id IN ('+students+')'
        args=(uid,)
    else: return '0=1',()
    if slug in ('terms','subjects'): return '1=1',()
    if slug in SHARED_CONTENT:
        clause=p+'class_id IN ('+classes+')'
        if slug!='learning_tasks':clause='('+clause+' OR '+p+'class_id IS NULL)'
        if slug=='notices':
            from datetime import datetime
            from zoneinfo import ZoneInfo
            return '('+clause+') AND '+p+'date<=?',(*args,datetime.now(ZoneInfo('Africa/Blantyre')).date().isoformat())
        return clause,args
    if slug=='classes': return p+'id IN ('+classes+')',args
    if slug=='students': return p+'id IN ('+students+')',args
    if slug in ('attendance','fees','exams','assignment_submissions'): return p+'student_id IN ('+students+')',args
    if slug=='timetable': return p+'class_id IN ('+classes+')',args
    if slug=='staff': return p+'id IN (SELECT teacher_id FROM timetable WHERE class_id IN ('+classes+'))',args
    return '0=1',()

def check_row(con,user,slug,record_id):
    where,args=scope(user,slug)
    if not con.execute(f'SELECT 1 FROM {slug} WHERE id=? AND ({where})',(record_id,*args)).fetchone():
        raise HTTPException(404,'Record not found or outside your assigned scope')

def check_write_scope(con,user,slug,row):
    if user['role'] in ('teacher','student'):
        check_row(con,user,'students',row['student_id'])

def public_record(user,slug,row):
    row=dict(row)
    if slug=='staff' and user['role'] in ('teacher','student','parent'):
        return {k:row[k] for k in ('id','name')}
    if slug=='students' and user['role'] in ('teacher','bursar','student','parent'):
        return {k:row[k] for k in ('id','admission_no','first_name','last_name','class_id','status')}
    return row
