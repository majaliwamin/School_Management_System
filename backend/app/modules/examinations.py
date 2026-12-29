"""Formal examinations; separate from continuous-assessment records."""
import json, sqlite3
from datetime import date
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from ..auth import current_user
from ..db import connect
from ..permissions import check_row, scope, require
from ..school import profile

router=APIRouter(prefix='/api/examinations',tags=['Formal examinations'])
MANAGERS=('admin','headteacher')
STAFF=(*MANAGERS,'teacher')


class StrictModel(BaseModel):
    model_config=ConfigDict(extra='forbid')


class Band(StrictModel):
    label: str=Field(min_length=1,max_length=20)
    minimum: float=Field(ge=0,le=100,allow_inf_nan=False)


class GradeScale(StrictModel):
    bands: list[Band]=Field(min_length=2,max_length=20)


class Paper(StrictModel):
    subject_id: int=Field(gt=0,strict=True)
    max_score: float=Field(gt=0,le=10000,allow_inf_nan=False)


class Session(StrictModel):
    term_id: int=Field(gt=0,strict=True)
    class_id: int=Field(gt=0,strict=True)
    name: str=Field(min_length=1,max_length=100)
    exam_date: date
    papers: list[Paper]=Field(min_length=1,max_length=40)


class Mark(StrictModel):
    student_id: int=Field(gt=0,strict=True)
    status: Literal['Scored','Absent','Unmarked']
    score: float|None=Field(default=None,ge=0,le=10000,allow_inf_nan=False)


class MarkSheet(StrictModel):
    records: list[Mark]=Field(min_length=1,max_length=1000)


def authorize(user,manager=False,staff=False):
    require(user,'exams')
    roles=MANAGERS if manager else STAFF if staff else (*STAFF,'student','parent')
    if user['role'] not in roles:
        raise HTTPException(403,'You do not have permission to perform this examination action')


def bands(con):
    return [dict(r) for r in con.execute('SELECT label,minimum FROM exam_grade_bands ORDER BY minimum DESC')]


def grade(percent,scale):
    return next((b['label'] for b in scale if percent>=b['minimum']),None) if percent is not None else None


def audit(con,user,action,record_id):
    con.execute('INSERT INTO audit_log(actor,action,module,record_id) VALUES(?,?,?,?)',
                (user['username'],action,'formal_examinations',record_id))


def session_for(con,user,sid,staff=False):
    authorize(user,staff=staff)
    row=con.execute('SELECT * FROM exam_sessions WHERE id=?',(sid,)).fetchone()
    if not row:
        raise HTTPException(404,'Examination not found')
    if user['role'] in STAFF:
        check_row(con,user,'classes',row['class_id'])
    else:
        if row['status']!='Published' or not con.execute("""SELECT 1 FROM exam_roster r
              JOIN user_student_links l ON l.student_id=r.student_id WHERE r.session_id=? AND l.user_id=?""",
              (sid,user['id'])).fetchone():
            raise HTTPException(404,'Examination not found')
    return dict(row)


def session_public(s):
    return {k:v for k,v in s.items() if k!='grade_snapshot'}


def details(con,user,s):
    sid=s['id']
    papers=[dict(r) for r in con.execute('SELECT id,subject_id,subject,max_score FROM exam_papers WHERE session_id=? ORDER BY subject,id',(sid,))]
    q='SELECT student_id,admission_no,first_name,last_name FROM exam_roster WHERE session_id=?'
    args=[sid]
    if user['role'] not in STAFF:
        q+=' AND student_id IN (SELECT student_id FROM user_student_links WHERE user_id=?)'
        args.append(user['id'])
    learners=[dict(r) for r in con.execute(q+' ORDER BY last_name,first_name,student_id',args)]
    marks={(r['paper_id'],r['student_id']):r for r in con.execute("""SELECT m.* FROM exam_marks m
           JOIN exam_papers p ON p.id=m.paper_id WHERE p.session_id=?""",(sid,))}
    scale=json.loads(s['grade_snapshot']) if s['grade_snapshot'] else bands(con)
    result=[]
    for learner in learners:
        subject_results=[]
        for paper in papers:
            m=marks.get((paper['id'],learner['student_id']))
            status=m['status'] if m else 'Unmarked'
            score=m['score'] if m else None
            percent=round(score/paper['max_score']*100,2) if status=='Scored' else None
            subject_results.append({**paper,'status':status,'score':score,'percentage':percent,'grade':grade(percent,scale)})
        completed=all(p['status']!='Unmarked' for p in subject_results)
        # Absence is not silently converted to zero. A learner with an absent paper
        # has no full-session overall result; individual scored papers remain visible.
        all_scored=bool(subject_results) and all(p['status']=='Scored' for p in subject_results)
        scored=[p for p in subject_results if p['status']=='Scored']
        total=round(sum(p['score'] for p in scored),2) if scored else None
        max_total=round(sum(p['max_score'] for p in subject_results),2)
        overall=round(total/max_total*100,2) if all_scored else None
        result.append({**learner,'papers':subject_results,'complete':completed,
                       'total_score':total if all_scored else None,'max_score':max_total,
                       'overall_percentage':overall,'overall_grade':grade(overall,scale)})
    out={'school':profile(),'session':session_public(s),'papers':papers,'grade_bands':scale,'learners':result}
    if user['role'] in STAFF:
        expected=len(learners)*len(papers)
        marked=sum(p['status']!='Unmarked' for l in result for p in l['papers'])
        valid=[l['overall_percentage'] for l in result if l['overall_percentage'] is not None]
        out['summary']={'learners':len(learners),'papers':len(papers),'marked':marked,'expected':expected,
                        'fully_scored':len(valid),'mean_percentage':round(sum(valid)/len(valid),2) if valid else None}
    return out


