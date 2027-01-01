"""Module definitions: API, validation, database and client forms share this catalog."""
from dataclasses import dataclass

@dataclass(frozen=True)
class Module:
    slug: str
    label: str
    singular: str
    icon: str
    fields: tuple
    unique: tuple = ()

def field(key, label, kind='text', required=True, options=None, relation=None, minimum=None, maximum=None,choices_from=None,default=None):
    return dict(key=key,label=label,kind=kind,required=required,options=options,relation=relation,minimum=minimum,maximum=maximum,choices_from=choices_from,default=default)

MODULES = (
 Module('terms','Academic terms','academic term','timetable',(
  field('name','Term name'),field('academic_year','Academic year'),
  field('start_date','Start date','date'),field('end_date','End date','date'),
  ),('academic_year','name')),
 Module('subjects','Subjects','subject','class',(
  field('name','Subject name'),field('code','Subject code',required=False),
  field('status','Status','select',options=['Active','Inactive']),
  ),('name',)),
 Module('classes','Forms','form','class',(
  field('name','Form name'),field('level','Level','select',options=['Primary','Secondary','Other'],default='Secondary'),
  field('room','Room',required=False),field('capacity','Capacity','integer',minimum=1),),('name',)),
 Module('students','Students','student','students',(
  field('admission_no','Admission number'),field('first_name','First name'),field('last_name','Last name'),
  field('class_id','Form','relation',relation='classes'),field('gender','Gender','select',options=['Female','Male','Not specified'],default='Female'),
  field('guardian','Guardian name',required=False),field('phone','Guardian phone',required=False),
  field('status','Enrolment status','select',options=['Active','Transferred','Graduated','Inactive']),),('admission_no',)),
 Module('staff','Staff','staff member','staff',(
  field('staff_no','Staff number'),field('name','Full name'),field('role','Role','select',options=['Teacher','Headteacher','Administrator','Bursar','Support staff']),
  field('department','Department'),field('email','Email','email',required=False),field('status','Status','select',options=['Active','Inactive']),),('staff_no',)),
 Module('attendance','Attendance','attendance record','attendance',(
  field('student_id','Student','relation',relation='students'),field('date','Date','date'),
  field('status','Status','select',options=['Present','Absent','Late','Excused']),field('note','Note',required=False),),('student_id','date')),
 Module('fees','School finance','fee record','fees',(
  field('student_id','Student','relation',relation='students'),field('term','Term'),
  field('amount_due','Amount due (MWK)','number',minimum=0),field('amount_paid','Amount paid (MWK)','number',minimum=0),
  field('due_date','Due date','date'),),('student_id','term')),
 Module('exams','Assessments','assessment result','exams',(
  field('student_id','Student','relation',relation='students'),field('subject','Subject',choices_from='subjects'),field('assessment','Assessment'),
  field('score','Score','number',minimum=0),field('max_score','Maximum score','number',minimum=1),
  field('date','Date','date'),),('student_id','subject','assessment','date')),
 Module('timetable','Timetable','lesson','timetable',(
  field('class_id','Form','relation',relation='classes'),field('subject','Subject',choices_from='subjects'),field('teacher_id','Teacher','relation',relation='staff'),
  field('day','Day','select',options=['Monday','Tuesday','Wednesday','Thursday','Friday']),
  field('start_time','Start time','time'),field('end_time','End time','time'),field('room','Room',required=False),),('class_id','day','start_time')),
 # Operational extensions use the same validated, audited record workflow.
 Module('teacher_assignments','Teaching allocations','allocation','staff',(
  field('teacher_id','Teacher','relation',relation='staff'),field('class_id','Form','relation',relation='classes'),
  field('subject_id','Subject','relation',relation='subjects'),field('term_id','Term','relation',relation='terms'),
  field('target_periods','Target periods per week','integer',minimum=1,maximum=50),),('teacher_id','class_id','subject_id','term_id')),
 Module('substitutions','Lesson substitutions','substitution','timetable',(
  field('lesson_id','Lesson','relation',relation='timetable'),field('date','Date','date'),
  field('substitute_id','Substitute teacher','relation',relation='staff'),field('reason','Reason',required=False),),('lesson_id','date')),
 Module('learner_events','Learner history','learner event','students',(
  field('student_id','Learner','relation',relation='students'),field('date','Date','date'),
  field('kind','Event','select',options=['Admission','Transfer','Withdrawal','Graduation','Pastoral support','Disciplinary follow-up']),
  field('note','Record / follow-up'),),()),
 Module('dormitories','Dormitories','dormitory','class',(
  field('name','Dormitory'),field('capacity','Beds','integer',minimum=1,maximum=500),),('name',)),
 Module('boarding','Boarding allocations','allocation','students',(
  field('student_id','Learner','relation',relation='students'),field('dormitory_id','Dormitory','relation',relation='dormitories'),
  field('bed','Bed number'),field('start_date','Start date','date'),field('status','Status','select',options=['Active','Ended']),),()),
 Module('boarding_roll','Boarding roll call','roll call record','attendance',(
  field('student_id','Learner','relation',relation='students'),field('date','Date','date'),
  field('session','Session','select',options=['Morning','Evening']),field('status','Status','select',options=['Present','Absent','Excused']),),('student_id','date','session')),
 Module('leave_register','Boarding leave','leave entry','attendance',(
  field('student_id','Learner','relation',relation='students'),field('start_date','Departure date','date'),
  field('end_date','Expected return','date'),field('status','Status','select',options=['Requested','Approved','Returned','Declined']),
  field('reason','Reason'),),()),
 Module('visitors','Visitor register','visitor record','students',(
  field('name','Visitor name'),field('date','Date','date'),field('arrival','Arrival','time'),
  field('departure','Departure','time',required=False),field('purpose','Purpose'),),()),
 Module('school_events','Academic calendar','event','timetable',(
  field('name','Event'),field('start_date','Start date','date'),field('end_date','End date','date'),
  field('kind','Category','select',options=['Academic','Examination','Holiday','Meeting','Other']),
  field('class_id','Form (blank = all)','relation',required=False,relation='classes'),field('note','Details',required=False),),()),
 Module('notices','Announcements','announcement','class',(
  field('name','Title'),field('date','Publish date','date'),field('class_id','Form (blank = all)','relation',required=False,relation='classes'),
  field('message','Message'),),()),
 Module('learning_tasks','Learning materials and assignments','learning item','exams',(
  field('name','Title'),field('class_id','Form','relation',relation='classes'),field('subject_id','Subject','relation',relation='subjects'),
  field('kind','Type','select',options=['Notes','Assignment','Revision exercise']),
  field('instructions','Instructions'),field('due_date','Due date','date',required=False),),()),
 Module('assignment_submissions','Assignment submissions','submission','exams',(
  field('task_id','Assignment','relation',relation='learning_tasks'),field('student_id','Learner','relation',relation='students'),
  field('answer','Response'),),('task_id','student_id')),
 Module('library_copies','Library catalogue','book copy','class',(
  field('name','Book title'),field('accession','Accession number'),field('author','Author',required=False),
  field('status','Condition','select',options=['Available','Repair','Retired']),),('accession',)),
 Module('library_loans','Library loans','loan','attendance',(
  field('copy_id','Book copy','relation',relation='library_copies'),field('student_id','Learner','relation',relation='students'),
  field('loan_date','Loan date','date'),field('due_date','Due date','date'),
  field('returned_date','Returned date','date',required=False),),()),
 Module('assets','Inventory and assets','asset','class',(
  field('name','Asset / item'),field('asset_code','Asset code'),field('category','Category','select',options=['Laboratory','Classroom','IT','Boarding','Office','Other']),
  field('quantity','Quantity','integer',minimum=0),field('location','Location'),field('status','Condition','select',options=['Good','Needs repair','Retired']),),('asset_code',)),
 Module('budget_lines','Budget planning','budget line','fees',(
  field('term_id','Term','relation',relation='terms'),field('name','Budget category'),field('planned','Planned amount (MWK)','number',minimum=0),),('term_id','name')),
 Module('payroll_plans','Payroll planning','salary plan','fees',(
  field('staff_id','Staff member','relation',relation='staff'),field('month','Pay period (first day)','date'),
  field('gross','Gross amount (MWK)','number',minimum=0),field('deductions','Deductions (MWK)','number',minimum=0),),('staff_id','month')),

 Module('admissions','Admissions applications','application','students',(
  field('application_no','Application number'),field('first_name','First name'),field('last_name','Last name'),
  field('class_id','Requested form','relation',relation='classes'),field('guardian','Guardian'),field('phone','Guardian contact',required=False),
  field('status','Decision','select',options=['Pending','Approved','Declined']),
  field('date_of_birth','Date of birth','date',required=False),
  field('academic_year','Admission year',required=False),
  field('previous_school','Previous school',required=False),
  field('guardian_relationship','Guardian relationship','select',options=['Mother','Father','Guardian','Other authorized applicant'],required=False),
  field('guardian_email','Guardian email','email',required=False),
  field('district','District of residence',required=False),),('application_no',)),
 Module('staff_attendance','Staff attendance','staff attendance record','attendance',(
  field('staff_id','Staff member','relation',relation='staff'),field('date','Date','date'),
  field('status','Status','select',options=['Present','Absent','Late','Leave','Excused']),field('note','Note',required=False),),('staff_id','date')),
 Module('discipline','Pastoral and disciplinary follow-up','follow-up','students',(
  field('student_id','Learner','relation',relation='students'),field('date','Date','date'),
  field('incident','Concern / incident'),field('response','Support / action'),field('review_date','Review date','date'),
  field('status','Status','select',options=['Open','Resolved']),),()),
 Module('exam_preparation','Examination preparation','revision plan','exams',(
  field('class_id','Form','relation',relation='classes'),field('subject_id','Subject','relation',relation='subjects'),
  field('qualification','Preparation for','select',options=['JCE','MSCE','School examination']),
  field('topic','Topic'),field('date','Target date','date'),field('status','Progress','select',options=['Planned','In progress','Completed']),),()),
 Module('bank_entries','Bank statement entries','statement entry','fees',(
  field('reference','Statement reference'),field('date','Statement date','date'),
  field('direction','Direction','select',options=['Credit','Debit']),field('amount','Amount (MWK)','number',minimum=0.01),
  field('ledger_id','Receipt or expense ID (optional)','integer',required=False,minimum=1),field('note','Memo',required=False),),('reference','direction')),
 Module('payroll_disbursements','Payroll settlements','payroll settlement','fees',(
  field('plan_id','Salary plan','relation',relation='payroll_plans'),field('date','Payment date','date'),
  field('reference','Payment reference'),field('amount','Net paid (MWK)','number',minimum=0),),('plan_id',)),
 Module('guardian_contacts','Guardian contact consent','contact','students',(
  field('student_id','Learner','relation',relation='students'),field('phone','Verified phone (+country code)'),
  field('channel','Channel','select',options=['SMS','WhatsApp']),field('consent','Permission','select',options=['Granted','Withdrawn']),),('student_id','channel')),
 Module('notification_queue','Parent notification drafts','message draft','class',(
  field('contact_id','Guardian contact','relation',relation='guardian_contacts'),field('message','Message'),
  field('status','Status','select',options=['Draft','Cancelled']),),()),

)
BY_SLUG={m.slug:m for m in MODULES}
