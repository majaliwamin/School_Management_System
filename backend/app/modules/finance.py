"""School finance: scoped billing, payment ledger, spending, receipts and cash reports."""
from datetime import date
import sqlite3
from fastapi import APIRouter, Depends, HTTPException
from ..auth import current_user
from ..db import connect
from ..permissions import scope
from ..school import profile
from .finance_store import today, minor, mwk, audit, invoice_data, linked_money, sync_paid

router=APIRouter(prefix='/api/finance',tags=['School finance'])
READ={'admin','headteacher','bursar','student','parent'}
STAFF={'admin','headteacher','bursar'}
WRITE={'admin','bursar'}
METHODS=['Cash','Bank transfer','Mobile money','Cheque','Other']
CATEGORIES=['Teaching materials','Staff costs','Utilities','Maintenance','Food & boarding','Transport','Administration','Other']

def allow(user,roles=READ):
    if user['role'] not in roles: raise HTTPException(403,'You do not have permission to access school finance')

def validate_keys(body, required, optional=()):
    if set(body)-set(required)-set(optional) or not set(required)<=set(body):
        raise HTTPException(422,'Missing or unexpected finance fields')

def clean_text(value,label,maxlen=160,required=True):
    if not isinstance(value,str) or len(value.strip())>maxlen or (required and not value.strip()):
        raise HTTPException(422,'Invalid '+label)
    return value.strip()

def day(value, label='date', past_only=False):
    try:
        if not isinstance(value,str): raise ValueError()
        result=date.fromisoformat(value).isoformat()
        if result!=value or (past_only and result>today()): raise ValueError()
        return result
    except (ValueError, TypeError): raise HTTPException(422,'Invalid '+label+(' (future dates are not allowed)' if past_only else ''))

def ident(value,label):
    if type(value) is not int or not 0<value<2**63-1: raise HTTPException(422,'Invalid '+label)
    return value

INVOICE_SQL="""SELECT f.*,s.first_name||' '||s.last_name learner,s.admission_no,s.class_id,COALESCE(h.form,c.name) form
FROM fees f JOIN students s ON s.id=f.student_id JOIN classes c ON c.id=s.class_id LEFT JOIN fee_form_history h ON h.fee_id=f.id"""

def scoped_invoices(con,user,extra='',args=()):
    where,params=scope(user,'fees','f')
    return con.execute(INVOICE_SQL+' WHERE ('+where+') '+extra+' ORDER BY f.term DESC,c.name,s.last_name,s.first_name',(*params,*args)).fetchall()

def fee(con,user,fid):
    rows=scoped_invoices(con,user,'AND f.id=?',(fid,))
    if not rows: raise HTTPException(404,'Fee invoice not found within your scope')
    return rows[0]

def receipt(row):
    r=dict(row)
    return {**{k:v for k,v in r.items() if k not in ('request_id','amount_minor','amount_billed_minor','balance_after_minor')},
            'receipt_no':f"SMS-R-{r['id']:07d}",'amount':mwk(r['amount_minor']),
            'amount_billed':mwk(r['amount_billed_minor']),'balance_after':mwk(r['balance_after_minor']),
            'status':'Voided' if r['void_date'] else 'Posted'}

def expense(row):
    r=dict(row)
    return {**{k:v for k,v in r.items() if k not in ('request_id','amount_minor')},
            'voucher_no':f"SMS-E-{r['id']:07d}",'amount':mwk(r['amount_minor']),
            'status':'Voided' if r['void_date'] else 'Posted'}

def invoices(con,user):
    as_of=today()
    return [invoice_data(con,r,as_of) for r in scoped_invoices(con,user)]

def balances(rows):
    return {key:mwk(sum(minor(r[field]) for r in rows)) for key,field in
            [('billed','amount_due'),('paid','amount_paid'),('outstanding','balance'),('arrears','arrears'),('opening_paid','opening_paid')]}

@router.get('/overview')
def overview(user=Depends(current_user)):
    allow(user)
    with connect() as con:
        con.execute('BEGIN')
        rows=invoices(con,user)
        result={'currency':'MWK','as_of':today(),'can_write':user['role'] in WRITE,
                'can_report':user['role'] in STAFF,'totals':balances(rows),'invoice_count':len(rows),
                'overdue_count':sum(r['arrears']>0 for r in rows),'methods':METHODS,'categories':CATEGORIES}
        if user['role'] in STAFF:
            result['cash']=cash_report(con,'0001-01-01',today())['totals']
        return result