@router.get('/grade-bands')
def get_bands(user=Depends(current_user)):
    authorize(user,staff=True)
    with connect() as con:
        return bands(con)


@router.put('/grade-bands')
def put_bands(body:GradeScale,user=Depends(current_user)):
    authorize(user,manager=True)
    labels=[b.label.strip().upper() for b in body.bands]
    mins=[b.minimum for b in body.bands]
    if not all(labels) or len(set(labels))!=len(labels) or len(set(mins))!=len(mins) or min(mins)!=0:
        raise HTTPException(422,'Use unique nonempty grade labels and unique boundaries including 0%')
    with connect() as con:
        con.execute('BEGIN IMMEDIATE')
        con.execute('DELETE FROM exam_grade_bands')
        con.executemany('INSERT INTO exam_grade_bands VALUES(?,?)',zip(labels,mins))
        audit(con,user,'grade_scale_update',0)
        return bands(con)


@router.get('/sessions')
def list_sessions(user=Depends(current_user)):
    authorize(user)
    with connect() as con:
        if user['role'] in STAFF:
            where,args=scope(user,'classes','c')
            rows=con.execute('SELECT e.* FROM exam_sessions e JOIN classes c ON c.id=e.class_id WHERE '+where+' ORDER BY e.exam_date DESC,e.id DESC',args)
        else:
            rows=con.execute("""SELECT DISTINCT e.* FROM exam_sessions e JOIN exam_roster r ON r.session_id=e.id
            JOIN user_student_links l ON l.student_id=r.student_id WHERE e.status='Published' AND l.user_id=?
            ORDER BY e.exam_date DESC,e.id DESC""",(user['id'],))
        return [session_public(dict(r)) for r in rows]


@router.post('/sessions',status_code=201)
def create_session(body:Session,user=Depends(current_user)):
    authorize(user,manager=True)
    if not body.name.strip() or len({p.subject_id for p in body.papers})!=len(body.papers):
        raise HTTPException(422,'Enter a session name and select each subject only once')
    try:
        with connect() as con:
            con.execute('BEGIN IMMEDIATE')
            check_row(con,user,'classes',body.class_id)
            term=con.execute('SELECT * FROM terms WHERE id=?',(body.term_id,)).fetchone()
            cls=con.execute('SELECT name FROM classes WHERE id=?',(body.class_id,)).fetchone()
            day=body.exam_date.isoformat()
            if not term or not term['start_date']<=day<=term['end_date']:
                raise HTTPException(422,'Examination date must fall within the selected term')
            roster=con.execute("SELECT id,admission_no,first_name,last_name FROM students WHERE class_id=? AND status='Active'",(body.class_id,)).fetchall()
            if not roster:
                raise HTTPException(422,'The selected form has no active learners')
            names={}
            for paper in body.papers:
                sub=con.execute("SELECT name FROM subjects WHERE id=? AND status='Active'",(paper.subject_id,)).fetchone()
                if not sub:
                    raise HTTPException(422,'Select active subjects only')
                names[paper.subject_id]=sub['name']
            sid=con.execute("""INSERT INTO exam_sessions(term_id,class_id,name,exam_date,term_label,class_name)
                    VALUES(?,?,?,?,?,?)""",(body.term_id,body.class_id,body.name.strip(),day,
                    term['academic_year']+' · '+term['name'],cls['name'])).lastrowid
            con.executemany('INSERT INTO exam_roster VALUES(?,?,?,?,?)',[(sid,*tuple(r)) for r in roster])
            con.executemany('INSERT INTO exam_papers(session_id,subject_id,subject,max_score) VALUES(?,?,?,?)',
                            [(sid,p.subject_id,names[p.subject_id],p.max_score) for p in body.papers])
            audit(con,user,'create',sid)
            return session_public(session_for(con,user,sid))
    except sqlite3.IntegrityError:
        raise HTTPException(409,'An examination with this name already exists in the selected form and term')


