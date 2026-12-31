"""Portable encrypted recovery files. Restore is intentionally offline-only.

Automatic copies run daily while the service is awake when BACKUP_DIR and
BACKUP_KEY are configured. Keep that directory on an independent durable
backup destination; a Render free service filesystem is NOT durable.
"""
import asyncio, base64, hashlib, hmac, json, logging, os, secrets, sqlite3
from datetime import datetime, timezone
from pathlib import Path
from cryptography.fernet import Fernet, InvalidToken
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from .auth import current_user
from .db import connect, password_hash, init_db
from .storage import backend_name, reset_identities
from .modules.finance_store import audit
from .modules.catalog import MODULES

logger=logging.getLogger(__name__)
router=APIRouter(prefix='/api/operations/backup',tags=['Recovery'])

# Foreign-key order. Authentication tokens and rate-limit entries are never copied.
TABLES=('app_meta','users','terms','subjects','classes','students','staff','attendance','fees','exams','timetable',
        'user_class_links','user_student_links','audit_log','exam_grade_bands','exam_sessions','exam_papers','exam_roster','exam_marks',
        'finance_opening','finance_installments','finance_payments','finance_expenses','school_years','school_settings','school_periods',
        'school_fee_templates','promotions','fee_form_history')
LEGACY_TABLES=TABLES
TABLES=TABLES+tuple(m.slug for m in MODULES if m.slug not in TABLES)
V08_TABLES=tuple(t for t in TABLES if t not in {'admissions','staff_attendance','discipline','exam_preparation','bank_entries','payroll_disbursements','guardian_contacts','notification_queue'})
TABLES=TABLES+('notification_dispatches',)
MAGIC=b'SMSRECOVERY1\n'
MAX_BYTES=50*1024*1024

def utcnow():return datetime.now(timezone.utc)
def key_for(passphrase,salt):
    return base64.urlsafe_b64encode(hashlib.pbkdf2_hmac('sha256',passphrase.encode(),salt,600_000,dklen=32))
