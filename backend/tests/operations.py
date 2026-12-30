"""Production-readiness regression tests using the existing isolated demo fixture."""
import base64, os, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from app import db
from app.backups import decrypt, export, restore, automatic_backup
import smoke

class OperationsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        smoke.SchoolTest.setUpClass()
        cls.admin=smoke.SchoolTest.token
        _,x=smoke.SchoolTest.call('/auth/login','POST',{'username':'teacher','password':'tayob','portal':'teacher'})
        cls.teacher=x['token']
        _,x=smoke.SchoolTest.call('/auth/login','POST',{'username':'bursar','password':'tayob','portal':'bursar'})
        cls.bursar=x['token']
    @classmethod
    def tearDownClass(cls):smoke.SchoolTest.tearDownClass()
    def call(self,path,method='GET',data=None,token=None):
        return smoke.SchoolTest.call(path,method,data,self.admin if token is None else token)
    def test_01_permissions_password_and_rate_limit(self):
        self.assertEqual(self.call('/operations/settings',token=self.teacher)[0],403)
        self.assertEqual(self.call('/operations/audit',token=self.bursar)[0],403)
        self.assertEqual(self.call('/operations/backup/status',token=self.teacher)[0],403)
        body={'username':'simpletest','role':'headteacher','status':'Active','class_ids':[],'student_ids':[],'password':'maple258'}
        self.assertEqual(self.call('/records/accounts','POST',body)[0],201)
        code,x=smoke.SchoolTest.call('/auth/login','POST',{'username':'simpletest','password':'maple258','portal':'headteacher'})
        self.assertEqual(code,200)
        self.assertEqual(self.call('/auth/password','POST',{'current_password':'maple258','new_password':'river456'},x['token'])[0],200)
        self.assertEqual(self.call('/dashboard',token=x['token'])[0],401)
        body.update(username='weaktest',password='12345678')
        self.assertEqual(self.call('/records/accounts','POST',body)[0],422)
        for i in range(8):
            self.assertEqual(smoke.SchoolTest.call('/auth/login','POST',{'username':'nonexistent','password':'wrong'})[0],401)
        self.assertEqual(smoke.SchoolTest.call('/auth/login','POST',{'username':'nonexistent','password':'wrong'})[0],429)
        self.assertEqual(smoke.SchoolTest.call('/auth/login','POST',{'username':'admin','password':'tayob'})[0],200)
    def test_02_configuration_and_audit(self):
        code,d=self.call('/operations/settings');self.assertEqual(code,200)
        term=d['terms'][0];form=d['forms'][0]
        self.assertEqual(self.call('/operations/periods','PUT',{'periods':[{'name':'P1','start_time':'08:00','end_time':'08:45'},{'name':'P2','start_time':'08:30','end_time':'09:00'}]})[0],422)
        code,d=self.call('/operations/periods','PUT',{'periods':[{'name':'P1','start_time':'08:00','end_time':'08:45'},{'name':'P2','start_time':'08:45','end_time':'09:30'}]})
        self.assertEqual(code,200);self.assertEqual(len(d),2)
        fee={'class_id':form['id'],'term_id':term['id'],'amount':54321.25,'due_date':term['end_date']}
        self.assertEqual(self.call('/operations/fee-template','PUT',fee)[0],200)
        _,defs=self.call('/operations/defaults',token=self.bursar)
        self.assertEqual(defs['fee_templates'][0]['amount'],54321.25)
        _,defs=self.call('/operations/defaults',token=self.teacher);self.assertEqual(defs['fee_templates'],[]);self.assertEqual(len(defs['periods']),2)
        code,audit=self.call('/operations/audit?module=lesson_periods');self.assertEqual(code,200);self.assertEqual(audit['records'][0]['action'],'configure')
        self.assertNotIn('password_hash',audit['records'][0])
    def test_03_progression_preserves_history_and_prevents_duplicate(self):
        _,d=self.call('/operations/settings');source=d['active_year'];self.assertIsNotNone(source)
        year=int(source['start_date'][:4])+2
        code,target=self.call('/operations/years','POST',{'name':str(year),'start_date':str(year)+'-01-01','end_date':str(year)+'-12-31'});self.assertEqual(code,201,target)
        code,t=self.call('/records/terms','POST',{'name':'Term 1','academic_year':str(year),'start_date':str(year)+'-01-01','end_date':str(year)+'-04-30'});self.assertEqual(code,201,t)
        _,p=self.call('/operations/promotions/preview?target_year_id='+str(target['id']))
        one=next(x for x in p['learners'] if x['form']=='Form 1')
        four=next(x for x in p['learners'] if x['form']=='Form 4')
        body={'source_year_id':source['id'],'target_year_id':target['id'],'decisions':[{'student_id':one['id'],'expected_class_id':one['class_id'],'decision':'Promote'},{'student_id':four['id'],'expected_class_id':four['class_id'],'decision':'Graduate'}]}
        code,res=self.call('/operations/promotions','POST',body);self.assertEqual(code,200,res);self.assertEqual(res['processed'],2)
        self.assertEqual(self.call('/operations/promotions','POST',body)[0],409)
        _,records=self.call('/records/students');changed={x['id']:x for x in records}
        self.assertEqual(changed[one['id']]['class_id'],one['next_class_id']);self.assertEqual(changed[four['id']]['status'],'Graduated')
        _,report=self.call(f"/academic/report?student_id={one['id']}&term_id={d['active_term']['id']}")
        self.assertEqual(report['student']['class_name'],'Form 1')
        _,fees=self.call('/finance/invoices');self.assertEqual(next(x['form'] for x in fees if x['student_id']==one['id']),'Form 1')
        self.assertEqual(self.call('/operations/active-term','PUT',{'term_id':t['id']})[0],409)
        code,_=self.call('/operations/active-term','PUT',{'term_id':t['id'],'allow_unprocessed':True});self.assertEqual(code,200)
        _,s=self.call('/operations/settings');self.assertEqual(s['active_year']['id'],target['id'])
    def test_04_encrypted_download(self):
        code,rec=self.call('/operations/backup/export','POST',{'current_password':'tayob','backup_passphrase':'recovery97'})
        self.assertEqual(code,200,rec)
        blob=base64.b64decode(rec['content_base64']);data=decrypt(blob,'recovery97')
        self.assertIn('users',data['tables']);self.assertNotIn('sessions',data['tables'])
        self.assertEqual(len(data['tables']['students']),12)
        with self.assertRaises(ValueError):decrypt(blob,'wrong-password')
        self.assertEqual(self.call('/operations/backup/export','POST',{'current_password':'wrong','backup_passphrase':'recovery97'})[0],403)

