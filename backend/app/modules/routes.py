from dataclasses import asdict
from datetime import date, time
from decimal import Decimal, InvalidOperation
import math, re, sqlite3
from fastapi import APIRouter, Depends, HTTPException
from ..auth import current_user
from ..db import connect
from ..settings_store import sync_years, current_calendar
from .catalog import MODULES, BY_SLUG
from .extension_rules import check_extension
from .demo_timetable import normalized_room
from .finance_store import minor, protect_legacy_fee, linked_money, mwk
from ..permissions import READ, WRITE, require, scope, check_row, check_write_scope, public_record
from ..accounts import metadata as account_metadata

RETAIN_HISTORY={'learner_events','boarding_roll','leave_register','visitors','library_loans','assignment_submissions','admissions','discipline','staff_attendance','bank_entries','payroll_disbursements','notification_queue'}

router=APIRouter(prefix='/api',tags=['School modules'],dependencies=[Depends(current_user)])

@router.get('/modules')
def modules(user=Depends(current_user)):
    role=user['role']; result=[]
    for m in MODULES:
        if m.slug not in READ.get(role,set()): continue
        item=asdict(m)
        if m.slug=='students' and role in ('teacher','bursar','student','parent'):
            item['fields']=[f for f in item['fields'] if f['key'] in ('admission_no','first_name','last_name','class_id','status')]
        item.update(can_write=m.slug in WRITE.get(role,set()),can_delete=m.slug in WRITE.get(role,set()) and m.slug not in RETAIN_HISTORY)
        result.append(item)
    if role=='admin':result.append(account_metadata())
    return result

def validate(m,data):
    if set(data)-{f['key'] for f in m.fields}: raise HTTPException(422,'Unexpected field')
    clean={}
    for f in m.fields:
        v=data.get(f['key']); label=f['label']; kind=f['kind']
        if v is None or (isinstance(v,str) and not v.strip()):
            if f['required']: raise HTTPException(422,f'{label} is required')
            clean[f['key']]=None; continue
        try:
            if kind in ('number','integer','relation'):
                if isinstance(v,bool): raise ValueError()
                n=Decimal(str(v))
                if not n.is_finite(): raise ValueError()
                if kind in ('integer','relation') and n!=n.to_integral_value(): raise ValueError()
                v=float(n) if kind=='number' else int(n)
                if not math.isfinite(v) or abs(v)>1e12: raise ValueError()
                if kind=='relation' and v<=0: raise ValueError()
                if f['minimum'] is not None and v<f['minimum']: raise ValueError()
                if f['maximum'] is not None and v>f['maximum']: raise ValueError()
            else:
                if not isinstance(v,str) or len(v)>250: raise ValueError()
                v=v.strip()
                if kind=='select' and v not in f['options']: raise ValueError()
                if kind=='date': v=date.fromisoformat(v).isoformat()
                if kind=='time':
                    if not re.fullmatch(r'\d{2}:\d{2}',v): raise ValueError()
                    time.fromisoformat(v)
                if kind=='email' and not re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+',v): raise ValueError()
        except (ValueError,TypeError,InvalidOperation,OverflowError): raise HTTPException(422,f'Invalid {label}')
        clean[f['key']]=v
    if m.slug=='terms' and clean['start_date']>clean['end_date']: raise HTTPException(422,'Term end date must be on or after start date')
    if m.slug=='fees':
        if clean['amount_paid']>clean['amount_due']: raise HTTPException(422,'Amount paid cannot exceed amount due')
        for key in ('amount_due','amount_paid'):
            clean[key]=minor(data[key])/100
    if m.slug=='exams' and clean['score']>clean['max_score']: raise HTTPException(422,'Score cannot exceed maximum score')
    if m.slug=='timetable' and clean['start_time']>=clean['end_time']: raise HTTPException(422,'End time must be after start time')
    return clean

def get_module(slug):
    if slug not in BY_SLUG: raise HTTPException(404,'Module not found')
    return BY_SLUG[slug]

def check_timetable(con,m,row,record_id=0):
    if m.slug!='timetable': return
    overlapping=con.execute('SELECT class_id,teacher_id,room FROM timetable WHERE id!=? AND day=? AND start_time<? AND end_time>?',(record_id,row['day'],row['end_time'],row['start_time'])).fetchall()
    room=normalized_room(row['room'])
    if any(r['class_id']==row['class_id'] or r['teacher_id']==row['teacher_id'] or (room and normalized_room(r['room'])==room) for r in overlapping):
        raise HTTPException(409,'Class, teacher or room already has a lesson at this time')

