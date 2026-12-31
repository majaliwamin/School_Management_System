"""Class attendance and term reports, using the same permissions and source records."""
from datetime import date
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, ConfigDict
from ..auth import current_user
from ..db import connect
from ..settings_store import historical_form
from ..school import profile
from ..permissions import require, check_row

router = APIRouter(prefix='/api/academic', tags=['Academic operations'])
STATUSES = ('Present', 'Absent', 'Late', 'Excused')


class Mark(BaseModel):
    model_config = ConfigDict(extra='forbid')
    student_id: int = Field(gt=0, strict=True)
    status: str
    note: str = Field(default='', max_length=250)


class ExpectedMark(BaseModel):
    model_config = ConfigDict(extra="forbid")
    student_id: int = Field(gt=0, strict=True)
    status: str | None = None
    note: str = Field(default="", max_length=250)


class Register(BaseModel):
    model_config = ConfigDict(extra='forbid')
    class_id: int = Field(gt=0, strict=True)
    date: date
    records: list[Mark] = Field(min_length=1, max_length=1000)
    expected: list[ExpectedMark] | None = Field(default=None,max_length=1000)


def register_rows(con, class_id, day):
    return [dict(r) for r in con.execute(
        """SELECT s.id student_id,s.admission_no,s.first_name,s.last_name,
                  a.status,a.note
           FROM students s LEFT JOIN attendance a ON s.id=a.student_id AND a.date=?
           WHERE s.class_id=? AND s.status='Active'
           ORDER BY s.last_name,s.first_name,s.id""", (day, class_id))]


@router.get('/register')
def get_register(class_id: int, date: date, user=Depends(current_user)):
    require(user, 'attendance', True)
    with connect() as con:
        check_row(con, user, 'classes', class_id)
        return {'class_id': class_id, 'date': date.isoformat(),
                'records': register_rows(con, class_id, date.isoformat())}


@router.put('/register')
def save_register(body: Register, user=Depends(current_user)):
    require(user, 'attendance', True)
    day = body.date.isoformat()
    with connect() as con:
        con.execute('BEGIN IMMEDIATE')
        check_row(con, user, 'classes', body.class_id)
        roster = {r['student_id'] for r in register_rows(con, body.class_id, day)}
        ids = [r.student_id for r in body.records]
        if len(ids) != len(set(ids)):
            raise HTTPException(422, 'Duplicate student in register')
        if not set(ids) <= roster:
            raise HTTPException(422, 'Every student must be active and belong to this class')
        if any(r.status not in STATUSES for r in body.records):
            raise HTTPException(422, 'Invalid attendance status')
        if body.expected is not None:
            baseline={r.student_id:r for r in body.expected}
            if set(baseline)!=set(ids) or len(baseline)!=len(body.expected):
                raise HTTPException(422,'Offline draft must include the original state of each changed mark')
            current={r['student_id']:r for r in register_rows(con,body.class_id,day)}
            for mark in body.records:
                old=baseline[mark.student_id]; now=current[mark.student_id]
                # A retried, already-applied change is idempotent; competing edits are not overwritten.
                pair=(now['status'],now['note'] or '')
                if pair!=(old.status,old.note) and pair!=(mark.status,mark.note.strip()):
                    raise HTTPException(409,'Attendance changed since the draft was saved. Review the current register before editing.')
        for mark in body.records:
            existing = con.execute('SELECT id,status,note FROM attendance WHERE student_id=? AND date=?',
                                   (mark.student_id, day)).fetchone()
            note = mark.note.strip()
            if existing and existing['status'] == mark.status and (existing['note'] or '') == note:
                continue
            if existing:
                con.execute('UPDATE attendance SET status=?,note=? WHERE id=?', (mark.status, note, existing['id']))
                rid, action = existing['id'], 'update'
            else:
                rid = con.execute('INSERT INTO attendance(student_id,date,status,note) VALUES(?,?,?,?)',
                                  (mark.student_id, day, mark.status, note)).lastrowid
                action = 'create'
            con.execute('INSERT INTO audit_log(actor,action,module,record_id) VALUES(?,?,?,?)',
                        (user['username'], action, 'attendance', rid))
        return {'class_id': body.class_id, 'date': day,
                'records': register_rows(con, body.class_id, day)}


@router.get('/report')
def report(student_id: int, term_id: int, user=Depends(current_user)):
    require(user, 'exams')
    require(user, 'attendance')
    with connect() as con:
        check_row(con, user, 'students', student_id)
        term = con.execute('SELECT * FROM terms WHERE id=?', (term_id,)).fetchone()
        if not term:
            raise HTTPException(404, 'Academic term not found')
        learner = dict(con.execute("""SELECT s.id,s.admission_no,s.first_name,s.last_name,c.name class_name
                                      FROM students s JOIN classes c ON c.id=s.class_id WHERE s.id=?""",
                                   (student_id,)).fetchone())
        original_form=historical_form(con,student_id,term['academic_year'])
        if original_form: learner['class_name']=original_form
        args = (student_id, term['start_date'], term['end_date'])
        subjects = [dict(r) for r in con.execute("""SELECT subject,COUNT(*) assessments,
                 SUM(score) score,SUM(max_score) max_score FROM exams
                 WHERE student_id=? AND date BETWEEN ? AND ? GROUP BY subject ORDER BY subject""", args)]
        for s in subjects:
            s['percentage'] = round(s['score'] / s['max_score'] * 100, 2)
        attendance = {status: 0 for status in STATUSES}
        for r in con.execute("""SELECT status,COUNT(*) count FROM attendance
                                WHERE student_id=? AND date BETWEEN ? AND ? GROUP BY status""", args):
            attendance[r['status']] = r['count']
        total_marks = sum(s['max_score'] for s in subjects)
        days = sum(attendance.values())
        return {'school': profile(), 'student': learner, 'term': dict(term), 'subjects': subjects,
                'overall_percentage': round(sum(s['score'] for s in subjects)/total_marks*100, 2) if total_marks else None,
                'attendance': {**attendance, 'marked_days': days,
                               'percentage': round((attendance['Present']+attendance['Late'])/days*100, 2) if days else None}}
