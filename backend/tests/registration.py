"""Account requests cannot authenticate until explicitly verified and scoped."""
import unittest
import smoke

class RegistrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls): smoke.SchoolTest.setUpClass()
    @classmethod
    def tearDownClass(cls): smoke.SchoolTest.tearDownClass()
    def call(self,path,method='GET',body=None,token=None):
        return smoke.SchoolTest.call(path,method,body,token)
    def test_registration_approval_security_and_throttling(self):
        admin=smoke.SchoolTest.token
        data={'username':'New.Parent','password':'ocean-orchid-829','role':'parent'}
        for invalid in [{**data,'role':'admin'},{**data,'active':1},{**data,'student_ids':[1]},{**data,'username':'admin'},{**data,'password':'12345678'}]:
            self.assertEqual(self.call('/auth/register','POST',invalid)[0],422)
        code,result=self.call('/auth/register','POST',data)
        self.assertEqual(code,202);self.assertNotIn('token',result)
        self.assertEqual(self.call('/auth/register','POST',{**data,'password':'changed-password-123'}) ,(code,result))
        def login(password=data['password']):
            return self.call('/auth/login','POST',{'username':'new.parent','password':password,'portal':'parent'})
        self.assertEqual(login()[0],401)
        code,records=self.call('/records/accounts',token=admin)
        pending=[r for r in records if r['username']=='new.parent']
        self.assertEqual(len(pending),1);record=pending[0]
        self.assertEqual(record['status'],'Pending approval')
        self.assertEqual(record['student_ids'],[]);self.assertNotIn('password_hash',record)
        approval={**record,'status':'Active'}
        self.assertEqual(self.call('/records/accounts/'+str(record['id']),'PUT',approval,admin)[0],422)
        approval['student_ids']=[1]
        self.assertEqual(self.call('/records/accounts/'+str(record['id']),'PUT',approval)[0],401)
        self.assertEqual(self.call('/records/accounts/'+str(record['id']),'PUT',approval,admin)[0],200)
        self.assertEqual(login('changed-password-123')[0],401)
        code,session=login();self.assertEqual(code,200)
        token=session['token']
        self.assertEqual([r['id'] for r in self.call('/records/students',token=token)[1]],[1])
        self.assertEqual(self.call('/records/accounts',token=token)[0],403)
        for i in range(6):
            self.assertEqual(self.call('/auth/register','POST',{**data,'username':f'candidate{i}'})[0],202)
        self.assertEqual(self.call('/auth/register','POST',{**data,'username':'excess'})[0],429)
        # Registration rate limits must not interfere with normal sign-in.
        self.assertEqual(self.call('/auth/login','POST',{'username':'admin','password':'tayob'})[0],200)
if __name__=='__main__':unittest.main()
