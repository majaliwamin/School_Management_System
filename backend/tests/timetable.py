"""Scheduling regression test: UI restructure must not change data or role boundaries."""
import unittest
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
    def test_01_existing_timetable_preserved_and_scoped(self):
        code,rows=self.call('admin')
        self.assertEqual(code,200);self.assertEqual(len(rows),15)
        self.assertEqual({r['day'] for r in rows},{'Monday','Tuesday','Wednesday','Thursday','Friday'})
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
        row={'class_id':4,'teacher_id':2,'subject':'Biology','day':'Monday','start_time':'08:45','end_time':'09:00','room':'C01'}
        # Boundary-touching lessons do not overlap.
        code,created=self.call('headteacher',method='POST',data=row)
        self.assertEqual(code,201,created);rid=created['id']
        try:
            for patch in [
                {'class_id':1,'teacher_id':2,'start_time':'08:30','end_time':'08:40'}, # class overlap
                {'teacher_id':3,'start_time':'08:30','end_time':'08:40'}, # teacher overlap
                {'teacher_id':2,'start_time':'08:30','end_time':'08:40','room':'A01'}, # room overlap
            ]:
                code,detail=self.call('admin',method='POST',data={**row,**patch})
                self.assertEqual(code,409,detail)
            code,result=self.call('admin',f'/records/timetable/{rid}','PUT',{**row,'day':'Friday','end_time':'08:55'})
            self.assertEqual(code,200,result);self.assertEqual(result['day'],'Friday')
            self.assertEqual(self.call('admin',f'/records/timetable/{rid}','PUT',{**row,'end_time':'08:00'})[0],422)
            self.assertEqual(self.call('student',f'/records/timetable/{rid}','DELETE')[0],403)
        finally:
            self.assertEqual(self.call('admin',f'/records/timetable/{rid}','DELETE')[0],200)
        self.assertEqual(len(self.call('admin')[1]),15)

if __name__=='__main__':unittest.main()