@router.get('/invoices')
def list_invoices(user=Depends(current_user)):
    allow(user)
    with connect() as con:
        con.execute('BEGIN')
        return invoices(con,user)

@router.post('/invoices',status_code=201)
def issue(body:dict,user=Depends(current_user)):
    """Issue one invoice, or all active learners in a form; duplicate term bills skipped in bulk."""
    allow(user,WRITE)
    validate_keys(body,('term','amount','due_date'),('student_id','class_id'))
    if ('student_id' in body)==('class_id' in body):
        raise HTTPException(422,'Select one learner or one form')
    term=clean_text(body['term'],'term',120); amount=minor(body['amount'],positive=True); due=day(body['due_date'],'due date')
    try:
        with connect() as con:
            con.execute('BEGIN IMMEDIATE')
            if 'student_id' in body:
                target=ident(body['student_id'],'student')
                students=con.execute("SELECT id FROM students WHERE id=? AND status='Active'",(target,)).fetchall()
            else:
                target=ident(body['class_id'],'form')
                students=con.execute("SELECT id FROM students WHERE class_id=? AND status='Active' ORDER BY id",(target,)).fetchall()
            if not students: raise HTTPException(422,'No active learners found for this selection')
            created=[]; skipped=0
            for s in students:
                if con.execute('SELECT 1 FROM fees WHERE student_id=? AND lower(term)=lower(?)',(s['id'],term)).fetchone():
                    if 'student_id' in body: raise HTTPException(409,'Learner already has a fee invoice for this term')
                    skipped+=1;continue
                fid=con.execute('INSERT INTO fees(student_id,term,amount_due,amount_paid,due_date) VALUES(?,?,?,0,?)',
                                (s['id'],term,mwk(amount),due)).lastrowid
                audit(con,user,'issue','fees',fid);created.append(fid)
            return {'created':len(created),'skipped':skipped,'invoice_ids':created}
    except sqlite3.IntegrityError: raise HTTPException(409,'Invoice conflicts with an existing record')

@router.put('/invoices/{fid}/installments')
def installments(fid:int,body:dict,user=Depends(current_user)):
    allow(user,WRITE);validate_keys(body,('installments',))
    items=body['installments']
    if not isinstance(items,list) or len(items)>24: raise HTTPException(422,'Enter up to 24 instalments')
    plan=[]
    for item in items:
        if not isinstance(item,dict): raise HTTPException(422,'Invalid instalment')
        validate_keys(item,('due_date','amount'))
        plan.append((day(item['due_date'],'instalment due date'),minor(item['amount'],positive=True)))
    if len({x[0] for x in plan})!=len(plan): raise HTTPException(422,'Instalment due dates must be distinct')
    with connect() as con:
        con.execute('BEGIN IMMEDIATE')
        row=fee(con,user,fid)
        if plan and sum(x[1] for x in plan)!=minor(row['amount_due']):
            raise HTTPException(422,'Instalments must add up exactly to the billed amount')
        con.execute('DELETE FROM finance_installments WHERE fee_id=?',(fid,))
        con.executemany('INSERT INTO finance_installments(fee_id,due_date,amount_minor) VALUES(?,?,?)',
                        [(fid,d,a) for d,a in plan])
        audit(con,user,'set_installments','fees',fid)
        return invoice_data(con,row,today())

def transaction_fields(body, date_key):
    key=clean_text(body['request_id'],'request ID',100)
    if len(key)<12: raise HTTPException(422,'Request ID is too short')
    amount=minor(body['amount'],positive=True)
    posted=day(body[date_key],date_key.replace('_',' '),True)
    method=clean_text(body['method'],'payment method')
    if method not in METHODS: raise HTTPException(422,'Select an allowed payment method')
    ref=clean_text(body.get('reference',''),'reference',100,False)
    if method in ('Bank transfer','Mobile money','Cheque') and not ref:
        raise HTTPException(422,'A transaction reference is required for this method')
    return key,amount,posted,method,ref

def repeated(con,table,key,fields,user):
    row=con.execute(f'SELECT * FROM {table} WHERE request_id=?',(key,)).fetchone()
    if row and (row['created_by']!=user['username'] or any(row[k]!=v for k,v in fields.items())):
        raise HTTPException(409,'Request ID already used for a different transaction')
    return row

