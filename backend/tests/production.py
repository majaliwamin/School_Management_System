"""End-to-end production workflow checks on a disposable seeded database."""
import unittest
from datetime import date
import smoke

class ProductionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        smoke.SchoolTest.setUpClass()
        cls.tokens={'admin':smoke.SchoolTest.token}
        for role in ('teacher','student','parent','headteacher','bursar'):
            code,r=smoke.SchoolTest.call('/auth/login','POST',{'username':role,'password':'tayob'})
            assert code==200
            cls.tokens[role]=r['token']
    @classmethod
    def tearDownClass(cls):smoke.SchoolTest.tearDownClass()
    def req(self,path,method='GET',body=None,role='admin',expected=200):
        code,r=smoke.SchoolTest.call(path,method,body,self.tokens.get(role))
        self.assertEqual(code,expected,(path,r));return r
    def add(self,slug,body,role='admin',expected=201):return self.req('/records/'+slug,'POST',body,role,expected)
    def test_admission(self):
        a=self.add('admissions',{'application_no':'APP-TEST','first_name':'Fictional','last_name':'Applicant','class_id':1,'guardian':'Fictional guardian','status':'Pending'})
        route='/production/admissions/%d/enroll'%a['id'];body={'admission_no':'NEW-TEST'}
        self.req(route,'POST',body,expected=409)
        self.req(route,'POST',body,'teacher',403)
        updated={k:a[k] for k in ('application_no','first_name','last_name','class_id','guardian','phone','status')};updated['status']='Approved'
        self.req('/records/admissions/'+str(a['id']),'PUT',updated)
        s=self.req(route,'POST',body,expected=201)
        self.req(route,'POST',{'admission_no':'DUP-TEST'},expected=409)
        self.assertIn(s['student_id'],{x['id'] for x in self.req('/records/students')})
        self.req('/records/admissions',role='parent',expected=403)
    def test_bank_payroll_and_notification(self):
        now=date.today().isoformat(); fee=self.req('/finance/invoices')[0]
        fee=next(x for x in self.req('/finance/invoices') if x['balance']>0)
        p=self.req('/finance/receipts','POST',{'fee_id':fee['id'],'request_id':'prod-test-payment-01','amount':10,'payment_date':now,'method':'Bank transfer','reference':'BANK-TEST'},'bursar',201)
        row={'reference':'BANK-TEST','date':now,'direction':'Credit','amount':10,'ledger_id':p['id']}
        self.add('bank_entries',{**row,'amount':11},'bursar',409)
        self.add('bank_entries',row,'bursar')
        self.assertEqual(self.req('/production/bank',role='bursar')['statement'][0]['state'],'Matched')
        self.req('/production/bank',role='parent',expected=403)
        staff=self.req('/records/staff')[0]['id']
        salary=self.add('payroll_plans',{'staff_id':staff,'month':now[:7]+'-01','gross':100,'deductions':20})
        settlement={'plan_id':salary['id'],'date':now,'reference':'TEST-ONLY','amount':80}
        self.add('payroll_disbursements',{**settlement,'amount':90},expected=422)
        self.add('payroll_disbursements',settlement)
        self.add('payroll_disbursements',settlement,expected=409)
        self.req('/records/payroll_disbursements',role='bursar',expected=403)
        contact=self.add('guardian_contacts',{'student_id':1,'phone':'+265000000000','channel':'SMS','consent':'Withdrawn'})
        draft={'contact_id':contact['id'],'message':'Fictional test only','status':'Draft'}
        self.add('notification_queue',draft,expected=422)
        self.req('/records/guardian_contacts/'+str(contact['id']),'PUT',{'student_id':1,'phone':'+265000000000','channel':'SMS','consent':'Granted'})
        self.add('notification_queue',draft)
        self.req('/records/notification_queue',role='parent',expected=403)
    def test_generator_and_transcript(self):
        self.req('/production/timetable/preview',role='teacher',expected=403)
        all_lessons=self.req('/records/timetable'); lesson=all_lessons[0]
        self.req('/records/timetable/'+str(lesson['id']),'DELETE')
        term=self.req('/operations/defaults')['active_term']['id']
        subject=next(x for x in self.req('/records/subjects') if x['name']==lesson['subject'])
        target=sum(x['teacher_id']==lesson['teacher_id'] and x['class_id']==lesson['class_id'] and x['subject']==lesson['subject'] for x in all_lessons)
        self.add('teacher_assignments',{'teacher_id':lesson['teacher_id'],'class_id':lesson['class_id'],'subject_id':subject['id'],'term_id':term,'target_periods':target})
        preview=self.req('/production/timetable/preview')
        self.assertEqual(len(preview['planned']),1);self.assertFalse(preview['unplaced'])
        self.req('/production/timetable/apply','POST',{'signature':'0'*64},expected=409)
        self.assertEqual(self.req('/production/timetable/apply','POST',{'signature':preview['signature']})['added'],1)
        self.assertEqual(len(self.req('/records/timetable')),len(all_lessons))
        self.req('/production/timetable/apply','POST',{'signature':preview['signature']},expected=409)
        self.req('/production/transcript/2',role='student',expected=404)
        self.assertEqual(self.req('/production/transcript/1',role='student')['student']['id'],1)
    def test_recovery(self):
        account=self.req('/records/accounts','POST',{'username':'recovery-test','role':'teacher','status':'Active','class_ids':[1],'password':'Initial secure pass'},expected=201)
        body={'account_id':account['id'],'current_password':'tayob'}
        self.req('/auth/recovery/issue','POST',body,'teacher',403)
        code=self.req('/auth/recovery/issue','POST',body)['code']
        reset={'username':'recovery-test','code':code,'new_password':'New recovery pass'}
        self.req('/auth/recovery/redeem','POST',reset,role='anonymous')
        self.req('/auth/recovery/redeem','POST',reset,role='anonymous',expected=400)
        self.req('/auth/login','POST',{'username':'recovery-test','password':'New recovery pass'},role='anonymous')
    def test_offline_register_conflict_and_retry(self):
        now=date.today().isoformat()
        original=self.req('/academic/register?class_id=1&date='+now,role='teacher')['records'][0]
        sid=original['student_id']
        expected=[{'student_id':sid,'status':original['status'],'note':original['note'] or ''}]
        body={'class_id':1,'date':now,'records':[{'student_id':sid,'status':'Excused','note':'Offline test'}],'expected':expected}
        self.req('/academic/register','PUT',body,'teacher')
        self.req('/academic/register','PUT',body,'teacher') # idempotent retry
        self.req('/academic/register','PUT',{**body,'records':[{'student_id':sid,'status':'Absent','note':'Other draft'}]},'teacher',409)
    def test_public_intake_demo_is_disabled(self):
        config=self.req('/production/admissions/public',role='anonymous')
        self.assertFalse(config['enabled']);self.assertTrue(config['preview']);self.assertEqual(len(config['forms']),4)
        self.req('/production/admissions/public','POST',{'first_name':'Fictional','last_name':'Applicant','class_id':1,'guardian':'Fictional Guardian','phone':'+265000000000','consent':True},'anonymous',403)
    def test_demo_provider_disabled(self):
        self.assertEqual(self.req('/messaging/status')['channels'],[])
        self.req('/messaging/123/send','POST',{'phone':'+265000000000','channel':'SMS','message':'Fictional','confirmed':True},expected=409)
        self.req('/messaging/status',role='parent',expected=403)
