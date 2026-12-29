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
 Module('fees','Fees & payments','fee record','fees',(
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
)
BY_SLUG={m.slug:m for m in MODULES}
