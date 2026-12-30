"""Scheduling regression test: UI restructure must not change data or role boundaries."""
import unittest
from collections import Counter
from itertools import combinations
from pathlib import Path
import tempfile
from unittest.mock import patch
from app.modules.demo_timetable import DAYS,SUBJECTS,WEEKLY_LOAD,TEACHING_PERIODS,MARKER,COLUMNS,normalized_room
from app import db
from app.settings_store import DEMO_PERIODS, init_demo_periods
import smoke

class TimetableTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        smoke.SchoolTest.setUpClass()
        cls.tokens={'admin':smoke.SchoolTest.token}
        for role in ('headteacher','teacher','student','parent','bursar'):
            code,body=smoke.SchoolTest.call('/auth/login','POST',{'username':role,'password':'tayob','portal':role})
            assert code==200
            cls.tokens[role]=body['token']
    @classmethod
    def tearDownClass(cls):smoke.SchoolTest.tearDownClass()
    def call(self,role,path='/records/timetable',method='GET',data=None):
        return smoke.SchoolTest.call(path,method,data,self.tokens[role])
    def test_01_full_timetable_no_conflicts_and_scoped(self):
        code,rows=self.call('admin')
        self.assertEqual(code,200);self.assertEqual(len(rows),140)
        self.assertEqual({r['day'] for r in rows},{'Monday','Tuesday','Wednesday','Thursday','Friday'})
        self.assertEqual(Counter(r['class_id'] for r in rows),{1:35,2:35,3:35,4:35})
        self.assertEqual(Counter(r['day'] for r in rows),{d:28 for d in DAYS})
        codes={name:code for name,code,_ in SUBJECTS}
        for cid in range(1,5):
            form_rows=[r for r in rows if r['class_id']==cid]
            self.assertEqual(Counter(codes[r['subject']] for r in form_rows),WEEKLY_LOAD)
            self.assertEqual({(r['day'],r['start_time'],r['end_time']) for r in form_rows},
                             {(d,s,e) for d in DAYS for s,e in TEACHING_PERIODS})
        for a,b in combinations(rows,2):
            if a['day']==b['day'] and a['start_time']<b['end_time'] and a['end_time']>b['start_time']:
                self.assertNotEqual(a['class_id'],b['class_id'])
                self.assertNotEqual(a['teacher_id'],b['teacher_id'])
                self.assertNotEqual(normalized_room(a['room']),normalized_room(b['room']))
        _,catalogue=self.call('admin','/records/subjects')
        self.assertEqual({s['name']:s['code'] for s in catalogue},{name:code for name,code,_ in SUBJECTS})
        _,staff=self.call('admin','/records/staff')
        teacher_by_id={r['id']:r['staff_no'] for r in staff}
        assigned={n:no for n,_,no in SUBJECTS}
        self.assertTrue(all(teacher_by_id[r['teacher_id']]==assigned[r['subject']] for r in rows))

        code,forms=self.call('admin','/records/classes')
        self.assertEqual({r['name'] for r in forms},{'Form 1','Form 2','Form 3','Form 4'})
        for role,ids in [('student',{1}),('parent',{1,2}),('teacher',{1,2})]:
            code,rows=self.call(role)
            self.assertEqual(code,200);self.assertEqual({r['class_id'] for r in rows},ids)
            self.assertEqual(self.call(role,method='POST',data={})[0],403)
        self.assertEqual(self.call('bursar')[0],403)
    def test_period_template_is_accessible_and_preserves_configured_periods(self):
        _, defaults=self.call('teacher','/operations/defaults')
        self.assertEqual([(p['name'],p['start_time'],p['end_time']) for p in defaults['periods']],list(DEMO_PERIODS))
        self.assertEqual(self.call('teacher','/operations/periods','PUT',{'periods':[]})[0],403)
        # Existing custom settings and deliberate removal are not overwritten on boot.
        import tempfile
        from pathlib import Path
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as temp,patch.object(db,'DB',Path(temp)/'demo.db'):
            db.init_db()
            with db.connect() as con:
                con.execute('DELETE FROM school_periods')
                con.execute("INSERT INTO school_periods(name,start_time,end_time) VALUES('Custom','07:30','08:00')")
                init_demo_periods(con)
                self.assertEqual([r['name'] for r in con.execute('SELECT name FROM school_periods')],['Custom'])
                con.execute('DELETE FROM school_periods')
                init_demo_periods(con)
                self.assertEqual(con.execute('SELECT COUNT(*) FROM school_periods').fetchone()[0],0)
    def test_02_clash_checks_and_valid_add_edit_delete(self):
        row={'class_id':4,'teacher_id':2,'subject':'Biology','day':'Monday','start_time':'08:45','end_time':'09:00','room':'Block A · 01'}
        # Boundary-touching lessons do not overlap.
        code,created=self.call('headteacher',method='POST',data=row)
        self.assertEqual(code,201,created);rid=created['id']
        try:
            for patch in [
                {'class_id':4,'teacher_id':3,'room':'Other room','start_time':'08:50','end_time':'08:55'}, # class only
                {'class_id':1,'teacher_id':2,'room':'Other room','start_time':'08:50','end_time':'08:55'}, # teacher only
                {'class_id':1,'teacher_id':3,'room':'a01','start_time':'08:50','end_time':'08:55'}, # room alias only
                {'class_id':1,'teacher_id':3,'room':'  BLOCK A · 01  ','start_time':'08:50','end_time':'08:55'}, # case/space
            ]:
                code,detail=self.call('admin',method='POST',data={**row,**patch})
                self.assertEqual(code,409,detail)
            code,result=self.call('admin',f'/records/timetable/{rid}','PUT',{**row,'day':'Friday','end_time':'08:55'})
            self.assertEqual(code,200,result);self.assertEqual(result['day'],'Friday')
            self.assertEqual(self.call('admin',f'/records/timetable/{rid}','PUT',{**row,'end_time':'08:00'})[0],422)
            self.assertEqual(self.call('student',f'/records/timetable/{rid}','DELETE')[0],403)
        finally:
            self.assertEqual(self.call('admin',f'/records/timetable/{rid}','DELETE')[0],200)
        self.assertEqual(len(self.call('admin')[1]),140)

