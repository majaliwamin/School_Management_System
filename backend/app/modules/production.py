"""Explicit, audited workflows beyond generic record entry."""
import hashlib
import json
import random
import sqlite3
import os
from datetime import date
from typing import Literal
from collections import Counter
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from ..auth import current_user
from ..db import connect
from ..permissions import require, check_row
from ..settings_store import current_calendar
from .finance_store import today, minor, mwk, audit
from .demo_timetable import normalized_room

router=APIRouter(prefix='/api/production',tags=['Production workflows'])
DAYS=('Monday','Tuesday','Wednesday','Thursday','Friday')

def guard(user,roles=('admin','headteacher')):
    if user['role'] not in roles:raise HTTPException(403,'Insufficient access')

def plan(con):
    term=current_calendar(con)['active_term']
    if not term:raise HTTPException(422,'Activate an academic term first')
    periods=[dict(p) for p in con.execute('SELECT * FROM school_periods ORDER BY start_time') if not any(x in p['name'].lower() for x in ('break','lunch','assembly','prayer','recess'))]
    if not periods:raise HTTPException(422,'Configure teaching periods first')
    existing=[dict(r) for r in con.execute('SELECT * FROM timetable ORDER BY id')]
    covers=[dict(r) for r in con.execute('SELECT s.substitute_id,t.day,t.start_time,t.end_time FROM substitutions s JOIN timetable t ON t.id=s.lesson_id WHERE s.date>=? ORDER BY s.id',(today(),))]
    alloc=[dict(r) for r in con.execute("""SELECT a.*,c.name form,c.room,s.name subject,t.name teacher,t.status staff_status,t.role,s.status subject_status
       FROM teacher_assignments a JOIN classes c ON c.id=a.class_id JOIN subjects s ON s.id=a.subject_id JOIN staff t ON t.id=a.teacher_id
       WHERE a.term_id=? ORDER BY a.id""",(term['id'],))]
    existing_counts=Counter((r['class_id'],r['teacher_id'],r['subject']) for r in existing)
    tasks=[]; issues=[]
    for a in alloc:
        need=max(0,a['target_periods']-existing_counts[a['class_id'],a['teacher_id'],a['subject']])
        if need==0:continue
        if a['staff_status']!='Active' or a['role'] not in ('Teacher','Headteacher') or a['subject_status']!='Active':
            issues.append({'allocation':a['id'],'form':a['form'],'subject':a['subject'],'teacher':a['teacher'],'missing':need,'reason':'Inactive teacher or subject'});continue
        tasks.extend([a]*need)
    if len(tasks)>1500:raise HTTPException(422,'Reduce the size of teaching allocations before generation')
    slots=[(d,p['start_time'],p['end_time']) for d in DAYS for p in periods]
    def overlap(r,d,start,end):return r['day']==d and r['start_time']<end and r['end_time']>start
    def blocked(lessons):
        by_slot={slot:set() for slot in slots}
        for r in lessons:
            for slot in slots:
                if overlap(r,*slot):
                    by_slot[slot].update({('class',r['class_id']),('teacher',r['teacher_id'])})
                    if normalized_room(r['room']):by_slot[slot].add(('room',normalized_room(r['room'])))
        for r in covers:
            for slot in slots:
                if overlap(r,*slot):by_slot[slot].add(('teacher',r['substitute_id']))
        return by_slot
    def keys(a):
        values={('class',a['class_id']),('teacher',a['teacher_id'])}
        if normalized_room(a['room']):values.add(('room',normalized_room(a['room'])))
        return values
    # Repeat a deterministic bounded greedy search, preserving every existing lesson.
    best=[]; best_missing=tasks
    teacher_need=Counter(a['teacher_id'] for a in tasks);form_need=Counter(a['class_id'] for a in tasks)
    for attempt in range(10 if len(tasks)<=200 else 3):
        rnd=random.Random(attempt)
        order=sorted(tasks,key=lambda a:-(teacher_need[a['teacher_id']]+form_need[a['class_id']])+rnd.random())
        busy=blocked(existing); proposed=[]; missing=[]
        daily=Counter((r['class_id'],r['subject'],r['day']) for r in existing)
        for a in order:
            candidates=sorted(slots,key=lambda s:(daily[a['class_id'],a['subject'],s[0]],rnd.random()))
            resources=keys(a)
            slot=next((s for s in candidates if not resources & busy[s]),None)
            if not slot:missing.append(a);continue
            d,st,en=slot
            r={'class_id':a['class_id'],'subject':a['subject'],'teacher_id':a['teacher_id'],'day':d,'start_time':st,'end_time':en,'room':a['room']}
            proposed.append(r)
            for other in slots:
                if overlap(r,*other):busy[other].update(resources)
            daily[a['class_id'],a['subject'],d]+=1
        if len(proposed)>len(best):best,best_missing=proposed,missing
        if not missing:break
    missing_counts=Counter(a['id'] for a in best_missing)
    issues.extend({'allocation':a['id'],'form':a['form'],'subject':a['subject'],'teacher':a['teacher'],'missing':missing_counts[a['id']],'reason':'No clash-free available slot'} for a in alloc if missing_counts[a['id']])
    signature=hashlib.sha256(json.dumps([term,periods,existing,covers,alloc,best],sort_keys=True,default=str).encode()).hexdigest()
    return {'term':term['name'],'planned':best,'unplaced':issues,'existing_count':len(existing),'signature':signature,'allocations':len(alloc)}

