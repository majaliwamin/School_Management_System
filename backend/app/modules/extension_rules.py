"""Cross-record checks executed inside the standard serialized write transaction."""
from datetime import date
from fastapi import HTTPException
from .finance_store import minor

def check_extension(con,slug,row,ident=0):
    def exists(sql,args=()):
        return con.execute(sql,args).fetchone()
    def conflict(message):
        raise HTTPException(409,message)
    def invalid(message):
        raise HTTPException(422,message)
    def teacher(key):
        if not exists("SELECT 1 FROM staff WHERE id=? AND status='Active' AND role IN ('Teacher','Headteacher')",(row[key],)):
            invalid('Select an active teacher')
    if slug in ('school_events','leave_register') and row['end_date']<row['start_date']:
        invalid('End date must be on or after start date')
    if slug=='teacher_assignments':
        teacher('teacher_id')
        if not exists("SELECT 1 FROM subjects WHERE id=? AND status='Active'",(row['subject_id'],)):
            invalid('Select an active subject')
    if slug=='substitutions':
        teacher('substitute_id')
        lesson=exists('SELECT * FROM timetable WHERE id=?',(row['lesson_id'],))
        if not lesson:invalid('Select an existing lesson')
        if date.fromisoformat(row['date']).strftime('%A')!=lesson['day']:invalid('Date must match the lesson weekday')
        if row['substitute_id']==lesson['teacher_id']:invalid('Select a different teacher')
        if exists('SELECT 1 FROM timetable WHERE teacher_id=? AND day=? AND start_time<? AND end_time>?',(row['substitute_id'],lesson['day'],lesson['end_time'],lesson['start_time'])):
            conflict('Substitute already has a scheduled lesson')
        if exists('''SELECT 1 FROM substitutions s JOIN timetable t ON t.id=s.lesson_id
          WHERE s.id!=? AND s.date=? AND s.substitute_id=? AND t.start_time<? AND t.end_time>?''',
          (ident,row['date'],row['substitute_id'],lesson['end_time'],lesson['start_time'])):
            conflict('Substitute already has an assigned substitution')
    if slug=='timetable':
        # Existing substitution records must not become inconsistent when the base lesson changes.
        if ident and exists('SELECT 1 FROM substitutions WHERE lesson_id=?',(ident,)):
            old=exists('SELECT * FROM timetable WHERE id=?',(ident,))
            if any(old[k]!=row[k] for k in ('day','start_time','end_time','teacher_id','class_id','subject')):
                conflict('Remove or resolve existing dated substitutions before rescheduling this lesson')
        # Ensure future cover arrangements cannot clash with a new weekly lesson.
        if exists('''SELECT 1 FROM substitutions s JOIN timetable t ON t.id=s.lesson_id
          WHERE s.substitute_id=? AND t.day=? AND t.start_time<? AND t.end_time>?''',
          (row['teacher_id'],row['day'],row['end_time'],row['start_time'])):
            conflict('Teacher has a conflicting dated substitution')
    if slug=='boarding' and row['status']=='Active':
        if not exists("SELECT 1 FROM students WHERE id=? AND status='Active'",(row['student_id'],)):
            invalid('Select an active learner')
        dorm=exists('SELECT capacity FROM dormitories WHERE id=?',(row['dormitory_id'],))
        if not dorm:invalid('Select an existing dormitory')
        if exists("SELECT 1 FROM boarding WHERE id!=? AND student_id=? AND status='Active'",(ident,row['student_id'])):
            conflict('Learner already has an active bed')
        if exists("SELECT 1 FROM boarding WHERE id!=? AND dormitory_id=? AND lower(bed)=lower(?) AND status='Active'",(ident,row['dormitory_id'],row['bed'])):
            conflict('Bed is already occupied')
        if exists("SELECT COUNT(*) FROM boarding WHERE id!=? AND dormitory_id=? AND status='Active'",(ident,row['dormitory_id']))[0]>=dorm['capacity']:
            conflict('Dormitory has reached capacity')
    if slug=='dormitories' and ident:
        if exists("SELECT COUNT(*) FROM boarding WHERE dormitory_id=? AND status='Active'",(ident,))[0]>row['capacity']:
            conflict('Capacity cannot be lower than current occupancy')
    if slug in ('boarding_roll','leave_register'):
        # Existing history can be corrected after a learner has left boarding.
        if not ident and not exists("SELECT 1 FROM boarding WHERE student_id=? AND status='Active'",(row['student_id'],)):
            invalid('Learner requires an active boarding allocation')
    if slug=='visitors' and row['departure'] and row['departure']<row['arrival']:
        invalid('Departure cannot precede arrival')
    if slug=='learning_tasks':
        if not exists("SELECT 1 FROM subjects WHERE id=? AND status='Active'",(row['subject_id'],)):
            invalid('Select an active subject')
        if row['kind']=='Assignment' and not row['due_date']:invalid('Assignments require a due date')
    if slug=='assignment_submissions':
        task=exists("SELECT class_id,kind,due_date FROM learning_tasks WHERE id=?",(row['task_id'],))
        student=exists("SELECT class_id,status FROM students WHERE id=?",(row['student_id'],))
        if not task or task['kind']!='Assignment' or not student or student['status']!='Active' or task['class_id']!=student['class_id']:
            invalid('Select an assignment for the learner’s current form')
        if ident:
            old=exists('SELECT task_id,student_id FROM assignment_submissions WHERE id=?',(ident,))
            if old['task_id']!=row['task_id'] or old['student_id']!=row['student_id']:
                conflict('The assignment and learner cannot be changed after submission')
    if slug=='library_loans':
        if row['due_date']<row['loan_date'] or (row['returned_date'] and row['returned_date']<row['loan_date']):
            invalid('Due and return dates cannot precede the loan date')
        copy=exists('SELECT status FROM library_copies WHERE id=?',(row['copy_id'],))
        if not copy:invalid('Select an existing book copy')
        if row['returned_date'] is None:
            if copy['status']!='Available':conflict('Book copy is not available for circulation')
            if exists('SELECT 1 FROM library_loans WHERE id!=? AND copy_id=? AND returned_date IS NULL',(ident,row['copy_id'])):
                conflict('Book copy is already on loan')
    if slug=='library_copies' and row['status']!='Available' and ident and exists('SELECT 1 FROM library_loans WHERE copy_id=? AND returned_date IS NULL',(ident,)):
        conflict('Return the loan before changing the copy condition')
    if slug=='budget_lines':
        row['planned']=minor(row['planned'])/100
    if slug=='payroll_plans':
        for k in ('gross','deductions'):row[k]=minor(row[k])/100
        if row['deductions']>row['gross']:invalid('Deductions cannot exceed gross pay')
        if not row['month'].endswith('-01'):invalid('Use the first day of the payroll month')

    if slug=='admissions' and ident:
        if exists("SELECT 1 FROM learner_events WHERE note=?",('Admission application #'+str(ident),)):
            conflict('This application has already been enrolled')
    if slug=='discipline' and row['review_date']<row['date']:invalid('Review date cannot precede incident')
    if slug=='staff_attendance' and row['date']>date.today().isoformat():invalid('Staff attendance cannot be recorded for a future date')
    if slug=='bank_entries':
        row['amount']=minor(row['amount'],positive=True)/100
        if row['ledger_id']:
            table='finance_payments' if row['direction']=='Credit' else 'finance_expenses'
            entry=exists(f"SELECT amount_minor,method,reference,void_date FROM {table} WHERE id=?",(row['ledger_id'],))
            if not entry or entry['void_date'] or entry['method'] not in ('Bank transfer','Cheque'):
                invalid('Select a posted bank or cheque transaction')
            if entry['amount_minor']!=minor(row['amount']) or entry['reference'].strip().casefold()!=row['reference'].strip().casefold():
                conflict('Statement amount and reference must match the ledger')
            if exists("SELECT 1 FROM bank_entries WHERE id!=? AND direction=? AND ledger_id=?",(ident,row['direction'],row['ledger_id'])):
                conflict('Ledger transaction is already reconciled')
    if slug=='payroll_disbursements':
        if ident:conflict('Posted payroll settlements cannot be edited')
        plan=exists("SELECT gross,deductions,month FROM payroll_plans WHERE id=?",(row['plan_id'],))
        if not plan or minor(row['amount'])!=minor(plan['gross'])-minor(plan['deductions']):
            invalid('Settlement must equal the planned net salary')
        if row['date']<plan['month'] or row['date']>date.today().isoformat():invalid('Invalid settlement date')
        row['amount']=minor(row['amount'])/100
    if slug=='payroll_plans' and ident and exists("SELECT 1 FROM payroll_disbursements WHERE plan_id=?",(ident,)):
        conflict('Settled payroll plans are locked')
    if slug=='guardian_contacts':
        import re
        if not re.fullmatch(r'\+[1-9][0-9]{7,14}',row['phone']):invalid('Enter an international E.164 phone number')
    if slug=='notification_queue':
        if ident and exists('SELECT 1 FROM notification_dispatches WHERE draft_id=?',(ident,)):conflict('A dispatched message is locked')
        contact=exists('SELECT consent FROM guardian_contacts WHERE id=?',(row['contact_id'],))
        if row['status']=='Draft' and (not contact or contact['consent']!='Granted'):invalid('Verified guardian consent is required')

    if slug=='learner_events':
        old=exists("SELECT note FROM learner_events WHERE id=?",(ident,)) if ident else None
        if row['note'].startswith('Admission application #') or (old and old['note'].startswith('Admission application #')):
            conflict('System admission history cannot be altered')