def check_academic(con,m,row,record_id=0):
    if m.slug=='terms':
        year=con.execute('SELECT * FROM school_years WHERE name=? AND configured=1',(row['academic_year'],)).fetchone()
        if year and (row['start_date']<year['start_date'] or row['end_date']>year['end_date']):
            raise HTTPException(422,'Term dates must be within the configured academic year')
        if record_id and current_calendar(con)['active_term'] and current_calendar(con)['active_term']['id']==record_id:
            previous=con.execute('SELECT academic_year FROM terms WHERE id=?',(record_id,)).fetchone()
            if previous['academic_year']!=row['academic_year']:raise HTTPException(409,'Activate another term before changing the active term year')
        if con.execute('SELECT 1 FROM terms WHERE id!=? AND start_date<=? AND end_date>=?',(record_id,row['end_date'],row['start_date'])).fetchone():
            raise HTTPException(409,'Academic terms cannot overlap')
    if m.slug=='subjects':
        if con.execute('SELECT 1 FROM subjects WHERE id!=? AND lower(name)=lower(?)',(record_id,row['name'])).fetchone():
            raise HTTPException(409,'Subject already exists')
        previous=con.execute('SELECT name FROM subjects WHERE id=?',(record_id,)).fetchone()
        if previous and previous['name']!=row['name'] and subject_used(con,previous['name']):
            raise HTTPException(409,'Subject is in use. Archive it instead of renaming it.')
    if m.slug in ('exams','timetable'):
        old=con.execute(f'SELECT subject FROM {m.slug} WHERE id=?',(record_id,)).fetchone()
        if old and old['subject']==row['subject']: return
        if not con.execute("SELECT 1 FROM subjects WHERE name=? AND status='Active'",(row['subject'],)).fetchone():
            raise HTTPException(422,'Select an active subject from the subject catalogue')

def subject_used(con,name):
    return bool(con.execute('SELECT 1 FROM exams WHERE subject=? UNION ALL SELECT 1 FROM timetable WHERE subject=? LIMIT 1',(name,name)).fetchone())

def integrity_error(exc):
    if 'FOREIGN KEY' in str(exc): return HTTPException(409,'Related record does not exist or is still in use')
    return HTTPException(409,'This record conflicts with an existing entry')

@router.get('/records/{slug}')
def list_records(slug: str,user=Depends(current_user)):
    m=get_module(slug); require(user,slug)
    where,args=scope(user,slug)
    with connect() as con:
        return [public_record(user,slug,r) for r in con.execute(f'SELECT * FROM {m.slug} WHERE {where} ORDER BY id DESC',args)]

@router.post('/records/{slug}',status_code=201)
def create_record(slug: str,body:dict,user=Depends(current_user)):
    m=get_module(slug); require(user,slug,True); row=validate(m,body)
    try:
        with connect() as con:
            con.execute('BEGIN IMMEDIATE')
            check_write_scope(con,user,slug,row)
            if slug=="fees": protect_legacy_fee(con,row)
            check_timetable(con,m,row)
            check_academic(con,m,row)
            check_extension(con,slug,row)
            cur=con.execute(f'INSERT INTO {m.slug} ({",".join(row)}) VALUES ({",".join("?" for _ in row)})',tuple(row.values()))
            id=cur.lastrowid
            if slug=='terms':sync_years(con)
            con.execute('INSERT INTO audit_log(actor,action,module,record_id) VALUES(?,?,?,?)',(user['username'],'create',slug,id))
            return dict(con.execute(f'SELECT * FROM {m.slug} WHERE id=?',(id,)).fetchone())
    except sqlite3.IntegrityError as exc: raise integrity_error(exc)

@router.put('/records/{slug}/{record_id}')
def update_record(slug:str,record_id:int,body:dict,user=Depends(current_user)):
    m=get_module(slug); require(user,slug,True); row=validate(m,body)
    try:
        with connect() as con:
            con.execute('BEGIN IMMEDIATE')
            check_row(con,user,slug,record_id)
            check_write_scope(con,user,slug,row)
            if slug=="fees": protect_legacy_fee(con,row,record_id)
            check_timetable(con,m,row,record_id)
            check_academic(con,m,row,record_id)
            check_extension(con,slug,row,record_id)
            cur=con.execute(f'UPDATE {m.slug} SET '+','.join(k+'=?' for k in row)+' WHERE id=?',(*row.values(),record_id))
            if not cur.rowcount: raise HTTPException(404,'Record not found')
            if slug=='terms':sync_years(con)
            con.execute('INSERT INTO audit_log(actor,action,module,record_id) VALUES(?,?,?,?)',(user['username'],'update',slug,record_id))
            return dict(con.execute(f'SELECT * FROM {m.slug} WHERE id=?',(record_id,)).fetchone())
    except sqlite3.IntegrityError as exc: raise integrity_error(exc)