@router.get('/receipts')
def list_receipts(user=Depends(current_user)):
    allow(user)
    where,args=scope(user,'fees','f')
    with connect() as con:
        return [receipt(r) for r in con.execute('SELECT p.* FROM finance_payments p JOIN fees f ON f.id=p.fee_id WHERE '+where+' ORDER BY p.id DESC',args)]

@router.get('/receipts/{pid}')
def get_receipt(pid:int,user=Depends(current_user)):
    allow(user);where,args=scope(user,'fees','f')
    with connect() as con:
        row=con.execute('SELECT p.* FROM finance_payments p JOIN fees f ON f.id=p.fee_id WHERE p.id=? AND ('+where+')',(pid,*args)).fetchone()
        if not row: raise HTTPException(404,'Receipt not found within your scope')
        return receipt(row)

@router.post('/receipts',status_code=201)
def record_payment(body:dict,user=Depends(current_user)):
    allow(user,WRITE);validate_keys(body,('fee_id','request_id','amount','payment_date','method'),('reference',))
    fid=ident(body['fee_id'],'fee invoice');key,amount,posted,method,ref=transaction_fields(body,'payment_date')
    fields={'fee_id':fid,'amount_minor':amount,'payment_date':posted,'method':method,'reference':ref}
    with connect() as con:
        con.execute('BEGIN IMMEDIATE')
        row=fee(con,user,fid)
        previous=repeated(con,'finance_payments',key,fields,user)
        if previous:return receipt(previous)
        billed,paid=minor(row['amount_due']),minor(row['amount_paid'])
        if amount>billed-paid: raise HTTPException(409,'Payment exceeds the outstanding invoice balance')
        if ref and method!='Cash' and con.execute("SELECT 1 FROM finance_payments WHERE method=? AND lower(reference)=lower(?) AND void_date IS NULL",(method,ref)).fetchone():
            raise HTTPException(409,'Payment reference is already recorded')
        pid=con.execute('''INSERT INTO finance_payments(fee_id,request_id,amount_minor,payment_date,method,reference,
            learner,admission_no,form,term,amount_billed_minor,balance_after_minor,created_by)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)''',(fid,key,amount,posted,method,ref,row['learner'],row['admission_no'],row['form'],row['term'],billed,billed-paid-amount,user['username'])).lastrowid
        sync_paid(con,fid);audit(con,user,'post','finance_payments',pid)
        return receipt(con.execute('SELECT * FROM finance_payments WHERE id=?',(pid,)).fetchone())

def void(con,table,pid,body,user):
    validate_keys(body,('reason',))
    reason=clean_text(body['reason'],'void reason',250)
    row=con.execute(f'SELECT * FROM {table} WHERE id=?',(pid,)).fetchone()
    if not row: raise HTTPException(404,'Transaction not found')
    if row['void_date']:
        if row['void_reason']==reason and row['void_by']==user['username']: return row
        raise HTTPException(409,'Transaction is already voided')
    con.execute(f'UPDATE {table} SET void_date=?,void_by=?,void_reason=? WHERE id=?',(today(),user['username'],reason,pid))
    if table=='finance_payments':sync_paid(con,row['fee_id'])
    audit(con,user,'void',table,pid)
    return con.execute(f'SELECT * FROM {table} WHERE id=?',(pid,)).fetchone()

@router.post('/receipts/{pid}/void')
def void_receipt(pid:int,body:dict,user=Depends(current_user)):
    allow(user,WRITE)
    with connect() as con:
        con.execute('BEGIN IMMEDIATE')
        return receipt(void(con,'finance_payments',pid,body,user))

@router.get('/expenses')
def list_expenses(user=Depends(current_user)):
    allow(user,STAFF)
    with connect() as con:
        return [expense(r) for r in con.execute('SELECT * FROM finance_expenses ORDER BY id DESC')]