class DemoScheduleMigrationTests(unittest.TestCase):
    def test_upgrade_legacy_demo_once_preserves_user_edits(self):
        with tempfile.TemporaryDirectory() as temp,patch.object(db,'DB',Path(temp)/'demo.db'):
            db.init_db()
            with db.connect() as con:
                con.execute('DELETE FROM timetable')
                con.execute('DELETE FROM app_meta WHERE key=?',(MARKER,))
                legacy=[(cid,subject,tid,day,start,end,room) for day in DAYS for cid,subject,tid,start,end,room in [
                    (1,'Mathematics',3,'08:00','08:45','A01'),
                    (2,'Biology',2,'09:00','09:45','Lab'),
                    (3,'English',4,'10:00','10:45','B01')]]
                con.executemany('INSERT INTO timetable('+','.join(COLUMNS)+') VALUES(?,?,?,?,?,?,?)',legacy)
                marks=[tuple(r) for r in con.execute('SELECT * FROM exams ORDER BY id')]
            db.init_db()
            with db.connect() as con:
                self.assertEqual(con.execute('SELECT COUNT(*) FROM timetable').fetchone()[0],140)
                self.assertEqual(con.execute('SELECT value FROM app_meta WHERE key=?',(MARKER,)).fetchone()[0],'seeded')
                self.assertEqual([tuple(r) for r in con.execute('SELECT * FROM exams ORDER BY id')],marks)
                con.execute('DELETE FROM timetable WHERE id=(SELECT min(id) FROM timetable)')
            db.init_db()
            with db.connect() as con:
                self.assertEqual(con.execute('SELECT COUNT(*) FROM timetable').fetchone()[0],139)
    def test_custom_lessons_are_not_replaced(self):
        with tempfile.TemporaryDirectory() as temp,patch.object(db,'DB',Path(temp)/'demo.db'):
            db.init_db()
            with db.connect() as con:
                con.execute('DELETE FROM timetable')
                con.execute('DELETE FROM app_meta WHERE key=?',(MARKER,))
                con.execute("INSERT INTO timetable(class_id,subject,teacher_id,day,start_time,end_time,room) VALUES(1,'Mathematics',3,'Monday','07:00','07:45','Custom')")
            db.init_db()
            with db.connect() as con:
                self.assertEqual([tuple(r) for r in con.execute('SELECT start_time,room FROM timetable')],[('07:00','Custom')])
                self.assertEqual(con.execute('SELECT value FROM app_meta WHERE key=?',(MARKER,)).fetchone()[0],'skipped_custom')
    def test_production_never_seeds_timetable(self):
        import os
        with tempfile.TemporaryDirectory() as temp,patch.object(db,'DB',Path(temp)/'prod.db'),patch.dict(os.environ,{'SMS_DEMO_MODE':'0','SMS_ADMIN_PASSWORD':'ProductionTest!2026'}):
            db.init_db()
            with db.connect() as con:
                self.assertEqual(con.execute('SELECT COUNT(*) FROM timetable').fetchone()[0],0)
                self.assertIsNone(con.execute('SELECT value FROM app_meta WHERE key=?',(MARKER,)).fetchone())

if __name__=='__main__':unittest.main()
