"""Integration tests: run from backend with python -m unittest discover -s tests -p 'smoke.py'."""
import json, os, tempfile, subprocess, sys, time, unittest, urllib.request, urllib.error, socket
class SchoolTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory()
        with socket.socket() as s:
            s.bind(('127.0.0.1',0)); cls.port=s.getsockname()[1]
        cls.base=f'http://127.0.0.1:{cls.port}/api'
        cls.proc=subprocess.Popen([sys.executable,'-m','uvicorn','app.main:app','--port',str(cls.port)],env={**os.environ,'SMS_DB_PATH':cls.tmp.name+'/test.sqlite3','SMS_DEMO_MODE':'1','SMS_ADMIN_PASSWORD':'SchoolDemo!2026'},stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        for _ in range(80):
            try:
                if cls.call('/health')[0]==200: break
            except OSError: time.sleep(.1)
        else: raise RuntimeError('Server failed to start')
        cls.token=cls.call('/auth/login','POST',{'username':'admin','password':'SchoolDemo!2026'})[1]['token']
    @classmethod
    def tearDownClass(cls):
        cls.proc.terminate();cls.proc.wait(timeout=10);cls.tmp.cleanup()
    @classmethod
    def call(cls,path,method='GET',body=None,token=None):
        headers={'Content-Type':'application/json'}
        if token: headers['Authorization']='Bearer '+token
        req=urllib.request.Request(cls.base+path,method=method,headers=headers,data=json.dumps(body).encode() if body is not None else None)
        try:
            with urllib.request.urlopen(req,timeout=5) as r: return r.status,json.load(r)
        except urllib.error.HTTPError as e: return e.code,json.load(e)
    def auth(self,path,method='GET',body=None): return self.call(path,method,body,self.token)
    def test_01_auth(self):
        self.assertEqual(self.call('/dashboard')[0],401)
        self.assertEqual(self.call('/auth/login','POST',{'username':'admin','password':'bad'})[0],401)
        self.assertEqual(self.auth('/auth/me')[0],200)
    def test_02_catalog_dashboard(self):
        status,data=self.auth('/modules');self.assertEqual(len(data),8)
        self.assertEqual(status,200);self.assertEqual(self.auth('/dashboard')[1]['students'],12)
        for module in data: self.assertEqual(self.auth('/records/'+module['slug'])[0],200)
    def test_03_crud_and_duplicate(self):
        row={'admission_no':'TEST-1','first_name':'Demo','last_name':'Test','class_id':1,'gender':'Not specified','guardian':'','phone':'','status':'Active'}
        status,created=self.auth('/records/students','POST',row)
        self.assertEqual(status,201);id=created['id']
        self.assertEqual(self.auth('/dashboard')[1]['students'],13)
        self.assertEqual(self.auth('/records/students','POST',row)[0],409)
        row['first_name']='Updated';self.assertEqual(self.auth(f'/records/students/{id}','PUT',row)[1]['first_name'],'Updated')
        self.assertEqual(self.auth(f'/records/students/{id}','DELETE')[0],200)
        self.assertEqual(self.auth('/dashboard')[1]['students'],12)
    def test_04_integrity_validation(self):
        self.assertEqual(self.auth('/records/classes/1','DELETE')[0],409)
        self.assertEqual(self.auth('/records/fees','POST',{'student_id':1,'term':'TEST','amount_due':100,'amount_paid':101,'due_date':'2026-12-30'})[0],422)
        self.assertEqual(self.auth('/records/exams','POST',{'student_id':1,'subject':'Test','assessment':'Test','score':101,'max_score':100,'date':'2026-12-30'})[0],422)
        self.assertEqual(self.auth('/records/timetable','POST',{'class_id':1,'teacher_id':3,'subject':'Test','day':'Monday','start_time':'08:10','end_time':'08:20','room':'Test'})[0],409)
    def test_05_logout(self):
        token=self.call('/auth/login','POST',{'username':'admin','password':'SchoolDemo!2026'})[1]['token']
        self.assertEqual(self.call('/auth/logout','POST',token=token)[0],200)
        self.assertEqual(self.call('/dashboard',token=token)[0],401)
if __name__=='__main__':unittest.main()