@router.get('/timetable/preview')
def preview(user=Depends(current_user)):
    guard(user)
    with connect() as con:return plan(con)

class Apply(BaseModel):
    model_config=ConfigDict(extra='forbid')
    signature:str=Field(min_length=64,max_length=64)

@router.post('/timetable/apply')
def apply(body:Apply,user=Depends(current_user)):
    guard(user)
    with connect() as con:
        con.execute('BEGIN IMMEDIATE')
        p=plan(con)
        if p['signature']!=body.signature:raise HTTPException(409,'Timetable or allocations changed. Reload the preview.')
        if p['unplaced']:raise HTTPException(409,'Resolve unplaced allocations before applying the schedule')
        for r in p['planned']:
            id=con.execute('INSERT INTO timetable(class_id,subject,teacher_id,day,start_time,end_time,room) VALUES(?,?,?,?,?,?,?)',tuple(r[k] for k in ('class_id','subject','teacher_id','day','start_time','end_time','room'))).lastrowid
            audit(con,user,'generate','timetable',id)
        return {'added':len(p['planned'])}

class Enroll(BaseModel):
    model_config=ConfigDict(extra='forbid')
    admission_no:str=Field(min_length=1,max_length=60)

@router.post('/admissions/{ident}/enroll',status_code=201)
def enroll(ident:int,body:Enroll,user=Depends(current_user)):
    guard(user); number=body.admission_no.strip()
    if not number:raise HTTPException(422,'Admission number required')
    try:
        with connect() as con:
            con.execute('BEGIN IMMEDIATE')
            a=con.execute('SELECT * FROM admissions WHERE id=?',(ident,)).fetchone()
            if not a:raise HTTPException(404,'Application not found')
            if a['status']!='Approved':raise HTTPException(409,'Application must first be approved')
            marker='Admission application #'+str(ident)
            if con.execute('SELECT 1 FROM learner_events WHERE note=?',(marker,)).fetchone():raise HTTPException(409,'Application has already been enrolled')
            form=con.execute('SELECT capacity FROM classes WHERE id=?',(a['class_id'],)).fetchone()
            if con.execute("SELECT COUNT(*) FROM students WHERE class_id=? AND status='Active'",(a['class_id'],)).fetchone()[0]>=form['capacity']:raise HTTPException(409,'Form has reached capacity')
            sid=con.execute("INSERT INTO students(admission_no,first_name,last_name,class_id,gender,guardian,phone,status) VALUES(?,?,?,?,?,?,?,?)",(number,a['first_name'],a['last_name'],a['class_id'],'Female',a['guardian'],a['phone'],'Active')).lastrowid
            event=con.execute("INSERT INTO learner_events(student_id,date,kind,note) VALUES(?,?,?,?)",(sid,today(),'Admission',marker)).lastrowid
            audit(con,user,'enroll','admissions',ident);audit(con,user,'create','students',sid);audit(con,user,'create','learner_events',event)
            return {'student_id':sid,'admission_no':number}
    except sqlite3.IntegrityError:raise HTTPException(409,'Admission number already exists')

@router.get('/transcript/{student_id}')
def transcript(student_id:int,user=Depends(current_user)):
    require(user,'exams')
    with connect() as con:
        check_row(con,user,'students',student_id)
        student=dict(con.execute('SELECT id,admission_no,first_name,last_name FROM students WHERE id=?',(student_id,)).fetchone())
        rows=[dict(r) for r in con.execute("""SELECT s.name examination,s.exam_date,s.term_label,s.class_name,p.subject,p.max_score,m.status,m.score
           FROM exam_sessions s JOIN exam_roster r ON r.session_id=s.id JOIN exam_papers p ON p.session_id=s.id
           LEFT JOIN exam_marks m ON m.paper_id=p.id AND m.student_id=r.student_id
           WHERE r.student_id=? AND s.status='Published' ORDER BY s.exam_date,s.id,p.subject""",(student_id,))]
        for r in rows:r['percentage']=round(100*r['score']/r['max_score'],2) if r['status']=='Scored' else None
        return {'student':student,'results':rows}

