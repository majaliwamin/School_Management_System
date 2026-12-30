"""Finance schema and exact MWK arithmetic, shared with the legacy fee API."""
from datetime import datetime
from decimal import Decimal, InvalidOperation
from zoneinfo import ZoneInfo
from fastapi import HTTPException

def today():
    return datetime.now(ZoneInfo('Africa/Blantyre')).date().isoformat()

def minor(value, *, positive=False):
    try:
        if isinstance(value, bool): raise ValueError()
        amount = Decimal(str(value))
        if not amount.is_finite() or amount < 0 or amount > Decimal('1000000000000'):
            raise ValueError()
        cents = amount * 100
        if cents != cents.to_integral_value() or (positive and cents == 0): raise ValueError()
        return int(cents)
    except (InvalidOperation, TypeError, ValueError, OverflowError):
        raise HTTPException(422, 'Enter a valid MWK amount with at most two decimal places')

def mwk(cents):
    return cents / 100

def audit(con, user, action, module, ident):
    con.execute('INSERT INTO audit_log(actor,action,module,record_id) VALUES(?,?,?,?)',
                (user['username'],action,module,ident))

def init_finance(con,migrate=True):
    # No receipt date or payment method was stored in the legacy fees table.
    # Import the existing paid total once as an explicitly undated opening credit.
    con.execute("""CREATE TABLE IF NOT EXISTS finance_opening(
        fee_id INTEGER PRIMARY KEY REFERENCES fees(id) ON DELETE RESTRICT,
        amount_minor INTEGER NOT NULL CHECK(amount_minor > 0))""")
    con.execute("""CREATE TABLE IF NOT EXISTS finance_installments(
        id INTEGER PRIMARY KEY, fee_id INTEGER NOT NULL REFERENCES fees(id) ON DELETE CASCADE,
        due_date TEXT NOT NULL, amount_minor INTEGER NOT NULL CHECK(amount_minor > 0),
        UNIQUE(fee_id,due_date))""")
    con.execute("""CREATE TABLE IF NOT EXISTS finance_payments(
        id INTEGER PRIMARY KEY AUTOINCREMENT, fee_id INTEGER NOT NULL REFERENCES fees(id) ON DELETE RESTRICT,
        request_id TEXT NOT NULL UNIQUE, amount_minor INTEGER NOT NULL CHECK(amount_minor > 0),
        payment_date TEXT NOT NULL, method TEXT NOT NULL, reference TEXT NOT NULL,
        learner TEXT NOT NULL, admission_no TEXT NOT NULL, form TEXT NOT NULL, term TEXT NOT NULL,
        amount_billed_minor INTEGER NOT NULL, balance_after_minor INTEGER NOT NULL CHECK(balance_after_minor>=0),
        created_by TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        void_date TEXT, void_by TEXT, void_reason TEXT)""")
    con.execute("""CREATE TABLE IF NOT EXISTS finance_expenses(
        id INTEGER PRIMARY KEY AUTOINCREMENT, request_id TEXT NOT NULL UNIQUE,
        amount_minor INTEGER NOT NULL CHECK(amount_minor > 0), expense_date TEXT NOT NULL,
        category TEXT NOT NULL, payee TEXT NOT NULL, description TEXT NOT NULL, method TEXT NOT NULL,
        reference TEXT NOT NULL, created_by TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        void_date TEXT, void_by TEXT, void_reason TEXT)""")
    con.execute('CREATE INDEX IF NOT EXISTS finance_payments_fee ON finance_payments(fee_id)')
    con.execute('CREATE INDEX IF NOT EXISTS finance_payments_date ON finance_payments(payment_date)')
    con.execute('CREATE INDEX IF NOT EXISTS finance_expenses_date ON finance_expenses(expense_date)')
    if migrate and not con.execute("SELECT 1 FROM app_meta WHERE key='finance_ledger_v1'").fetchone():
        for r in con.execute('SELECT id,amount_due,amount_paid FROM fees').fetchall():
            # Historical CRUD accepted at most two decimals and prevented overpayment.
            billed, paid = minor(r['amount_due']), minor(r['amount_paid'])
            if paid > billed: raise RuntimeError('Legacy fee credits exceed billed amount; reconcile before migration.')
            if paid:
                con.execute('INSERT INTO finance_opening VALUES(?,?)',(r['id'],paid))
        con.execute("INSERT INTO app_meta VALUES('finance_ledger_v1','yes')")

def linked_money(con, fee_id):
    return bool(con.execute('SELECT 1 FROM finance_opening WHERE fee_id=? UNION ALL SELECT 1 FROM finance_payments WHERE fee_id=? LIMIT 1',(fee_id,fee_id)).fetchone())

def protect_legacy_fee(con, row, record_id=None):
    if con.execute('SELECT 1 FROM fees WHERE id!=? AND student_id=? AND lower(term)=lower(?)',(record_id or 0,row['student_id'],row['term'])).fetchone():
        raise HTTPException(409,'Learner already has a fee invoice for this term')
    if record_id is None:
        if minor(row['amount_paid']) != 0:
            raise HTTPException(422,'Create the fee with zero paid; record payments in School finance')
        return
    old=con.execute('SELECT * FROM fees WHERE id=?',(record_id,)).fetchone()
    if minor(row['amount_paid']) != minor(old['amount_paid']):
        raise HTTPException(409,'Paid amounts are ledger-controlled. Record or void a receipt instead.')
    if (linked_money(con,record_id) or con.execute('SELECT 1 FROM finance_installments WHERE fee_id=?',(record_id,)).fetchone()):
        if any(row[k]!=old[k] for k in ('student_id','term','amount_due','due_date')):
            raise HTTPException(409,'This fee has a payment history or instalment plan; its original billing details are locked.')

def sync_paid(con,fee_id):
    total=con.execute('''SELECT COALESCE((SELECT amount_minor FROM finance_opening WHERE fee_id=?),0)
        + COALESCE((SELECT SUM(amount_minor) FROM finance_payments WHERE fee_id=? AND void_date IS NULL),0)''',
        (fee_id,fee_id)).fetchone()[0]
    con.execute('UPDATE fees SET amount_paid=? WHERE id=?',(mwk(total),fee_id))
    return total

def invoice_data(con, row, as_of):
    billed, paid = minor(row['amount_due']),minor(row['amount_paid'])
    opening=con.execute('SELECT amount_minor FROM finance_opening WHERE fee_id=?',(row['id'],)).fetchone()
    entries=con.execute('SELECT due_date,amount_minor FROM finance_installments WHERE fee_id=? ORDER BY due_date',(row['id'],)).fetchall()
    remaining=paid
    installments=[]
    for item in entries or [{'due_date':row['due_date'],'amount_minor':billed}]:
        amount=item['amount_minor']; applied=min(remaining,amount); remaining-=applied
        balance=amount-applied
        installments.append({'due_date':item['due_date'],'amount':mwk(amount),'paid':mwk(applied),
                             'balance':mwk(balance),'overdue':bool(balance and item['due_date']<as_of)})
    arrears=sum(minor(i['balance']) for i in installments if i['overdue'])
    status='Paid' if paid==billed else 'Overdue' if arrears else 'Part paid' if paid else 'Unpaid'
    return {**dict(row),'opening_paid':mwk(opening[0]) if opening else 0,'balance':mwk(billed-paid),
            'arrears':mwk(arrears),'status':status,'installments':installments,'custom_plan':bool(entries),
            'billing_locked':linked_money(con,row['id']) or bool(entries)}
