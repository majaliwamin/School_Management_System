"""Administrative settings, academic-year progression and audit history."""
import re, sqlite3
from datetime import date, time
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, ConfigDict
from .auth import current_user
from .db import connect
from .settings_store import current_calendar, sync_years, set_setting
from .modules.finance_store import minor, mwk, audit
from .school import SCHOOL_FORMS
from .storage import backend_name

router=APIRouter(prefix='/api/operations',tags=['Administration'])

def manage(user):
    if user['role'] not in ('admin','headteacher'):raise HTTPException(403,'School management access is required')
def administrator(user):
    if user['role']!='admin':raise HTTPException(403,'Administrator access is required')
def rows(con,sql,args=()):return [dict(r) for r in con.execute(sql,args)]
def fee_templates(con):
    return [{**{k:v for k,v in r.items() if k!='amount_minor'},'amount':mwk(r['amount_minor'])}
        for r in rows(con,'''SELECT f.*,c.name form,t.name term_name,t.academic_year FROM school_fee_templates f
         JOIN classes c ON c.id=f.class_id JOIN terms t ON t.id=f.term_id ORDER BY t.start_date,c.name''')]
def snapshot(con):
    return {**current_calendar(con),'years':rows(con,'SELECT * FROM school_years ORDER BY start_date,name'),
            'terms':rows(con,'SELECT * FROM terms ORDER BY start_date'),
            'forms':rows(con,'SELECT id,name,capacity FROM classes ORDER BY name'),
            'periods':rows(con,'SELECT * FROM school_periods ORDER BY start_time'),
            'fee_templates':fee_templates(con)}

@router.get('/settings')
def settings(user=Depends(current_user)):
    manage(user)
    with connect() as con:return {**snapshot(con),'can_configure_fees':user['role']=='admin','storage':backend_name()}

@router.get('/defaults')
def defaults(user=Depends(current_user)):
    with connect() as con:
        return {**current_calendar(con),'periods':rows(con,'SELECT * FROM school_periods ORDER BY start_time'),
                'fee_templates':fee_templates(con) if user['role'] in ('admin','bursar') else []}

class Year(BaseModel):
    model_config=ConfigDict(extra='forbid')
    name:str=Field(min_length=1,max_length=40)
    start_date:date
    end_date:date

@router.post('/years',status_code=201)
def create_year(body:Year,user=Depends(current_user)):
    manage(user)
    name=body.name.strip();start=body.start_date.isoformat();end=body.end_date.isoformat()
    if not name or end<=start:raise HTTPException(422,'Academic year must have a name and an end date after its start')
    with connect() as con:
        con.execute('BEGIN IMMEDIATE');sync_years(con)
        if con.execute('SELECT 1 FROM school_years WHERE name=?',(name,)).fetchone():raise HTTPException(409,'Academic year already exists')
        if con.execute('SELECT 1 FROM school_years WHERE start_date<=? AND end_date>=?',(end,start)).fetchone():raise HTTPException(409,'Academic years cannot overlap')
        ident=con.execute('INSERT INTO school_years(name,start_date,end_date,configured) VALUES(?,?,?,1)',(name,start,end)).lastrowid
        audit(con,user,'create','academic_years',ident)
        return dict(con.execute('SELECT * FROM school_years WHERE id=?',(ident,)).fetchone())

class Activate(BaseModel):
    model_config=ConfigDict(extra='forbid')
    term_id:int=Field(gt=0,strict=True)
    allow_unprocessed:bool=False

@router.put('/active-term')
def activate(body:Activate,user=Depends(current_user)):
    manage(user)
    with connect() as con:
        con.execute('BEGIN IMMEDIATE');sync_years(con)
        term=con.execute('SELECT * FROM terms WHERE id=?',(body.term_id,)).fetchone()
        if not term:raise HTTPException(404,'Term not found')
        yr=con.execute('SELECT * FROM school_years WHERE name=?',(term['academic_year'],)).fetchone()
        if not yr or term['start_date']<yr['start_date'] or term['end_date']>yr['end_date']:
            raise HTTPException(422,'Term dates must be within the academic year')
        current=current_calendar(con)['active_year']
        if current and yr['start_date']<current['start_date']:raise HTTPException(409,'Cannot activate a past academic year')
        if current and yr['id']!=current['id'] and not body.allow_unprocessed:
            pending=con.execute("SELECT COUNT(*) FROM students s WHERE s.status='Active' AND NOT EXISTS(SELECT 1 FROM promotions p WHERE p.student_id=s.id AND p.source_year_id=?)",(current['id'],)).fetchone()[0]
            if pending:raise HTTPException(409,f'{pending} active learners have no progression decision. Review them first, or explicitly confirm leaving them in their current forms.')
        set_setting(con,'active_term_id',term['id']);set_setting(con,'active_year_id',yr['id'])
        audit(con,user,'activate_term','academic_years',yr['id'])
        return current_calendar(con)

