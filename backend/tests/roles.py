"""Authorization regression checks, including attempts to bypass client controls."""
import unittest
import smoke

class RoleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        smoke.SchoolTest.setUpClass()
        cls.tokens={}
        for role in ('admin','headteacher','teacher','bursar','student','parent'):
            status,data=smoke.SchoolTest.call('/auth/login','POST',{'username':role,'password':'tayob','portal':role})
            assert status==200,(role,data)
            cls.tokens[role]=data['token']
    @classmethod
    def tearDownClass(cls): smoke.SchoolTest.tearDownClass()
    def call(self,role,path,method='GET',body=None):return smoke.SchoolTest.call(path,method,body,self.tokens[role])
    def test_portal_mismatch_is_denied(self):
        status,_=smoke.SchoolTest.call('/auth/login','POST',{'username':'student','password':'tayob','portal':'admin'})
        self.assertEqual(status,403)
        status,_=smoke.SchoolTest.call('/auth/login','POST',{'username':'admin','password':'wrong','portal':'admin'})
        self.assertEqual(status,401)
        status,_=smoke.SchoolTest.call('/auth/login','POST',{'username':'teacher','password':'tayob','portal':'unknown'})
        self.assertEqual(status,422)
    def test_catalog_permissions(self):
        expected={'admin':27,'headteacher':25,'teacher':11,'bursar':5,'student':12,'parent':12}
        for role,count in expected.items():
            code,modules=self.call(role,'/modules');self.assertEqual(code,200);self.assertEqual(len(modules),count)
            if role in ('student','parent'):self.assertEqual({m['slug'] for m in modules if m['can_write']},{'assignment_submissions'} if role=='student' else set())
            if role!='admin':self.assertNotIn('accounts',{m['slug'] for m in modules})
    def test_teacher_class_scope(self):
        _,students=self.call('teacher','/records/students')
        self.assertEqual(len(students),6)
        self.assertEqual({r['class_id'] for r in students},{1,2})
        self.assertTrue(all('phone' not in r for r in students))
        self.assertEqual(self.call('teacher','/records/fees')[0],403)
        _,dashboard=self.call('teacher','/dashboard')
        self.assertEqual(dashboard['students'],6);self.assertNotIn('fees',dashboard);self.assertNotIn('staff',dashboard)
        _,staff=self.call('teacher','/records/staff');self.assertTrue(all(set(s)=={'id','name'} for s in staff))
    def test_teacher_write_scope(self):
        data={'student_id':3,'subject':'Mathematics','assessment':'Test','score':5,'max_score':10,'date':'2026-12-30'}
        self.assertEqual(self.call('teacher','/records/exams','POST',data)[0],404)
        data['student_id']=1
        status,row=self.call('teacher','/records/exams','POST',data); self.assertEqual(status,201);uid=row['id']
        data['student_id']=3
        self.assertEqual(self.call('teacher',f'/records/exams/{uid}','PUT',data)[0],404)
        self.assertEqual(self.call('teacher','/records/exams/3','DELETE')[0],404)
        self.assertEqual(self.call('teacher',f'/records/exams/{uid}','DELETE')[0],200)
    def test_family_isolation(self):
        for role,ids in [('student',{1}),('parent',{1,2})]:
            for slug in ('attendance','fees','exams'):
                code,rows=self.call(role,'/records/'+slug)
                self.assertEqual(code,200);self.assertEqual({r['student_id'] for r in rows},ids)
                self.assertEqual(self.call(role,'/records/'+slug,'POST',{})[0],403)
            _,students=self.call(role,'/records/students');self.assertEqual({x['id'] for x in students},ids)
            _,dashboard=self.call(role,'/dashboard');self.assertNotIn('staff',dashboard);self.assertNotIn('class_sizes',dashboard)
            self.assertEqual(dashboard['students'],len(ids))
            self.assertEqual(self.call(role,'/records/accounts')[0],403)
    def test_bursar_and_headteacher(self):
        self.assertEqual(self.call('bursar','/records/exams')[0],403)
        self.assertEqual(self.call('bursar','/records/students','DELETE',{})[0],405)
        data={'student_id':1,'term':'AUTH TEST','amount_due':100,'amount_paid':40,'due_date':'2026-12-30'}
        self.assertEqual(self.call('headteacher','/records/fees','POST',data)[0],403)
        self.assertEqual(self.call('bursar','/records/fees','POST',data)[0],422)
        data['amount_paid']=0
        code,row=self.call('bursar','/records/fees','POST',data);self.assertEqual(code,201)
        self.assertEqual(self.call('bursar',f"/records/fees/{row['id']}",'DELETE')[0],200)
        self.assertEqual(self.call('bursar','/records/students/1','DELETE')[0],403)
    def test_account_lifecycle(self):
        data={'username':'parent_test','role':'parent','status':'Active','class_ids':[],'student_ids':[3,4],'password':'StrongTest!123'}
        self.assertEqual(self.call('headteacher','/records/accounts','POST',data)[0],403)
        code,result=self.call('admin','/records/accounts','POST',data);self.assertEqual(code,201);uid=result['id']
        self.assertNotIn('password',result);self.assertNotIn('password_hash',result)
        _,login=smoke.SchoolTest.call('/auth/login','POST',{'username':data['username'],'password':data['password']});token=login['token']
        code,rows=smoke.SchoolTest.call('/records/students',token=token);self.assertEqual({r['id'] for r in rows},{3,4})
        data['student_ids']=[5];data['password']=''
        self.assertEqual(self.call('admin',f'/records/accounts/{uid}','PUT',data)[0],200)
        self.assertEqual(smoke.SchoolTest.call('/dashboard',token=token)[0],401)
        _,new=smoke.SchoolTest.call('/auth/login','POST',{'username':data['username'],'password':'StrongTest!123'})
        self.assertEqual({r['id'] for r in smoke.SchoolTest.call('/records/students',token=new['token'])[1]},{5})
        data['status']='Inactive'
        self.assertEqual(self.call('admin',f'/records/accounts/{uid}','PUT',data)[0],200)
        self.assertEqual(smoke.SchoolTest.call('/dashboard',token=new['token'])[0],401)
        self.assertEqual(smoke.SchoolTest.call('/auth/login','POST',{'username':data['username'],'password':'StrongTest!123'})[0],401)
        self.assertEqual(self.call('admin',f'/records/accounts/{uid}','DELETE')[0],405)
    def test_account_validation_and_admin_protection(self):
        invalid={'username':'invalid','role':'student','status':'Active','class_ids':[],'student_ids':[1,2],'password':'StrongTest!123'}
        self.assertEqual(self.call('admin','/records/accounts','POST',invalid)[0],422)
        invalid['student_ids']=[999999];self.assertEqual(self.call('admin','/records/accounts','POST',invalid)[0],409)
        invalid.update(username='admin',role='teacher',class_ids=[1],student_ids=[],password='')
        self.assertEqual(self.call('admin','/records/accounts/1','PUT',invalid)[0],409)
    def test_password_change(self):
        data={'username':'password_test','role':'headteacher','status':'Active','class_ids':[],'student_ids':[],'password':'FirstPassword123!'}
        code,_=self.call('admin','/records/accounts','POST',data);self.assertEqual(code,201)
        _,login=smoke.SchoolTest.call('/auth/login','POST',{'username':data['username'],'password':data['password']})
        body={'current_password':data['password'],'new_password':'SecondPassword123!'}
        self.assertEqual(smoke.SchoolTest.call('/auth/password','POST',body,login['token'])[0],200)
        self.assertEqual(smoke.SchoolTest.call('/dashboard',token=login['token'])[0],401)
        self.assertEqual(smoke.SchoolTest.call('/auth/login','POST',{'username':data['username'],'password':data['password']})[0],401)
        self.assertEqual(smoke.SchoolTest.call('/auth/login','POST',{'username':data['username'],'password':body['new_password']})[0],200)
if __name__=='__main__':unittest.main()