class RecoveryTests(unittest.TestCase):
    def test_restore_to_empty_and_daily_backup(self):
        with tempfile.TemporaryDirectory() as temp,patch.dict(os.environ,{'SMS_DEMO_MODE':'1'},clear=True):
            root=Path(temp)
            with patch.object(db,'DB',root/'source.sqlite'):
                db.init_db()
                with db.connect() as c:c.execute("UPDATE students SET first_name='Backup Test' WHERE id=1")
                first=export('backup-key-1234')
                with patch.dict(os.environ,{'SMS_BACKUP_DIR':str(root/'copies'),'SMS_BACKUP_KEY':'independent-backup-key'}):
                    self.assertTrue(automatic_backup());self.assertTrue(automatic_backup())
                    self.assertEqual(len(list((root/'copies').glob('*.smsbackup'))),1)
            with patch.object(db,'DB',root/'restore.sqlite'):
                restore(first,'backup-key-1234')
                with db.connect() as c:
                    self.assertEqual(c.execute('SELECT first_name FROM students WHERE id=1').fetchone()[0],'Backup Test')
                    self.assertEqual(c.execute('SELECT COUNT(*) FROM sessions').fetchone()[0],0)
                with self.assertRaisesRegex(ValueError,'empty'):restore(first,'backup-key-1234')

if __name__=='__main__':unittest.main()