class Period(BaseModel):
    model_config=ConfigDict(extra='forbid')
    name:str=Field(min_length=1,max_length=60)
    start_time:str
    end_time:str
class Periods(BaseModel):
    model_config=ConfigDict(extra='forbid')
    periods:list[Period]=Field(max_length=30)

@router.put('/periods')
def configure_periods(body:Periods,user=Depends(current_user)):
    manage(user)
    names=set();periods=[]
    for p in body.periods:
        name=p.name.strip()
        try:
            if not name or name.casefold() in names or not all(re.fullmatch(r'\d{2}:\d{2}',x) for x in (p.start_time,p.end_time)):raise ValueError()
            if time.fromisoformat(p.start_time)>=time.fromisoformat(p.end_time):raise ValueError()
        except ValueError:raise HTTPException(422,'Use unique period names and valid start/end times')
        names.add(name.casefold());periods.append((name,p.start_time,p.end_time))
    periods.sort(key=lambda x:x[1])
    if any(a[2]>b[1] for a,b in zip(periods,periods[1:])):raise HTTPException(422,'Lesson periods cannot overlap')
    with connect() as con:
        con.execute('BEGIN IMMEDIATE');con.execute('DELETE FROM school_periods')
        con.executemany('INSERT INTO school_periods(name,start_time,end_time) VALUES(?,?,?)',periods)
        audit(con,user,'configure','lesson_periods',0)
        return rows(con,'SELECT * FROM school_periods ORDER BY start_time')

class FeeTemplate(BaseModel):
    model_config=ConfigDict(extra='forbid')
    class_id:int=Field(gt=0,strict=True)
    term_id:int=Field(gt=0,strict=True)
    amount:float
    due_date:date

@router.put('/fee-template')
def configure_fee(body:FeeTemplate,user=Depends(current_user)):
    administrator(user);amount=minor(body.amount,positive=True)
    with connect() as con:
        con.execute('BEGIN IMMEDIATE')
        if not con.execute('SELECT 1 FROM classes WHERE id=?',(body.class_id,)).fetchone() or not con.execute('SELECT 1 FROM terms WHERE id=?',(body.term_id,)).fetchone():
            raise HTTPException(404,'Select an existing form and term')
        con.execute('''INSERT INTO school_fee_templates(class_id,term_id,amount_minor,due_date) VALUES(?,?,?,?)
                       ON CONFLICT(class_id,term_id) DO UPDATE SET amount_minor=excluded.amount_minor,due_date=excluded.due_date''',
                   (body.class_id,body.term_id,amount,body.due_date.isoformat()))
        row=con.execute('SELECT id FROM school_fee_templates WHERE class_id=? AND term_id=?',(body.class_id,body.term_id)).fetchone()
        audit(con,user,'configure','fee_templates',row['id'])
        return fee_templates(con)

@router.delete('/fee-template/{ident}')
def remove_fee(ident:int,user=Depends(current_user)):
    administrator(user)
    with connect() as con:
        con.execute('BEGIN IMMEDIATE')
        if not con.execute('DELETE FROM school_fee_templates WHERE id=?',(ident,)).rowcount:raise HTTPException(404,'Fee template not found')
        audit(con,user,'remove','fee_templates',ident)
        return fee_templates(con)

def progression(con,target_id):
    source=current_calendar(con)['active_year']
    target=con.execute('SELECT * FROM school_years WHERE id=?',(target_id,)).fetchone()
    if not source or not target:raise HTTPException(422,'Activate the current term and select a destination academic year')
    if target['start_date']<=source['end_date']:raise HTTPException(422,'Destination year must follow the current year')
    forms={r['name']:dict(r) for r in con.execute('SELECT id,name,capacity FROM classes')}
    candidates=[]
    for r in rows(con,'''SELECT s.id,s.admission_no,s.first_name,s.last_name,s.class_id,c.name form
        FROM students s JOIN classes c ON c.id=s.class_id WHERE s.status='Active'
        AND NOT EXISTS(SELECT 1 FROM promotions p WHERE p.student_id=s.id AND p.source_year_id=?)
        ORDER BY c.name,s.last_name,s.first_name''',(source['id'],)):
        if r['form'] not in SCHOOL_FORMS:continue
        ix=SCHOOL_FORMS.index(r['form'])
        nxt=forms.get(SCHOOL_FORMS[ix+1]) if ix<3 else None
        candidates.append({**r,'suggested':'Graduate' if ix==3 else 'Promote','next_form':nxt['name'] if nxt else None,'next_class_id':nxt['id'] if nxt else None})
    return source,dict(target),candidates,forms