def encrypt(data,passphrase):
    salt=secrets.token_bytes(16)
    raw=json.dumps(data,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode()
    if len(raw)>MAX_BYTES:raise ValueError('Recovery data exceeds the portable backup size limit')
    return MAGIC+salt+Fernet(key_for(passphrase,salt)).encrypt(raw)
def decrypt(blob,passphrase):
    if not blob.startswith(MAGIC) or len(blob)>MAX_BYTES*2:raise ValueError('Invalid recovery file')
    raw=blob[len(MAGIC):]
    try:data=json.loads(Fernet(key_for(passphrase,raw[:16])).decrypt(raw[16:]))
    except (InvalidToken,ValueError):raise ValueError('Recovery file is damaged or the passphrase is incorrect') from None
    if data.get('format')!=1 or set(data.get('tables',{})) not in (set(TABLES),set(LEGACY_TABLES),set(V08_TABLES)):
        raise ValueError('Unsupported recovery schema')
    return data

def snapshot(con):
    return {'format':1,'created_at':utcnow().isoformat(),'demo':os.environ.get('SMS_DEMO_MODE','1')=='1',
        'tables':{t:[dict(r) for r in con.execute(f'SELECT * FROM {t}')] for t in TABLES}}

def export(passphrase):
    with connect() as con:
        con.execute('BEGIN')
        return encrypt(snapshot(con),passphrase)

def restore(blob,passphrase):
    """Only to an empty target; never replace/delete school records in place."""
    data=decrypt(blob,passphrase)
    demo=os.environ.get('SMS_DEMO_MODE','1')=='1'
    if bool(data['demo'])!=demo:raise ValueError('Recovery mode must match the source (demo or production)')
    init_db(schema_only=True)
    with connect() as con:
        con.execute('BEGIN IMMEDIATE')
        for table in TABLES:
            if con.execute(f'SELECT 1 FROM {table} LIMIT 1').fetchone():raise ValueError('Restore target must be empty. Create a separate target database.')
        for table in TABLES:
            # Get metadata once, from a zero-row result, then close the cursor.
            cur=con.execute(f'SELECT * FROM {table} WHERE 1=0')
            if hasattr(cur,'_cur'):
                columns={x.name for x in cur._cur.description};cur._cur.close()
            else:
                columns={x[0] for x in cur.description};cur.close()
            for row in data['tables'].get(table,[]):
                if not isinstance(row,dict) or not row or not set(row)<=columns:
                    raise ValueError('Invalid recovery row or column')
                keys=list(row)
                con.execute(f'INSERT INTO {table} ({",".join(keys)}) VALUES ({",".join("?" for _ in keys)})',tuple(row.values()))
        reset_identities(con)
    # Run ordinary idempotent migrations after the copy, including fresh schema additions.
    init_db()

def auto_config():
    directory=os.environ.get('SMS_BACKUP_DIR','');key=os.environ.get('SMS_BACKUP_KEY','')
    return Path(directory) if directory and len(key)>=16 else None,key

def automatic_backup():
    directory,key=auto_config()
    if directory is None:return False
    directory.mkdir(mode=0o700,parents=True,exist_ok=True)
    name='school-backup-'+utcnow().strftime('%Y-%m-%d')+'.smsbackup'
    target=directory/name
    if target.exists():return True
    blob=export(key)
    temp=directory/(name+'.'+secrets.token_hex(4)+'.tmp')
    try:
        with os.fdopen(os.open(temp,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),'wb') as f:
            f.write(blob);f.flush();os.fsync(f.fileno())
        os.replace(temp,target)
    finally:temp.unlink(missing_ok=True)
    return True

async def backup_loop():
    while True:
        try:await asyncio.to_thread(automatic_backup)
        except Exception:logger.exception('Scheduled school backup failed; check the configured destination')
        await asyncio.sleep(3600)

class ExportRequest(BaseModel):
    current_password:str=Field(max_length=300)
    backup_passphrase:str=Field(min_length=8,max_length=300)

def admin(user):
    if user['role']!='admin':raise HTTPException(403,'Administrator access is required')

@router.get('/status')
def status(user=Depends(current_user)):
    admin(user)
    directory,_=auto_config();latest=None
    if directory and directory.is_dir():
        files=sorted(directory.glob('school-backup-????-??-??.smsbackup'))
        if files:latest=files[-1].name
    return {'storage':backend_name(),'scheduled':directory is not None,'latest':latest,'demo':os.environ.get('SMS_DEMO_MODE','1')=='1',
            'note':'Daily copies run while the server is active. Keep them on a separate durable destination.' if directory else 'Scheduled copies need SMS_BACKUP_DIR and SMS_BACKUP_KEY. Encrypted manual downloads are available.'}

@router.post('/export')
def download(body:ExportRequest,user=Depends(current_user)):
    admin(user)
    if body.backup_passphrase==body.current_password:raise HTTPException(422,'Use a different recovery passphrase from your sign-in password.')
    with connect() as con:
        con.execute('BEGIN IMMEDIATE')
        row=con.execute('SELECT password_hash FROM users WHERE id=? AND active=1',(user['id'],)).fetchone()
        if not row or not hmac.compare_digest(password_hash(body.current_password,row['password_hash'].split(':')[0]),row['password_hash']):
            raise HTTPException(403,'Current password is incorrect')
        audit(con,user,'encrypted_export','backups',0)
        try:blob=encrypt(snapshot(con),body.backup_passphrase)
        except ValueError as e:raise HTTPException(413,str(e))
    return {'filename':'school-backup-'+utcnow().strftime('%Y%m%d-%H%M%S')+'.smsbackup','content_base64':base64.b64encode(blob).decode()}

if __name__=='__main__':
    import argparse, getpass
    parser=argparse.ArgumentParser(description='Create or restore encrypted school recovery files; operate on a separate database.')
    parser.add_argument('action',choices=['export','restore','scheduled'])
    parser.add_argument('file',nargs='?')
    args=parser.parse_args()
    if args.action=='scheduled':
        if not automatic_backup():raise SystemExit('Configure SMS_BACKUP_DIR and SMS_BACKUP_KEY first.')
    else:
        if not args.file:parser.error('A recovery-file path is required')
        key=os.environ.get('SMS_BACKUP_KEY') or getpass.getpass('Recovery passphrase: ')
        if len(key)<8:raise SystemExit('Use a recovery passphrase of at least 8 characters.')
        target=Path(args.file)
        if args.action=='export':
            with os.fdopen(os.open(target,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),'wb') as f:f.write(export(key))
        else:restore(target.read_bytes(),key)
        print('Recovery '+args.action+' completed.')
