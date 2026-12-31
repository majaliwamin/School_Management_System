"""Management summaries from existing authorized academic and operational data."""
from collections import defaultdict
from fastapi import APIRouter, Depends, HTTPException
from ..auth import current_user
from ..db import connect
from ..settings_store import current_calendar

router=APIRouter(prefix='/api/insights',tags=['Management insights'])

def guard(user):
    if user['role'] not in ('admin','headteacher'):
        raise HTTPException(403,'School management access is required')

@router.get('/workload')
def workload(user=Depends(current_user)):
    guard(user)
    with connect() as con:
        term=current_calendar(con)['active_term']
        allocations=defaultdict(int)
        if term:
            for r in con.execute('SELECT teacher_id,SUM(target_periods) total FROM teacher_assignments WHERE term_id=? GROUP BY teacher_id',(term['id'],)):
                allocations[r['teacher_id']]=r['total']
        lessons=defaultdict(list)
        for r in con.execute('SELECT teacher_id,subject,start_time,end_time FROM timetable'):
            lessons[r['teacher_id']].append(r)
        result=[]
        for r in con.execute("SELECT id,name FROM staff WHERE role IN ('Teacher','Headteacher') AND status='Active' ORDER BY name"):
            actual=lessons[r['id']]
            minutes=sum((int(l['end_time'][:2])*60+int(l['end_time'][3:]))-(int(l['start_time'][:2])*60+int(l['start_time'][3:])) for l in actual)
            target=allocations.get(r['id'])
            result.append({'teacher':r['name'],'scheduled_periods':len(actual),'minutes':minutes,'target_periods':target,
                           'difference':len(actual)-target if target is not None else None,'subjects':', '.join(sorted({l['subject'] for l in actual}))})
        return {'term':term,'teachers':result}

@router.get('/performance')
def performance(user=Depends(current_user)):
    guard(user)
    with connect() as con:
        sessions=[]
        for s in con.execute("SELECT id,name,class_name,exam_date,term_label FROM exam_sessions WHERE status='Published' ORDER BY exam_date DESC,id DESC"):
            pupils=defaultdict(list); subjects=defaultdict(list)
            for r in con.execute('''SELECT r.student_id,r.admission_no,r.first_name,r.last_name,p.subject,p.max_score,m.score,m.status
                FROM exam_roster r JOIN exam_papers p ON p.session_id=r.session_id
                LEFT JOIN exam_marks m ON m.paper_id=p.id AND m.student_id=r.student_id WHERE r.session_id=?''',(s['id'],)):
                pupils[r['student_id']].append(r)
                if r['status']=='Scored':subjects[r['subject']].append(100*r['score']/r['max_score'])
            ranks=[]
            for items in pupils.values():
                if any(x['status']!='Scored' for x in items):continue
                r=items[0]
                ranks.append({'learner':r['first_name']+' '+r['last_name'],'admission_no':r['admission_no'],
                    'percentage':round(100*sum(x['score'] for x in items)/sum(x['max_score'] for x in items),2)})
            ranks.sort(key=lambda x:(-x['percentage'],x['admission_no']))
            prev=None;rank=0
            for i,r in enumerate(ranks,1):
                if r['percentage']!=prev:rank=i;prev=r['percentage']
                r['rank']=rank
            sessions.append({**dict(s),'roster_count':len(pupils),'ranked_count':len(ranks),
              'mean':round(sum(r['percentage'] for r in ranks)/len(ranks),2) if ranks else None,
              'subjects':[{'subject':name,'scored':len(values),'mean':round(sum(values)/len(values),2)} for name,values in sorted(subjects.items())],
              'rankings':ranks})
        return sessions
