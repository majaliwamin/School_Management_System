"""Admission form API, privacy gate, data migration and school register integration."""
import os,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from datetime import date
from fastapi.testclient import TestClient
from app import db
from app.main import app
from app.modules.finance_store import today

PUBLIC='/api/production/admissions/public'
class AdmissionFormTests(unittest.TestCase):
    def test_production_intake_and_register(self):
        with tempfile.TemporaryDirectory() as temp,patch.object(db,'DB',Path(temp)/'school.sqlite'),patch.dict(os.environ,{'SMS_DEMO_MODE':'0','SMS_ADMIN_PASSWORD':'unique-testing-password-249','SMS_ALLOW_SQLITE_PRODUCTION':'1','SMS_PUBLIC_ADMISSIONS':'1'},clear=True),TestClient(app) as client:
            with db.connect() as con:
                con.execute("INSERT INTO classes(name,level,capacity) VALUES('Form 1','Secondary',40)")
                con.execute("INSERT INTO classes(name,level,capacity) VALUES('Primary 1','Primary',40)")
            config=client.get(PUBLIC).json()
            self.assertTrue(config['enabled']);self.assertFalse(config['preview'])
            self.assertEqual([r['name'] for r in config['forms']],['Form 1'])
            fid=config['forms'][0]['id'];year=date.fromisoformat(today()).year
            payload={'first_name':'Fictional','last_name':'Applicant','date_of_birth':str(year-14)+'-06-01','class_id':fid,'academic_year':str(year),'previous_school':'Example School','guardian':'Fictional Guardian','guardian_relationship':'Mother','phone':'+265000000000','guardian_email':'example@example.invalid','district':'Salima','consent':True}
            for bad in [{'consent':False},{'date_of_birth':'2039-01-01'},{'phone':'123'},{'guardian_relationship':None},{'guardian_email':'not-an-email'},{'academic_year':'1111'},{'class_id':99999},{'status':'Approved'}]:
                self.assertEqual(client.post(PUBLIC,json={**payload,**bad}).status_code,422,bad)
            r=client.post(PUBLIC,json=payload);self.assertEqual(r.status_code,201,r.text)
            ref=r.json()['application_no'];self.assertTrue(ref.startswith('APP-'))
            self.assertEqual(client.get('/api/records/admissions').status_code,401)
            token=client.post('/api/auth/login',json={'username':'admin','password':'unique-testing-password-249'}).json()['token']
            headers={'Authorization':'Bearer '+token}
            rows=client.get('/api/records/admissions',headers=headers).json()
            record=next(r for r in rows if r['application_no']==ref)
            self.assertEqual(record['status'],'Pending')
            for key in ('date_of_birth','academic_year','previous_school','guardian_relationship','guardian_email','district'):
                self.assertEqual(record[key],payload[key])
            self.assertEqual(client.post('/api/production/admissions/'+str(record['id'])+'/enroll',json={'admission_no':'NO-PENDING'},headers=headers).status_code,409)
            with patch.dict(os.environ,{'SMS_PUBLIC_ADMISSIONS':'0'}):
                self.assertEqual(client.post(PUBLIC,json=payload).status_code,403)
    def test_existing_records_survive_schema_upgrade(self):
        with tempfile.TemporaryDirectory() as temp,patch.object(db,'DB',Path(temp)/'school.sqlite'),patch.dict(os.environ,{'SMS_DEMO_MODE':'1'},clear=True):
            db.init_db()
            with db.connect() as con:
                for col in ('date_of_birth','academic_year','previous_school','guardian_relationship','guardian_email','district'):
                    con.execute('ALTER TABLE admissions DROP COLUMN '+col)
                con.execute("INSERT INTO admissions(application_no,first_name,last_name,class_id,guardian,status) VALUES('OLD-1','Fictional','Applicant',1,'Guardian','Pending')")
            db.init_db();db.init_db()
            with db.connect() as con:
                record=con.execute("SELECT * FROM admissions WHERE application_no='OLD-1'").fetchone()
                self.assertEqual(record['first_name'],'Fictional')
                self.assertIsNone(record['date_of_birth'])
                self.assertIsNone(record['guardian_email'])
if __name__=='__main__':unittest.main()
