"""Regression for the consolidated operational extensions, using a disposable school."""
from datetime import date,timedelta
import unittest
import smoke

class ExtensionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        smoke.SchoolTest.setUpClass()
        cls.tokens={'admin':smoke.SchoolTest.token}
        for role in ('teacher','student','parent','headteacher','bursar'):
            status,result=smoke.SchoolTest.call('/auth/login','POST',{'username':role,'password':'tayob','portal':role})
            assert status==200,(role,result)
            cls.tokens[role]=result['token']
    @classmethod
    def tearDownClass(cls):smoke.SchoolTest.tearDownClass()
    def request(self,path,method='GET',data=None,role='admin',expected=200):
        code,result=smoke.SchoolTest.call(path,method,data,self.tokens[role])
        self.assertEqual(code,expected,(path,result))
        return result
    def add(self,slug,body,role='admin',expected=201):
        return self.request('/records/'+slug,'POST',body,role,expected)

    def test_boarding_capacity_and_loan_integrity(self):
        dorm=self.add('dormitories',{'name':'Test House','capacity':1})
        entry={'student_id':1,'dormitory_id':dorm['id'],'bed':'A1','start_date':'2026-12-28','status':'Active'}
        self.add('boarding',entry)
        self.add('boarding',{**entry,'student_id':2},expected=409)
        self.add('boarding',{**entry,'student_id':2,'bed':'A2'},expected=409)
        self.add('boarding_roll',{'student_id':1,'date':'2026-12-29','session':'Evening','status':'Present'})
        self.add('boarding_roll',{'student_id':2,'date':'2026-12-29','session':'Evening','status':'Present'},expected=422)
        self.request('/records/boarding',role='student',expected=403)
        copy=self.add('library_copies',{'name':'Fictional book','accession':'TEST-LIB-01','author':'','status':'Available'})
        loan={'copy_id':copy['id'],'student_id':1,'loan_date':'2026-12-28','due_date':'2027-01-10'}
        r=self.add('library_loans',loan)
        self.add('library_loans',{**loan,'student_id':2},expected=409)
        self.request('/records/library_loans/'+str(r['id']),'PUT',{**loan,'returned_date':'2027-01-02'})
        self.add('library_loans',{**loan,'student_id':2})
        self.request('/records/library_loans/'+str(r['id']),'DELETE',expected=405)

    def test_class_content_and_submissions(self):
        today=date.today().isoformat()
        base={'name':'Class notice','date':today,'message':'Test only'}
        own=self.add('notices',{**base,'class_id':1})
        other=self.add('notices',{**base,'class_id':4})
        school=self.add('notices',{'name':'All forms','date':today,'message':'Test only'})
        future=self.add('notices',{**base,'date':(date.today()+timedelta(days=3)).isoformat(),'class_id':1})
        got={r['id'] for r in self.request('/records/notices',role='student')}
        self.assertTrue({own['id'],school['id']}<=got);self.assertFalse({other['id'],future['id']}&got)
        self.add('notices',base,role='student',expected=403)
        subject=self.request('/records/subjects')[0]['id']
        task=self.add('learning_tasks',{'name':'Test exercise','class_id':1,'subject_id':subject,'kind':'Assignment','instructions':'Short response','due_date':'2027-01-10'})
        self.add('assignment_submissions',{'task_id':task['id'],'student_id':2,'answer':'Unauthorized'},role='student',expected=404)
        self.add('assignment_submissions',{'task_id':task['id'],'student_id':1,'answer':'Test response'},role='student')
        self.assertEqual(len(self.request('/records/assignment_submissions',role='teacher')),1)
        self.request('/records/assignment_submissions',role='bursar',expected=403)

    def test_finance_visibility_and_workload(self):
        term=self.request('/records/terms')[0]['id']
        self.add('budget_lines',{'term_id':term,'name':'Test budget','planned':4500.35},role='bursar')
        self.request('/records/payroll_plans',role='headteacher',expected=403)
        staff=self.request('/records/staff')
        teacher=next(x for x in staff if x['role']=='Teacher')
        self.add('payroll_plans',{'staff_id':teacher['id'],'month':'2027-01-01','gross':100,'deductions':101},expected=422)
        self.add('payroll_plans',{'staff_id':teacher['id'],'month':'2027-01-01','gross':100,'deductions':10})
        self.request('/records/payroll_plans',role='bursar',expected=403)
        subjects=self.request('/records/subjects')
        self.add('teacher_assignments',{'teacher_id':teacher['id'],'class_id':1,'subject_id':subjects[0]['id'],'term_id':term,'target_periods':5})
        workload=self.request('/insights/workload')
        self.assertGreater(sum(x['scheduled_periods'] for x in workload['teachers']),0)
        self.request('/insights/workload',role='teacher',expected=403)
        results=self.request('/insights/performance')
        self.assertTrue(results);self.assertTrue(all(x['ranked_count']<=x['roster_count'] for x in results))
        self.request('/insights/performance',role='student',expected=403)
        lesson=self.request('/records/timetable')[0]
        day=date(2027,1,4)+timedelta(days=['Monday','Tuesday','Wednesday','Thursday','Friday'].index(lesson['day']))
        self.add('substitutions',{'lesson_id':lesson['id'],'date':day.isoformat(),'substitute_id':lesson['teacher_id']},expected=422)

if __name__=='__main__':unittest.main()