@router.get('/bank')
def bank(user=Depends(current_user)):
    guard(user,('admin','bursar'))
    with connect() as con:
        matched=Counter();lines=[]
        for r in con.execute('SELECT * FROM bank_entries ORDER BY date,id'):
            table='finance_payments' if r['direction']=='Credit' else 'finance_expenses'
            ledger=con.execute(f'SELECT * FROM {table} WHERE id=?',(r['ledger_id'],)).fetchone() if r['ledger_id'] else None
            ok=bool(ledger and not ledger['void_date'] and ledger['amount_minor']==minor(r['amount']) and ledger['reference'].strip().casefold()==r['reference'].strip().casefold())
            lines.append({**dict(r),'state':'Matched' if ok else ('Review' if r['ledger_id'] else 'Unmatched')})
            if ok:matched[(r['direction'],r['ledger_id'])]+=1
        pending=[]
        for direction,table,field in [('Credit','finance_payments','payment_date'),('Debit','finance_expenses','expense_date')]:
            for r in con.execute(f"SELECT id,{field} day,amount_minor,reference FROM {table} WHERE void_date IS NULL AND method IN ('Bank transfer','Cheque') ORDER BY id"):
                if not matched[(direction,r['id'])]:pending.append({'direction':direction,'id':r['id'],'date':r['day'],'amount':mwk(r['amount_minor']),'reference':r['reference']})
        return {'statement':lines,'unmatched_ledger':pending,'matched_count':sum(x['state']=='Matched' for x in lines),'statement_credits':mwk(sum(minor(x['amount']) for x in lines if x['direction']=='Credit')),'statement_debits':mwk(sum(minor(x['amount']) for x in lines if x['direction']=='Debit'))}

class PublicApplication(BaseModel):
    model_config=ConfigDict(extra='forbid')
    first_name:str=Field(min_length=1,max_length=100)
    last_name:str=Field(min_length=1,max_length=100)
    class_id:int=Field(gt=0)
    guardian:str=Field(min_length=1,max_length=100)
    phone:str=Field(min_length=8,max_length=16)
    # Nullable defaults retain compatibility with old submissions while the
    # public endpoint checks the expanded application after the access guard.
    date_of_birth:str=Field(default='',max_length=10)
    academic_year:str=Field(default='',max_length=4)
    previous_school:str=Field(default='',max_length=150)
    guardian_relationship:Literal['Mother','Father','Guardian','Other authorized applicant']|None=None
    guardian_email:str=Field(default='',max_length=150)
    district:str=Field(default='',max_length=100)
    consent:bool

def public_admissions_enabled():
    return os.environ.get('SMS_DEMO_MODE','1')!='1' and os.environ.get('SMS_PUBLIC_ADMISSIONS','0')=='1'

@router.get('/admissions/public')
def public_forms():
    enabled=public_admissions_enabled()
    preview=os.environ.get('SMS_DEMO_MODE','1')=='1'
    if not enabled and not preview:return {'enabled':False,'forms':[],'preview':False}
    with connect() as con:
        return {'enabled':enabled,'preview':preview,'forms':[dict(r) for r in con.execute("SELECT id,name FROM classes WHERE level='Secondary' ORDER BY name")],
                'today':today()}

from fastapi import Request
@router.post('/admissions/public',status_code=201)
def public_apply(body:PublicApplication,request:Request):
    import re,secrets
    from ..security import login_keys,throttle_check,throttle_fail
    if not public_admissions_enabled():raise HTTPException(403,'Online applications are not currently open')
    if not body.consent or not all(x.strip() for x in (body.first_name,body.last_name,body.guardian)) or not re.fullmatch(r'\+[1-9][0-9]{7,14}',body.phone):raise HTTPException(422,'Valid details and consent are required')
    try:
        dob=date.fromisoformat(body.date_of_birth)
        current=date.fromisoformat(today())
        if not date(1900,1,1)<=dob<current:raise ValueError
    except ValueError:raise HTTPException(422,'Enter a valid date of birth in the past')
    if not re.fullmatch(r'20[0-9]{2}',body.academic_year) or not current.year-1<=int(body.academic_year)<=current.year+2:
        raise HTTPException(422,'Select a valid admission year')
    if not body.guardian_relationship:raise HTTPException(422,'Select the guardian relationship')
    if body.guardian_email and not re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+',body.guardian_email.strip()):
        raise HTTPException(422,'Enter a valid guardian email address')
    keys=login_keys('public-admissions','admissions:'+(request.client.host if request.client else 'unknown'))
    with connect() as con:
        con.execute('BEGIN IMMEDIATE')
        if throttle_check(con,keys):raise HTTPException(429,'Please try again later')
        if not con.execute("SELECT 1 FROM classes WHERE id=? AND level='Secondary'",(body.class_id,)).fetchone():raise HTTPException(422,'Select an available form')
        number='APP-'+secrets.token_hex(8).upper()
        aid=con.execute("INSERT INTO admissions(application_no,first_name,last_name,class_id,guardian,phone,status,date_of_birth,academic_year,previous_school,guardian_relationship,guardian_email,district) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",(number,body.first_name.strip(),body.last_name.strip(),body.class_id,body.guardian.strip(),body.phone,'Pending',dob.isoformat(),body.academic_year,body.previous_school.strip() or None,body.guardian_relationship,body.guardian_email.strip() or None,body.district.strip() or None)).lastrowid
        throttle_fail(con,keys);audit(con,{'username':'public-admissions'},'submit','admissions',aid)
        return {'application_no':number}