@router.get('/sessions/{sid}')
def get_session(sid:int,user=Depends(current_user)):
    with connect() as con:
        return details(con,user,session_for(con,user,sid))


@router.put('/sessions/{sid}/papers/{pid}/marks')
def save_marks(sid:int,pid:int,body:MarkSheet,user=Depends(current_user)):
    with connect() as con:
        con.execute('BEGIN IMMEDIATE')
        s=session_for(con,user,sid,staff=True)
        if s['status']!='Draft':
            raise HTTPException(409,'Reopen this examination before editing marks')
        paper=con.execute('SELECT max_score FROM exam_papers WHERE id=? AND session_id=?',(pid,sid)).fetchone()
        if not paper:
            raise HTTPException(404,'Paper not found')
        roster={r[0] for r in con.execute('SELECT student_id FROM exam_roster WHERE session_id=?',(sid,))}
        ids=[m.student_id for m in body.records]
        if len(ids)!=len(set(ids)) or not set(ids)<=roster:
            raise HTTPException(422,'Every learner must appear once and belong to the examination roster')
        for m in body.records:
            if m.status=='Scored':
                if m.score is None or m.score>paper['max_score']:
                    raise HTTPException(422,'Scored marks must be between 0 and the paper maximum')
            elif m.score is not None:
                raise HTTPException(422,'Absent or unmarked learners must not have a score')
        for m in body.records:
            if m.status=='Unmarked':
                con.execute('DELETE FROM exam_marks WHERE paper_id=? AND student_id=?',(pid,m.student_id))
            else:
                con.execute("""INSERT INTO exam_marks(paper_id,student_id,status,score) VALUES(?,?,?,?)
                    ON CONFLICT(paper_id,student_id) DO UPDATE SET status=excluded.status,score=excluded.score""",
                    (pid,m.student_id,m.status,m.score))
        audit(con,user,'mark_sheet_saved',sid)
        return details(con,user,s)


@router.post('/sessions/{sid}/submit')
def submit_session(sid:int,user=Depends(current_user)):
    with connect() as con:
        con.execute('BEGIN IMMEDIATE')
        s=session_for(con,user,sid,staff=True)
        if s['status']!='Draft':
            raise HTTPException(409,'Only draft examinations can be submitted')
        scale=bands(con)
        if not scale:
            raise HTTPException(409,'Ask the headteacher to configure a grading scale first')
        summary=details(con,user,s)['summary']
        if not summary['expected'] or summary['marked']!=summary['expected']:
            raise HTTPException(409,'Mark every learner in every paper, or explicitly mark them absent')
        con.execute("UPDATE exam_sessions SET status='Submitted',grade_snapshot=? WHERE id=?",(json.dumps(scale),sid))
        audit(con,user,'submit',sid)
        return session_public(session_for(con,user,sid))


@router.post('/sessions/{sid}/publish')
def publish_session(sid:int,user=Depends(current_user)):
    authorize(user,manager=True)
    with connect() as con:
        con.execute('BEGIN IMMEDIATE')
        s=session_for(con,user,sid,staff=True)
        if s['status']!='Submitted':
            raise HTTPException(409,'Only submitted examinations may be published')
        con.execute("UPDATE exam_sessions SET status='Published',published_at=CURRENT_TIMESTAMP WHERE id=?",(sid,))
        audit(con,user,'publish',sid)
        return session_public(session_for(con,user,sid))


@router.post('/sessions/{sid}/reopen')
def reopen_session(sid:int,user=Depends(current_user)):
    authorize(user,manager=True)
    with connect() as con:
        con.execute('BEGIN IMMEDIATE')
        s=session_for(con,user,sid,staff=True)
        if s['status']=='Draft':
            raise HTTPException(409,'This examination is already a draft')
        action='withdraw_publication' if s['status']=='Published' else 'return_for_correction'
        con.execute("UPDATE exam_sessions SET status='Draft',grade_snapshot=NULL,published_at=NULL WHERE id=?",(sid,))
        audit(con,user,action,sid)
        return session_public(session_for(con,user,sid))


@router.delete('/sessions/{sid}')
def delete_session(sid:int,user=Depends(current_user)):
    authorize(user,manager=True)
    with connect() as con:
        con.execute('BEGIN IMMEDIATE')
        s=session_for(con,user,sid,staff=True)
        if s['status']!='Draft':
            raise HTTPException(409,'Only draft examinations can be deleted')
        con.execute('DELETE FROM exam_sessions WHERE id=?',(sid,))
        audit(con,user,'delete_draft',sid)
        return {'ok':True}