@router.get('/promotions/preview')
def preview(target_year_id:int,user=Depends(current_user)):
    manage(user)
    with connect() as con:
        source,target,candidates,_=progression(con,target_year_id)
        return {'source':source,'target':target,'learners':candidates}

class Decision(BaseModel):
    model_config=ConfigDict(extra='forbid')
    student_id:int=Field(gt=0,strict=True)
    expected_class_id:int=Field(gt=0,strict=True)
    decision:str
class Progress(BaseModel):
    model_config=ConfigDict(extra='forbid')
    source_year_id:int=Field(gt=0,strict=True)
    target_year_id:int=Field(gt=0,strict=True)
    decisions:list[Decision]=Field(min_length=1,max_length=3000)

@router.post('/promotions')
def promote(body:Progress,user=Depends(current_user)):
    manage(user)
    with connect() as con:
        con.execute('BEGIN IMMEDIATE')
        source,target,candidates,forms=progression(con,body.target_year_id)
        if source['id']!=body.source_year_id:raise HTTPException(409,'Active year changed; refresh the preview')
        lookup={r['id']:r for r in candidates};identifiers=[d.student_id for d in body.decisions]
        if len(set(identifiers))!=len(identifiers):raise HTTPException(422,'Duplicate learner selection')
        counts={r[0]:r[1] for r in con.execute("SELECT class_id,COUNT(*) FROM students WHERE status='Active' GROUP BY class_id")}
        changes=[]
        for d in body.decisions:
            r=lookup.get(d.student_id)
            if not r or r['class_id']!=d.expected_class_id:raise HTTPException(409,'Learner changed or already progressed; refresh the preview')
            dest=None;form=None
            if d.decision=='Retain':dest=r['class_id'];form=r['form']
            elif d.decision=='Promote' and r['next_class_id']:dest=r['next_class_id'];form=r['next_form']
            elif d.decision=='Graduate' and r['form']=='Form 4':pass
            else:raise HTTPException(422,'Invalid progression decision or destination form missing')
            counts[r['class_id']]-=1
            if dest:counts[dest]=counts.get(dest,0)+1
            changes.append((d,r,dest,form))
        if any(counts.get(c['id'],0)>c['capacity'] for c in forms.values()):raise HTTPException(409,'Progression would exceed a form capacity; adjust capacity or selections')
        for d,r,dest,form in changes:
            con.execute('INSERT INTO fee_form_history(fee_id,form) SELECT id,? FROM fees WHERE student_id=? ON CONFLICT(fee_id) DO NOTHING',(r['form'],d.student_id))
            con.execute('UPDATE students SET class_id=?,status=? WHERE id=?',(dest or r['class_id'],'Graduated' if dest is None else 'Active',d.student_id))
            pid=con.execute('''INSERT INTO promotions(student_id,source_year_id,target_year_id,from_class_id,to_class_id,from_form,to_form,decision,actor)
                   VALUES(?,?,?,?,?,?,?,?,?)''',(d.student_id,source['id'],target['id'],r['class_id'],dest,r['form'],form,d.decision,user['username'])).lastrowid
            audit(con,user,'progression_'+d.decision.lower(),'students',d.student_id)
        return {'processed':len(changes),'promoted':sum(d.decision=='Promote' for d,_,_,_ in changes),'retained':sum(d.decision=='Retain' for d,_,_,_ in changes),'graduated':sum(d.decision=='Graduate' for d,_,_,_ in changes)}

@router.get('/promotions')
def history(user=Depends(current_user)):
    manage(user)
    with connect() as con:
        return rows(con,'''SELECT p.*,s.admission_no,s.first_name,s.last_name,a.name source_year,b.name target_year
             FROM promotions p JOIN students s ON s.id=p.student_id JOIN school_years a ON a.id=p.source_year_id
             JOIN school_years b ON b.id=p.target_year_id ORDER BY p.id DESC LIMIT 1000''')

@router.get('/audit')
def audit_history(module:str='',actor:str='',before:int=0,limit:int=Query(100,ge=1,le=250),user=Depends(current_user)):
    administrator(user)
    filters=[];args=[]
    if module:filters.append('module=?');args.append(module[:60])
    if actor:filters.append('actor=?');args.append(actor[:60])
    if before:filters.append('id<?');args.append(before)
    where=(' WHERE '+' AND '.join(filters)) if filters else ''
    with connect() as con:
        records=rows(con,'SELECT id,actor,action,module,record_id,created_at FROM audit_log'+where+' ORDER BY id DESC LIMIT ?',(*args,limit+1))
        return {'records':records[:limit],'next_before':records[limit-1]['id'] if len(records)>limit else None,
                'modules':[r[0] for r in con.execute('SELECT DISTINCT module FROM audit_log ORDER BY module')]}
