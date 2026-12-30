"""School identity, synthetic girls-only seed and careful legacy migration."""
import hashlib, os, tempfile, unittest, urllib.request
from pathlib import Path
from unittest.mock import patch
from app import db
from app.school import profile, SCHOOL_FORMS, DEMO_LEARNERS, DEMO_STAFF
from app.modules.catalog import BY_SLUG
from app.modules.demo_timetable import ADDITIONAL_STAFF
import smoke

class SchoolBrandTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        smoke.SchoolTest.setUpClass()

    @classmethod
    def tearDownClass(cls):
        smoke.SchoolTest.tearDownClass()

    def test_public_brand_and_fictional_records(self):
        expected=profile()
        code, school=smoke.SchoolTest.call('/school')
        self.assertEqual(code,200)
        self.assertEqual(school,expected)
        self.assertEqual(school['name'],'Abubaker Tayob Girls Islamic Education Center')
        self.assertEqual(school['location'],'Salima, Malawi')
        self.assertEqual(school['logo_url'],'/assets/school-logo.png?v=0.5.2')
        token=smoke.SchoolTest.token
        code, learners=smoke.SchoolTest.call('/records/students',token=token)
        self.assertEqual(code,200)
        self.assertEqual(len(learners),12)
        self.assertEqual({x['gender'] for x in learners},{'Female'})
        self.assertEqual({(x['first_name'],x['last_name']) for x in learners},set(DEMO_LEARNERS))
        code, classes=smoke.SchoolTest.call('/records/classes',token=token)
        self.assertEqual(code,200)
        self.assertEqual({c['name'] for c in classes},set(SCHOOL_FORMS))
        for c in classes:
            self.assertEqual(sum(s['class_id']==c['id'] for s in learners),3)
            self.assertEqual(c['level'],'Secondary')
        _, staff=smoke.SchoolTest.call('/records/staff',token=token)
        self.assertEqual({s['name'] for s in staff},{x[1] for x in (*DEMO_STAFF,*ADDITIONAL_STAFF)})
        _, terms=smoke.SchoolTest.call('/records/terms',token=token)
        _, report=smoke.SchoolTest.call(f"/academic/report?student_id={learners[0]['id']}&term_id={terms[0]['id']}",token=token)
        self.assertEqual(report['school'],expected)
        self.assertIn(report['student']['class_name'],SCHOOL_FORMS)

    def test_logo_asset_and_web_branding(self):
        origin=smoke.SchoolTest.base.removesuffix('/api')
        with urllib.request.urlopen(origin+profile()['logo_url']) as response:
            self.assertEqual(response.status,200)
            self.assertEqual(response.headers.get_content_type(),'image/png')
            image=response.read()
        self.assertEqual(hashlib.sha256(image).hexdigest(),'ebb7bd98549206662cefead4100645acaee7993e3547d7d7b5363c4a47eb20a6')
        self.assertEqual(image,(Path(__file__).resolve().parents[2]/'flutter_client/assets/school-logo.png').read_bytes())
        with urllib.request.urlopen(origin+'/') as response:
            html=response.read().decode()
        self.assertIn('rel="icon" type="image/png" href="'+profile()['logo_url']+'"',html)
        self.assertIn('class="school-logo school-logo-login"',html)
        self.assertIn('class="school-logo school-logo-nav"',html)
        self.assertEqual(html.count('src="'+profile()['logo_url']+'"'),2)

    def test_legacy_migration_keeps_links_and_custom_records(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(db,'DB',Path(temp)/'demo.db'), patch.dict(os.environ,{'SMS_DEMO_MODE':'1'},clear=True):
            db.init_db()
            with db.connect() as con:
                con.execute("DELETE FROM app_meta WHERE key='tayob_demo_brand_v1'")
                con.execute("UPDATE students SET first_name='Chikondi',last_name='Phiri',gender='Male' WHERE admission_no='SMS-26-002'")
                con.execute("UPDATE students SET first_name='Custom learner' WHERE admission_no='SMS-26-003'")
                con.execute("UPDATE classes SET name='Form 2A' WHERE name='Form 2'")
                con.execute("UPDATE staff SET name='Daniel Phiri' WHERE staff_no='ST-002'")
                original_links=[tuple(r) for r in con.execute('SELECT * FROM user_student_links ORDER BY user_id,student_id')]
                original_marks=[tuple(r) for r in con.execute('SELECT * FROM exams ORDER BY id')]
                original_attendance=[tuple(r) for r in con.execute('SELECT * FROM attendance ORDER BY id')]
            db.init_db()
            db.init_db()
            with db.connect() as con:
                row=con.execute("SELECT id,first_name,last_name,gender FROM students WHERE admission_no='SMS-26-002'").fetchone()
                self.assertEqual(tuple(row),(2,'Fatima','Phiri','Female'))
                self.assertEqual(con.execute("SELECT first_name FROM students WHERE id=3").fetchone()[0],'Custom learner')
                self.assertEqual(con.execute("SELECT name FROM classes WHERE id=2").fetchone()[0],'Form 2')
                self.assertEqual(con.execute("SELECT name FROM staff WHERE id=2").fetchone()[0],'Nafisa Phiri')
                self.assertEqual([tuple(r) for r in con.execute('SELECT * FROM user_student_links ORDER BY user_id,student_id')],original_links)
                self.assertEqual([tuple(r) for r in con.execute('SELECT * FROM exams ORDER BY id')],original_marks)
                self.assertEqual([tuple(r) for r in con.execute('SELECT * FROM attendance ORDER BY id')],original_attendance)
                self.assertEqual(con.execute("SELECT count(*) FROM app_meta WHERE key='tayob_demo_brand_v1'").fetchone()[0],1)

    def test_new_record_defaults(self):
        by_key=lambda module:{f['key']:f for f in BY_SLUG[module].fields}
        self.assertEqual(by_key('students')['gender']['default'],'Female')
        self.assertEqual(by_key('classes')['level']['default'],'Secondary')

if __name__=='__main__': unittest.main()
