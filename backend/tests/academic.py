"""Academic catalogue, transactional attendance and scoped report integration tests."""
import unittest
from datetime import date, timedelta
import smoke
from app.modules.demo_timetable import SUBJECTS


class AcademicTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        smoke.SchoolTest.setUpClass()
        cls.tokens = {'admin': smoke.SchoolTest.token}
        for role in ('teacher','headteacher','student','parent','bursar'):
            code, data = smoke.SchoolTest.call('/auth/login', 'POST', {'username':role,'password':'tayob'})
            assert code == 200
            cls.tokens[role] = data['token']

    @classmethod
    def tearDownClass(cls):
        smoke.SchoolTest.tearDownClass()

    def call(self, role, path, method='GET', body=None):
        return smoke.SchoolTest.call(path, method, body, self.tokens[role])

    def test_catalogue(self):
        _, terms = self.call('admin','/records/terms')
        self.assertEqual(len(terms),1)
        term=terms[0]
        self.assertEqual(self.call('teacher','/records/terms','POST',{})[0],403)
        overlapping={k:term[k] for k in ('name','academic_year','start_date','end_date')}
        overlapping['name']='Overlap'
        self.assertEqual(self.call('headteacher','/records/terms','POST',overlapping)[0],409)
        new={**overlapping,'start_date':'2040-01-01','end_date':'2039-01-01'}
        self.assertEqual(self.call('admin','/records/terms','POST',new)[0],422)
        new['end_date']='2040-03-01'
        code,row=self.call('headteacher','/records/terms','POST',new)
        self.assertEqual(code,201)
        self.assertEqual(self.call('headteacher',f"/records/terms/{row['id']}",'DELETE')[0],200)
        _,subjects=self.call('teacher','/records/subjects')
        self.assertEqual({s['name'] for s in subjects},{name for name,_,_ in SUBJECTS})
        math=next(s for s in subjects if s['name']=='Mathematics')
        self.assertEqual(self.call('admin',f"/records/subjects/{math['id']}",'DELETE')[0],409)
        self.assertEqual(self.call('admin','/records/subjects','POST',{'name':'mathematics','status':'Active'})[0],409)
        code,subject=self.call('headteacher','/records/subjects','POST',{'name':'Economics','status':'Active','code':'Econ'})
        self.assertEqual(code,201)
        assessment={'student_id':1,'subject':'Unconfigured','assessment':'Test','score':5,'max_score':10,'date':date.today().isoformat()}
        self.assertEqual(self.call('teacher','/records/exams','POST',assessment)[0],422)
        assessment['subject']='Economics'
        code,exam=self.call('teacher','/records/exams','POST',assessment)
        self.assertEqual(code,201)
        self.assertEqual(self.call('admin',f"/records/subjects/{subject['id']}",'PUT',{'name':'Renamed','status':'Active'})[0],409)
        self.assertEqual(self.call('teacher',f"/records/exams/{exam['id']}",'DELETE')[0],200)
        self.assertEqual(self.call('admin',f"/records/subjects/{subject['id']}",'DELETE')[0],200)

    def test_register_permissions_and_atomic_write(self):
        day=(date.today()+timedelta(days=1)).isoformat()
        route=f'/academic/register?class_id=1&date={day}'
        code,reg=self.call('teacher',route)
        self.assertEqual(code,200)
        self.assertEqual({r['student_id'] for r in reg['records']},{1,5,9})
        self.assertTrue(all(r['status'] is None for r in reg['records']))
        for role in ('student','parent','bursar'):
            self.assertEqual(self.call(role,route)[0],403)
            self.assertEqual(self.call(role,'/academic/register','PUT',{'class_id':1,'date':day,'records':[{'student_id':1,'status':'Present'}]})[0],403)
        self.assertEqual(self.call('teacher',f'/academic/register?class_id=3&date={day}')[0],404)
        body={'class_id':1,'date':day,'records':[{'student_id':1,'status':'Present'},{'student_id':3,'status':'Absent'}]}
        self.assertEqual(self.call('teacher','/academic/register','PUT',body)[0],422)
        self.assertTrue(all(r['status'] is None for r in self.call('teacher',route)[1]['records']))
        body['records'][1]['student_id']=1
        self.assertEqual(self.call('teacher','/academic/register','PUT',body)[0],422)
        body['records'][1]['student_id']=5
        body['records'][1]['status']='Invalid'
        self.assertEqual(self.call('teacher','/academic/register','PUT',body)[0],422)
        body['records'][1]['status']='Late'
        self.assertEqual(self.call('teacher','/academic/register','PUT',body)[0],200)
        body['records'][0]['status']='Excused'
        self.assertEqual(self.call('teacher','/academic/register','PUT',body)[0],200)
        actual={r['student_id']:r['status'] for r in self.call('teacher',route)[1]['records']}
        self.assertEqual(actual,{1:'Excused',5:'Late',9:None})
        self.assertEqual(self.call('teacher','/academic/register','PUT',body)[0],200)
        _,attendance=self.call('teacher','/records/attendance')
        self.assertEqual(len([a for a in attendance if a['date']==day and a['student_id']==1]),1)

    def test_report_calculation_and_scope(self):
        term=self.call('admin','/records/terms')[1][0]
        route=f"/academic/report?student_id=1&term_id={term['id']}"
        for role in ('admin','headteacher','teacher','student','parent'):
            code,r=self.call(role,route)
            self.assertEqual(code,200)
            self.assertEqual(r['student']['id'],1)
            self.assertEqual(r['subjects'][0]['subject'],'Mathematics')
            self.assertEqual(r['overall_percentage'],58)
            self.assertEqual(r['attendance']['marked_days'],sum(r['attendance'][s] for s in ('Present','Late','Absent','Excused')))
        self.assertEqual(self.call('bursar',route)[0],403)
        for role in ('student','parent','teacher'):
            self.assertEqual(self.call(role,route.replace('student_id=1','student_id=3'))[0],404)
        self.assertEqual(self.call('admin',route.replace(f"term_id={term['id']}",'term_id=99999'))[0],404)
        body={'name':'Empty term','academic_year':'2042','start_date':'2042-01-01','end_date':'2042-03-31'}
        code,empty=self.call('admin','/records/terms','POST',body)
        self.assertEqual(code,201)
        _,report=self.call('student',f"/academic/report?student_id=1&term_id={empty['id']}")
        self.assertEqual(report['subjects'],[])
        self.assertIsNone(report['overall_percentage'])
        self.assertIsNone(report['attendance']['percentage'])
        self.assertEqual(self.call('admin',f"/records/terms/{empty['id']}",'DELETE')[0],200)

if __name__=='__main__': unittest.main()