@router.post('/expenses',status_code=201)
def record_expense(body:dict,user=Depends(current_user)):
    allow(user,WRITE);validate_keys(body,('request_id','amount','expense_date','method','category','payee','description'),('reference',))
    key,amount,posted,method,ref=transaction_fields(body,'expense_date')
    category=clean_text(body['category'],'expense category')
    if category not in CATEGORIES: raise HTTPException(422,'Select an expense category')
    payee=clean_text(body['payee'],'payee',120);description=clean_text(body['description'],'description',250)
    fields={'amount_minor':amount,'expense_date':posted,'method':method,'reference':ref,'category':category,'payee':payee,'description':description}
    with connect() as con:
        con.execute('BEGIN IMMEDIATE')
        previous=repeated(con,'finance_expenses',key,fields,user)
        if previous:return expense(previous)
        if ref and method!='Cash' and con.execute("SELECT 1 FROM finance_expenses WHERE method=? AND lower(reference)=lower(?) AND void_date IS NULL",(method,ref)).fetchone():
            raise HTTPException(409,'Expense reference is already recorded')
        eid=con.execute('INSERT INTO finance_expenses(request_id,'+','.join(fields)+',created_by) VALUES('+','.join('?' for _ in range(len(fields)+2))+')',(key,*fields.values(),user['username'])).lastrowid
        audit(con,user,'post','finance_expenses',eid)
        return expense(con.execute('SELECT * FROM finance_expenses WHERE id=?',(eid,)).fetchone())

@router.post('/expenses/{eid}/void')
def void_expense(eid:int,body:dict,user=Depends(current_user)):
    allow(user,WRITE)
    with connect() as con:
        con.execute('BEGIN IMMEDIATE')
        return expense(void(con,'finance_expenses',eid,body,user))

def cash_report(con,start,end):
    """Cash movement by transaction date; voids reverse on their actual void date."""
    events=[]; categories={}
    receipts=refunds=expenses=reversed_expenses=0
    for r in con.execute('SELECT * FROM finance_payments WHERE payment_date BETWEEN ? AND ? OR void_date BETWEEN ? AND ?',(start,end,start,end)):
        ref=f"SMS-R-{r['id']:07d}"; amount=r['amount_minor']
        if start<=r['payment_date']<=end:
            receipts+=amount;events.append((r['payment_date'],'Fee receipt',ref,r['learner'],amount))
        if r['void_date'] and start<=r['void_date']<=end:
            refunds+=amount;events.append((r['void_date'],'Receipt void',ref,r['learner'],-amount))
    for r in con.execute('SELECT * FROM finance_expenses WHERE expense_date BETWEEN ? AND ? OR void_date BETWEEN ? AND ?',(start,end,start,end)):
        ref=f"SMS-E-{r['id']:07d}";amount=r['amount_minor'];cat=r['category']
        if start<=r['expense_date']<=end:
            expenses+=amount;categories[cat]=categories.get(cat,0)+amount;events.append((r['expense_date'],'Expense',ref,r['payee'],-amount))
        if r['void_date'] and start<=r['void_date']<=end:
            reversed_expenses+=amount;categories[cat]=categories.get(cat,0)-amount;events.append((r['void_date'],'Expense void',ref,r['payee'],amount))
    collected=receipts-refunds; spent=expenses-reversed_expenses
    return {'totals':{'receipts':mwk(receipts),'receipt_voids':mwk(refunds),'collections':mwk(collected),
        'expenses_posted':mwk(expenses),'expense_voids':mwk(reversed_expenses),'expenditure':mwk(spent),'net_cash':mwk(collected-spent)},
        'categories':[{'category':k,'net_expense':mwk(v)} for k,v in sorted(categories.items())],
        'transactions':[{'date':d,'type':t,'number':n,'party':p,'cash_change':mwk(a)} for d,t,n,p,a in sorted(events)]}

@router.get('/reports')
def reports(start:str,end:str,user=Depends(current_user)):
    allow(user,STAFF)
    start,end=day(start,'start date',True),day(end,'end date',True)
    if start>end: raise HTTPException(422,'Start date must precede or equal end date')
    with connect() as con:
        con.execute('BEGIN')
        rows=invoices(con,user)
        groups={}
        for r in rows: groups.setdefault((r['term'],r['form']),[]).append(r)
        return {'school':profile(),'currency':'MWK','start':start,'end':end,'balance_as_of':today(),
                'balances':balances(rows),'by_form_term':[{'term':term,'form':form,**balances(values)} for (term,form),values in sorted(groups.items())],
                'arrears':[{'id':r['id'],'learner':r['learner'],'admission_no':r['admission_no'],'form':r['form'],'term':r['term'],'arrears':r['arrears'],'balance':r['balance']} for r in rows if r['arrears']>0],
                **cash_report(con,start,end)}
