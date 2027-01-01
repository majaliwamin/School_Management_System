"""Administrator account lifecycle and explicit scope assignment."""
import re, sqlite3
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, StrictInt
from .auth import current_user
from .db import connect,password_hash
from .security import validate_password
from .permissions import ROLES, require
from .modules.catalog import field, Module
from dataclasses import asdict

router=APIRouter(prefix='/api/records/accounts',tags=['Accounts'])

ACCOUNT_MODULE=Module('accounts','User accounts','user account','staff',(
 field('username','Username'),
 field('role','Role','select',options=list(ROLES)),
 field('status','Status','select',options=['Active','Inactive','Pending approval']),
 field('class_ids','Assigned classes (teacher)','multirelation',required=False,relation='classes'),
 field('student_ids','Linked learners (student / parent)','multirelation',required=False,relation='students'),
 field('password','Password (new or reset)','password',required=False),
))
def metadata():
    return {**asdict(ACCOUNT_MODULE),'can_write':True,'can_delete':False,'fields':[{**f, 'sensitive':f['kind']=='password'} for f in ACCOUNT_MODULE.fields]}

class Account(BaseModel):
    username:str=Field(min_length=3,max_length=60)
    role:str
    status:str
    class_ids:list[StrictInt]=Field(default_factory=list,max_length=100)
    student_ids:list[StrictInt]=Field(default_factory=list,max_length=100)
    password:str|None=Field(default=None,max_length=300)

def validate(data,creating=False):
    if not re.fullmatch(r'[a-zA-Z0-9_.-]{3,60}',data.username): raise HTTPException(422,'Invalid username')
    if data.role not in ROLES or data.status not in ('Active','Inactive'): raise HTTPException(422,'Choose a valid role and Active or Inactive status to resolve an account request.')
    if creating or data.password: validate_password(data.password,data.username)
    if data.role=='teacher':
        if not data.class_ids or data.student_ids: raise HTTPException(422,'Teacher requires assigned classes only')
    elif data.role=='student':
        if len(set(data.student_ids))!=1 or data.class_ids: raise HTTPException(422,'Student requires exactly one linked learner')
    elif data.role=='parent':
        if not data.student_ids or data.class_ids: raise HTTPException(422,'Parent requires one or more linked learners')
    elif data.class_ids or data.student_ids: raise HTTPException(422,'This role cannot have class or learner links')

def record(con,uid):
    row=con.execute('SELECT id,username,role,active FROM users WHERE id=?',(uid,)).fetchone()
    if not row: raise HTTPException(404,'Account not found')
    status='Active' if row['active'] else 'Inactive'
    if not row['active']:
        event=con.execute("SELECT action FROM audit_log WHERE module='accounts' AND record_id=? AND action IN ('registration_request','create','update') ORDER BY id DESC LIMIT 1",(uid,)).fetchone()
        if event and event['action']=='registration_request':status='Pending approval'
    return {'id':row['id'],'username':row['username'],'role':row['role'],'status':status,'class_ids':[r[0] for r in con.execute('SELECT class_id FROM user_class_links WHERE user_id=? ORDER BY class_id',(uid,))],'student_ids':[r[0] for r in con.execute('SELECT student_id FROM user_student_links WHERE user_id=? ORDER BY student_id',(uid,))]}

def apply_links(con,uid,data):
    con.execute('DELETE FROM user_class_links WHERE user_id=?',(uid,))
    con.execute('DELETE FROM user_student_links WHERE user_id=?',(uid,))
    con.executemany('INSERT INTO user_class_links VALUES(?,?)',[(uid,id) for id in set(data.class_ids)])
    con.executemany('INSERT INTO user_student_links VALUES(?,?)',[(uid,id) for id in set(data.student_ids)])

def audit(con,user,action,uid):
    con.execute('INSERT INTO audit_log(actor,action,module,record_id) VALUES(?,?,?,?)',(user['username'],action,'accounts',uid))
def admin_guard(user,write=False): require(user,'accounts',write)

@router.get('')
def list_accounts(user=Depends(current_user)):
    admin_guard(user)
    with connect() as con:return [record(con,r['id']) for r in con.execute('SELECT id FROM users ORDER BY id')]

@router.post('',status_code=201)
def create_account(data:Account,user=Depends(current_user)):
    admin_guard(user,True);validate(data,True)
    try:
        with connect() as con:
            con.execute('BEGIN IMMEDIATE')
            cur=con.execute('INSERT INTO users(username,password_hash,role,active) VALUES(?,?,?,?)',(data.username,password_hash(data.password),data.role,int(data.status=='Active')))
            uid=cur.lastrowid;apply_links(con,uid,data);audit(con,user,'create',uid)
            return record(con,uid)
    except sqlite3.IntegrityError: raise HTTPException(409,'Username already exists or assignment is invalid')

@router.put('/{uid}')
def update_account(uid:int,data:Account,user=Depends(current_user)):
    admin_guard(user,True);validate(data)
    if uid==user['id'] and (data.role!='admin' or data.status!='Active'):raise HTTPException(409,'You cannot deactivate or demote your own administrator account')
    try:
        with connect() as con:
            con.execute('BEGIN IMMEDIATE')
            before=record(con,uid)
            con.execute('UPDATE users SET username=?,role=?,active=? WHERE id=?',(data.username,data.role,int(data.status=='Active'),uid))
            if data.password: con.execute('UPDATE users SET password_hash=? WHERE id=?',(password_hash(data.password),uid))
            apply_links(con,uid,data)
            # Invalidate all sessions on changes to access, identity or credential.
            if data.password or any(before[k]!=v for k,v in {'role':data.role,'status':data.status,'username':data.username,'class_ids':sorted(set(data.class_ids)),'student_ids':sorted(set(data.student_ids))}.items()):
                con.execute('DELETE FROM sessions WHERE user_id=?',(uid,))
                con.execute('DELETE FROM recovery_codes WHERE user_id=?',(uid,))
            audit(con,user,'update',uid);return record(con,uid)
    except sqlite3.IntegrityError: raise HTTPException(409,'Username already exists or assignment is invalid')

@router.delete('/{uid}')
def no_delete(uid:int,user=Depends(current_user)):
    admin_guard(user,True)
    raise HTTPException(405,'Deactivate accounts instead of deleting them')
