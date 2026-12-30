"""End-to-end finance regressions on a temporary demo database."""
import concurrent.futures, datetime, sqlite3, unittest, uuid
from zoneinfo import ZoneInfo
import smoke

TODAY=datetime.datetime.now(ZoneInfo('Africa/Blantyre')).date()
YESTERDAY=(TODAY-datetime.timedelta(days=1)).isoformat()
TOMORROW=(TODAY+datetime.timedelta(days=1)).isoformat()
NOW=TODAY.isoformat()

class FinanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        smoke.SchoolTest.setUpClass()
        cls.tokens={'admin':smoke.SchoolTest.token}
        for role in ('bursar','headteacher','teacher','student','parent'):
            result=smoke.SchoolTest.call('/auth/login','POST',{'username':role,'password':'tayob','portal':role})
            assert result[0]==200,result
            cls.tokens[role]=result[1]['token']

    @classmethod
    def tearDownClass(cls):smoke.SchoolTest.tearDownClass()

    def api(self,path,method='GET',body=None,role='bursar'):
        return smoke.SchoolTest.call(path,method,body,self.tokens[role])

    def req(self,path,method='GET',body=None,role='bursar',code=200):
        status,result=self.api(path,method,body,role)
        self.assertEqual(status,code,result)
        return result

    def issue(self,student=1,amount='100.15',due=YESTERDAY):
        result=self.req('/finance/invoices','POST',{'student_id':student,'term':'TEST '+uuid.uuid4().hex,'amount':amount,'due_date':due},code=201)
        return result['invoice_ids'][0]

    def payment(self,fid,amount='40.05',**kwargs):
        return {'fee_id':fid,'request_id':uuid.uuid4().hex,'amount':amount,'method':'Cash','payment_date':NOW,**kwargs}

    def spend(self,**kwargs):
        return {'request_id':uuid.uuid4().hex,'amount':'11.35','expense_date':NOW,'method':'Cash','category':'Utilities','payee':'Fictional vendor','description':'Test electricity',**kwargs}

    def invoice(self,fid,role='bursar'):
        return next(x for x in self.req('/finance/invoices',role=role) if x['id']==fid)

    def report(self,start=NOW,end=NOW):
        return self.req(f'/finance/reports?start={start}&end={end}')

    def test_01_migrate_opening_without_receipts(self):
        before=self.req('/finance/overview')['totals']
        self.assertEqual(before['opening_paid'],460000)
        self.assertEqual(before['paid'],460000)
        self.assertEqual(self.req('/finance/receipts'),[])
        self.assertEqual(self.report()['totals']['collections'],0)
        self.assertEqual(self.req('/dashboard')['fees']['paid'],before['paid'])

    def test_02_roles_and_scope(self):
        self.req('/finance/overview',role='teacher',code=403)
        for role in ('student','parent'):
            data=self.req('/finance/overview',role=role)
            self.assertFalse(data['can_write']);self.assertNotIn('cash',data)
            rows=self.req('/finance/invoices',role=role)
            self.assertEqual({x['student_id'] for x in rows},{1} if role=='student' else {1,2})
            for path in ('/finance/expenses',f'/finance/reports?start={NOW}&end={NOW}'):
                self.req(path,role=role,code=403)
        fid=self.issue(student=3)
        r=self.req('/finance/receipts','POST',self.payment(fid),code=201)
        self.req(f"/finance/receipts/{r['id']}",role='student',code=404)
        self.req(f"/finance/receipts/{r['id']}",role='parent',code=404)
        self.assertNotIn(r['id'],{x['id'] for x in self.req('/finance/receipts',role='parent')})
        self.req(f"/finance/receipts/{r['id']}",role='headteacher')
        self.req('/finance/receipts','POST',self.payment(fid),role='headteacher',code=403)
        self.req('/finance/expenses','POST',self.spend(),role='parent',code=403)
        self.req(f'/finance/invoices/{fid}/installments','PUT',{'installments':[]},role='student',code=403)

    def test_03_instalments_payments_receipt_and_void(self):
        fid=self.issue()
        plan={'installments':[{'amount':'30.05','due_date':YESTERDAY},{'amount':'70.10','due_date':TOMORROW}]}
        self.req(f'/finance/invoices/{fid}/installments','PUT',{'installments':[{'amount':1,'due_date':YESTERDAY}]},code=422)
        self.req(f'/finance/invoices/{fid}/installments','PUT',plan)
        x=self.invoice(fid)
        self.assertEqual(x['arrears'],30.05);self.assertEqual(x['balance'],100.15)
        pay=self.payment(fid)
        r=self.req('/finance/receipts','POST',pay,code=201)
        self.assertEqual(r['amount'],40.05);self.assertEqual(r['balance_after'],60.10)
        self.assertTrue(r['receipt_no'].startswith('SMS-R-'))
        self.assertEqual(self.req('/finance/receipts','POST',pay,code=201)['id'],r['id'])
        self.req('/finance/receipts','POST',{**pay,'amount':'30'},code=409)
        x=self.invoice(fid);self.assertEqual(x['arrears'],0);self.assertEqual(x['installments'][0]['paid'],30.05)
        self.assertEqual(x['installments'][1]['paid'],10.0)
        self.assertEqual(self.req('/records/fees',role='student')[-1]['student_id'],1)
        self.assertEqual(self.req(f"/finance/receipts/{r['id']}",role='student')['id'],r['id'])
        self.req('/finance/receipts','POST',self.payment(fid,'60.11'),code=409)
        self.req('/finance/receipts','POST',self.payment(fid,'0.001'),code=422)
        self.req('/finance/receipts','POST',self.payment(fid,'0'),code=422)
        self.req('/finance/receipts','POST',self.payment(fid,'10',payment_date=TOMORROW),code=422)
        r2=self.req('/finance/receipts','POST',self.payment(fid,'60.10'),code=201)
        self.assertEqual(self.invoice(fid)['status'],'Paid')
        self.req(f'/records/fees/{fid}','DELETE',code=409)
        previous=self.report()['totals']['receipt_voids']
        v=self.req(f"/finance/receipts/{r['id']}/void",'POST',{'reason':'Correction test'})
        self.assertEqual(v['status'],'Voided')
        self.assertEqual(self.invoice(fid)['balance'],40.05)
        self.assertEqual(self.report()['totals']['receipt_voids'],round(previous+40.05,2))
        self.req(f"/finance/receipts/{r['id']}/void",'POST',{'reason':'Correction test'})
        self.req(f"/finance/receipts/{r['id']}/void",'POST',{'reason':'Different'},code=409)
        self.assertEqual(self.invoice(fid)['amount_paid'],60.10)

    def test_04_concurrent_overpayment_and_duplicate_reference(self):
        fid=self.issue(amount=100)
        p1,p2=self.payment(fid,70),self.payment(fid,70)
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            results=list(pool.map(lambda p:self.api('/finance/receipts','POST',p)[0],[p1,p2]))
        self.assertEqual(sorted(results),[201,409])
        p=self.payment(fid,10,method='Mobile money',reference='FIX-'+uuid.uuid4().hex)
        self.req('/finance/receipts','POST',p,code=201)
        self.req('/finance/receipts','POST',{**p,'request_id':uuid.uuid4().hex},code=409)
        self.req('/finance/receipts','POST',self.payment(fid,10,method='Bank transfer'),code=422)
        self.assertEqual(self.invoice(fid)['balance'],20)

    def test_05_expense_report_and_reversal(self):
        before=self.report()['totals']
        p=self.spend(expense_date=YESTERDAY)
        e=self.req('/finance/expenses','POST',p,code=201)
        self.assertTrue(e['voucher_no'].startswith('SMS-E-'))
        self.assertEqual(self.req('/finance/expenses','POST',p,code=201)['id'],e['id'])
        self.assertEqual(self.report(YESTERDAY,YESTERDAY)['totals']['expenses_posted'],11.35)
        self.req('/finance/expenses','POST',self.spend(amount='-1'),code=422)
        self.req('/finance/expenses','POST',self.spend(category='Bogus'),code=422)
        self.req('/finance/expenses','POST',self.spend(expense_date=TOMORROW),code=422)
        self.req(f"/finance/expenses/{e['id']}/void",'POST',{'reason':'Test correction'},role='headteacher',code=403)
        v=self.req(f"/finance/expenses/{e['id']}/void",'POST',{'reason':'Test correction'})
        self.assertEqual(v['status'],'Voided')
        after=self.report()['totals']
        self.assertEqual(after['expense_voids'],round(before['expense_voids']+11.35,2))
        self.assertEqual(self.report(YESTERDAY,YESTERDAY)['totals']['expenses_posted'],11.35)
        self.assertEqual(self.report(YESTERDAY,NOW)['totals']['expenditure'],0)
        self.req(f'/finance/reports?start={NOW}&end={YESTERDAY}',code=422)

    def test_06_bulk_billing_and_legacy_fee_guards(self):
        term='BULK '+uuid.uuid4().hex
        data={'class_id':1,'term':term,'amount':'2500.25','due_date':TOMORROW}
        result=self.req('/finance/invoices','POST',data,code=201)
        self.assertEqual(result['created'],3)
        again=self.req('/finance/invoices','POST',data,code=201)
        self.assertEqual(again['created'],0);self.assertEqual(again['skipped'],3)
        fid=result['invoice_ids'][0];x=self.invoice(fid)
        row={k:x[k] for k in ('student_id','term','amount_due','amount_paid','due_date')}
        self.req(f'/records/fees/{fid}','PUT',{**row,'amount_paid':10},code=409)
        self.req('/records/fees','POST',{**row,'term':'NOPE','amount_paid':10},code=422)
        self.req('/finance/receipts','POST',self.payment(fid,'10'),code=201)
        self.req(f'/records/fees/{fid}','PUT',{**row,'amount_paid':10,'amount_due':3000},code=409)
        self.req(f'/records/fees/{fid}','DELETE',code=409)
        self.req(f"/records/fees/{result['invoice_ids'][1]}",'DELETE')

    def test_07_reinit_preserves_ledger(self):
        from app.modules.finance_store import init_finance
        from app.storage import connect_storage
        from pathlib import Path
        db=Path(smoke.SchoolTest.tmp.name)/'test.sqlite3'
        with connect_storage(db) as con:
            before=con.execute('SELECT COUNT(*),SUM(amount_minor) FROM finance_opening').fetchone()
            receipts=con.execute('SELECT COUNT(*) FROM finance_payments').fetchone()[0]
            init_finance(con);init_finance(con)
            self.assertEqual(tuple(con.execute('SELECT COUNT(*),SUM(amount_minor) FROM finance_opening').fetchone()),tuple(before))
            self.assertEqual(con.execute('SELECT COUNT(*) FROM finance_payments').fetchone()[0],receipts)
            self.assertGreater(con.execute("SELECT count(*) FROM audit_log WHERE module IN ('finance_payments','finance_expenses')").fetchone()[0],0)

if __name__=='__main__':unittest.main()