@router.delete('/records/{slug}/{record_id}')
def delete_record(slug:str,record_id:int,user=Depends(current_user)):
    m=get_module(slug); require(user,slug,True)
    if slug in RETAIN_HISTORY:raise HTTPException(405,'Historical records cannot be deleted; correct the record instead')
    try:
        with connect() as con:
            con.execute('BEGIN IMMEDIATE')
            check_row(con,user,slug,record_id)
            if slug=='terms' and current_calendar(con)['active_term'] and current_calendar(con)['active_term']['id']==record_id:
                raise HTTPException(409,'Activate another term before deleting this term')
            if slug=='fees' and linked_money(con,record_id):
                raise HTTPException(409,'Fee invoices with payment history cannot be deleted. Void erroneous receipts instead.')
            if slug=='subjects' and subject_used(con,con.execute('SELECT name FROM subjects WHERE id=?',(record_id,)).fetchone()['name']):
                raise HTTPException(409,'Subject is in use. Archive it instead.')
            cur=con.execute(f'DELETE FROM {m.slug} WHERE id=?',(record_id,))
            if not cur.rowcount: raise HTTPException(404,'Record not found')
            con.execute('INSERT INTO audit_log(actor,action,module,record_id) VALUES(?,?,?,?)',(user['username'],'delete',slug,record_id))
    except sqlite3.IntegrityError as exc: raise integrity_error(exc)
    return {'ok':True}

@router.get('/dashboard')
def dashboard(user=Depends(current_user)):
    role=user['role']; allowed=READ.get(role,set())
    today=date.today().isoformat(); result={'role':role,'date':today}
    with connect() as con:
        q=lambda sql,args=():con.execute(sql,args).fetchone()[0]
        if 'students' in allowed:
            where,args=scope(user,'students')
            result['students']=q("SELECT COUNT(*) FROM students WHERE status='Active' AND ("+where+")",args)
        if 'staff' in allowed: result['staff']=q("SELECT COUNT(*) FROM staff WHERE status='Active'")
        if 'classes' in allowed:
            where,args=scope(user,'classes')
            result['classes']=q('SELECT COUNT(*) FROM classes WHERE '+where,args)
        if 'attendance' in allowed:
            where,args=scope(user,'attendance')
            result['attendance_history']=[dict(r) for r in con.execute("SELECT date,COUNT(*) total,SUM(CASE WHEN status IN ('Present','Late') THEN 1 ELSE 0 END) attended FROM attendance WHERE "+where+" GROUP BY date ORDER BY date DESC LIMIT 7",args)][::-1]
            count=q('SELECT COUNT(*) FROM attendance WHERE date=? AND ('+where+')',(today,*args))
            attended=q("SELECT COUNT(*) FROM attendance WHERE date=? AND status IN ('Present','Late') AND ("+where+")",(today,*args))
            result.update(attendance_today=round(attended/count*100,1) if count else None, attendance_marked=count)
        if 'fees' in allowed:
            where,args=scope(user,'fees')
            result['fees']={k:mwk(v) for k,v in dict(con.execute('SELECT COALESCE(SUM(CAST(ROUND(amount_due*100) AS INTEGER)),0) due,COALESCE(SUM(CAST(ROUND(amount_paid*100) AS INTEGER)),0) paid FROM fees WHERE '+where,args).fetchone()).items()}
        if 'timetable' in allowed:
            where,args=scope(user,'timetable','t')
            result['lessons']=[dict(r) for r in con.execute('SELECT t.*,c.name class_name,s.name teacher_name FROM timetable t JOIN classes c ON c.id=t.class_id JOIN staff s ON s.id=t.teacher_id WHERE day=? AND ('+where+') ORDER BY start_time',(date.today().strftime('%A'),*args))]
        if role in ('admin','headteacher','teacher'):
            where,args=scope(user,'classes','c')
            result['class_sizes']=[dict(r) for r in con.execute("SELECT c.name,c.capacity,COUNT(s.id) students FROM classes c LEFT JOIN students s ON s.class_id=c.id AND s.status='Active' WHERE "+where+" GROUP BY c.id ORDER BY c.name",args)]
    return result
