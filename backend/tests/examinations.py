"""Formal examination authorization, calculations and publication workflow."""
import unittest
import smoke

class ExaminationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        smoke.SchoolTest.setUpClass()
        cls.tokens={'admin':smoke.SchoolTest.token}
        for role in ('headteacher','teacher','student','parent','bursar'):
            code,d=smoke.SchoolTest.call('/auth/login','POST',{'username':role,'password':'tayob'})
            assert code==200
            cls.tokens[role]=d['token']

    @classmethod
    def tearDownClass(cls):
        smoke.SchoolTest.tearDownClass()

    def call(self,role,path,method='GET',body=None):
        return smoke.SchoolTest.call(path,method,body,self.tokens[role])

    def test_demo_scope_and_publication(self):
        path='/examinations/sessions'
        self.assertEqual(smoke.SchoolTest.call(path)[0],401)
        _,admin=self.call('admin',path)
        self.assertEqual(len(admin),5)
        self.assertEqual({x['class_name'] for x in admin},{'Form 1','Form 2','Form 3','Form 4'})
        draft=next(x for x in admin if x['status']=='Draft')
        outside=next(x for x in admin if x['class_id']==3)
        self.assertEqual(self.call('bursar',path)[0],403)
        _,teacher=self.call('teacher',path)
        self.assertEqual({x['class_id'] for x in teacher},{1,2})
        self.assertEqual(self.call('teacher',f"{path}/{outside['id']}")[0],404)
        _,student=self.call('student',path)
        self.assertEqual(len(student),1)
        self.assertEqual(student[0]['status'],'Published')
        _,detail=self.call('student',f"{path}/{student[0]['id']}")
        self.assertNotIn('summary',detail)
        self.assertEqual([l['student_id'] for l in detail['learners']],[1])
        self.assertEqual(self.call('student',f"{path}/{draft['id']}")[0],404)
        self.assertEqual(self.call('parent',f"{path}/{draft['id']}")[0],404)
        self.assertEqual(self.call('student',f"{path}/{outside['id']}")[0],404)
        _,parent=self.call('parent',path)
        self.assertEqual({x['class_id'] for x in parent},{1,2})

    def test_full_workflow(self):
        prefix='/examinations/sessions'
        _,terms=self.call('admin','/records/terms')
        _,subjects=self.call('admin','/records/subjects')
        term=terms[0]
        body={'term_id':term['id'],'class_id':1,'name':'Workflow test','exam_date':term['start_date'],
              'papers':[{'subject_id':subjects[0]['id'],'max_score':100},{'subject_id':subjects[1]['id'],'max_score':50}]}
        self.assertEqual(self.call('teacher',prefix,'POST',body)[0],403)
        self.assertEqual(self.call('admin',prefix,'POST',{**body,'exam_date':'2010-01-01'})[0],422)
        self.assertEqual(self.call('admin',prefix,'POST',{**body,'papers':[body['papers'][0]]*2})[0],422)
        code,s=self.call('admin',prefix,'POST',body);self.assertEqual(code,201)
        sid=s['id']; path=f'{prefix}/{sid}'
        self.assertEqual(self.call('admin',prefix,'POST',body)[0],409)
        self.assertEqual(self.call('student',path)[0],404)
        self.assertEqual(self.call('teacher',path+'/submit','POST')[0],409)
        self.assertEqual(self.call('admin',path+'/publish','POST')[0],409)
        _,d=self.call('teacher',path)
        self.assertEqual({l['student_id'] for l in d['learners']},{1,5,9})
        self.assertEqual(d['summary']['expected'],6)
        pids={p['max_score']:p['id'] for p in d['papers']}
        p1=path+f"/papers/{pids[100]}/marks"
        p2=path+f"/papers/{pids[50]}/marks"
        self.assertEqual(self.call('student',p1,'PUT',{'records':[{'student_id':1,'status':'Scored','score':8}]})[0],403)
        self.assertEqual(self.call('teacher',p1,'PUT',{'records':[{'student_id':1,'status':'Scored','score':80},{'student_id':5,'status':'Scored','score':103}]})[0],422)
        self.assertEqual(self.call('teacher',path)[1]['summary']['marked'],0)
        self.assertEqual(self.call('teacher',p1,'PUT',{'records':[{'student_id':3,'status':'Scored','score':50}]})[0],422)
        self.assertEqual(self.call('teacher',p1,'PUT',{'records':[{'student_id':1,'status':'Absent','score':0}]})[0],422)
        self.assertEqual(self.call('teacher',p1,'PUT',{'records':[{'student_id':1,'status':'Scored','score':80},{'student_id':5,'status':'Absent'},{'student_id':9,'status':'Scored','score':0}]})[0],200)
        code,d=self.call('teacher',p2,'PUT',{'records':[{'student_id':1,'status':'Scored','score':40},{'student_id':5,'status':'Scored','score':30},{'student_id':9,'status':'Scored','score':0}]})
        self.assertEqual(code,200);self.assertEqual(d['summary']['marked'],6)
        rows={l['student_id']:l for l in d['learners']}
        self.assertEqual(rows[1]['overall_percentage'],80)
        self.assertEqual(rows[1]['overall_grade'],'A')
        self.assertIsNone(rows[5]['overall_percentage'])
        self.assertEqual(rows[9]['overall_percentage'],0)
        self.assertEqual(rows[9]['overall_grade'],'F')
        self.assertEqual(d['summary']['mean_percentage'],40)
        self.assertEqual(self.call('teacher',path+'/submit','POST')[0],200)
        self.assertEqual(self.call('teacher',p1,'PUT',{'records':[{'student_id':1,'status':'Scored','score':10}]})[0],409)
        self.assertEqual(self.call('teacher',path+'/publish','POST')[0],403)
        self.assertEqual(self.call('student',path)[0],404)
        self.assertEqual(self.call('headteacher',path+'/publish','POST')[0],200)
        code,d=self.call('student',path);self.assertEqual(code,200)
        self.assertEqual(len(d['learners']),1)
        self.assertEqual(d['learners'][0]['overall_percentage'],80)
        self.assertNotIn('summary',d)
        # Published grades freeze even when a new draft scale is configured.
        self.assertEqual(self.call('headteacher','/examinations/grade-bands','PUT',{'bands':[{'label':'X','minimum':75},{'label':'Y','minimum':0}]})[0],200)
        self.assertEqual(self.call('student',path)[1]['learners'][0]['overall_grade'],'A')
        self.assertEqual(self.call('teacher',path+'/reopen','POST')[0],403)
        self.assertEqual(self.call('admin',path,'DELETE')[0],409)
        self.assertEqual(self.call('headteacher',path+'/reopen','POST')[0],200)
        self.assertEqual(self.call('student',path)[0],404)
        self.assertEqual(self.call('teacher',path)[1]['learners'][0]['overall_grade'] if self.call('teacher',path)[1]['learners'][0]['student_id']==1 else next(l['overall_grade'] for l in self.call('teacher',path)[1]['learners'] if l['student_id']==1),'X')
        self.assertEqual(self.call('admin',path,'DELETE')[0],200)
        self.assertEqual(self.call('admin',path)[0],404)
        # Restore the original illustrative scale for other checks.
        self.assertEqual(self.call('admin','/examinations/grade-bands','PUT',{'bands':[{'label':g,'minimum':m} for g,m in [('A',80),('B',70),('C',60),('D',50),('E',40),('F',0)]]})[0],200)

    def test_grading_scale_permissions(self):
        path='/examinations/grade-bands'
        self.assertEqual(self.call('teacher',path)[0],200)
        self.assertEqual(self.call('student',path)[0],403)
        self.assertEqual(self.call('teacher',path,'PUT',{'bands':[{'label':'A','minimum':90},{'label':'B','minimum':0}]})[0],403)
        for bands in ([{'label':'A','minimum':90},{'label':'a','minimum':0}],
                      [{'label':'A','minimum':90},{'label':'F','minimum':20}],
                      [{'label':'A','minimum':0},{'label':'F','minimum':0}]):
            self.assertEqual(self.call('admin',path,'PUT',{'bands':bands})[0],422)

if __name__=='__main__': unittest.main()
