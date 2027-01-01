import hashlib, hmac, secrets, time, re
from typing import Annotated, Literal
from fastapi import APIRouter, Depends, HTTPException, Header, Request
from pydantic import BaseModel, Field, ConfigDict
from .db import connect, password_hash
from .security import validate_password, login_keys, throttle_check, throttle_fail, throttle_clear

router=APIRouter(prefix='/api/auth',tags=['Authentication'])
DUMMY_HASH=password_hash('placeholder','00'*16)
class Credentials(BaseModel):
    username: str=Field(max_length=100)
    password: str=Field(max_length=300)
    portal: Literal['admin','headteacher','teacher','bursar','student','parent']|None=None

def current_user(authorization: Annotated[str | None,Header()]=None):
    if not authorization or not authorization.startswith('Bearer '): raise HTTPException(401,'Sign in required')
    token=authorization[7:]
    if len(token)!=64: raise HTTPException(401,'Invalid session')
    digest=hashlib.sha256(token.encode()).hexdigest()
    with connect() as con:
        user=con.execute('SELECT u.id,u.username,u.role FROM users u JOIN sessions s ON s.user_id=u.id WHERE s.token_hash=? AND s.expires>? AND u.active=1',(digest,int(time.time()))).fetchone()
    if not user: raise HTTPException(401,'Session expired or invalid')
    return dict(user)

@router.post('/login')
def login(data: Credentials,request: Request):
    keys=login_keys(data.username,request.client.host if request.client else 'unknown')
    error=None
    with connect() as con:
        con.execute('BEGIN IMMEDIATE')
        retry=throttle_check(con,keys)
        if retry:
            error=HTTPException(429,'Too many sign-in attempts. Try again in a few minutes.',headers={'Retry-After':str(retry)})
        else:
            user=con.execute('SELECT * FROM users WHERE username=?',(data.username,)).fetchone()
            expected=user['password_hash'] if user else DUMMY_HASH
            actual=password_hash(data.password,expected.split(':')[0])
            if not user or not hmac.compare_digest(actual,expected) or not user['active']:
                throttle_fail(con,keys)
                error=HTTPException(401,'Incorrect username or password')
            elif data.portal is not None and data.portal!=user['role']:
                error=HTTPException(403,'This account belongs to a different portal. Select the correct portal.')
            else:
                throttle_clear(con,keys)
                token=secrets.token_hex(32)
                con.execute('DELETE FROM sessions WHERE expires<=?',(int(time.time()),))
                con.execute('INSERT INTO sessions VALUES(?,?,?)',(hashlib.sha256(token.encode()).hexdigest(),user['id'],int(time.time())+28800))
                con.execute('INSERT INTO audit_log(actor,action,module,record_id) VALUES(?,?,?,?)',(user['username'],'login','accounts',user['id']))
    # Raise after commit so failed attempts persist.
    if error: raise error
    return {'token':token,'user':{'username':user['username'],'role':user['role']}}

class RegistrationRequest(BaseModel):
    model_config=ConfigDict(extra='forbid')
    username:str=Field(min_length=3,max_length=60)
    password:str=Field(max_length=300)
    role:Literal['teacher','student','parent']

@router.post('/register',status_code=202)
def register(data:RegistrationRequest,request:Request):
    # Self-registration never grants a session or access to school records.
    username=data.username.strip().lower()
    if not re.fullmatch(r'[a-z0-9_.-]{3,60}',username):
        raise HTTPException(422,'Use 3–60 letters, numbers, full stops, underscores or hyphens.')
    if username in {'admin','headteacher','teacher','bursar','student','parent','individual'}:
        raise HTTPException(422,'Choose a personal username, not a portal name.')
    validate_password(data.password,username)
    host=request.client.host if request.client else 'unknown'
    # A registration-specific per-network budget, including accepted and duplicate attempts.
    keys=login_keys('registration','registration:'+host)
    with connect() as con:
        con.execute('BEGIN IMMEDIATE')
        retry=throttle_check(con,keys)
        if retry:raise HTTPException(429,'Too many registration requests. Try again in a few minutes.',headers={'Retry-After':str(retry)})
        throttle_fail(con,keys)
        # Uniform response for existing usernames; never overwrite any account.
        existing=con.execute('SELECT 1 FROM users WHERE LOWER(username)=?',(username,)).fetchone()
        hashed=password_hash(data.password)
        if not existing:
            cur=con.execute('INSERT INTO users(username,password_hash,role,active) VALUES(?,?,?,0)',(username,hashed,data.role))
            con.execute('INSERT INTO audit_log(actor,action,module,record_id) VALUES(?,?,?,?)',(username,'registration_request','accounts',cur.lastrowid))
    return {'message':'If your username is available, your account request has been submitted. Contact the school administrator for verification and activation.'}

@router.get('/me')
def me(user=Depends(current_user)): return user

@router.post('/logout')
def logout(authorization: Annotated[str,Header()],user=Depends(current_user)):
    with connect() as con: con.execute('DELETE FROM sessions WHERE token_hash=?',(hashlib.sha256(authorization[7:].encode()).hexdigest(),))
    return {'ok':True}

class PasswordChange(BaseModel):
    current_password: str=Field(max_length=300)
    new_password: str=Field(max_length=300)

@router.post('/password')
def change_password(data: PasswordChange,user=Depends(current_user)):
    validate_password(data.new_password,user['username'])
    with connect() as con:
        con.execute('BEGIN IMMEDIATE')
        row=con.execute('SELECT password_hash FROM users WHERE id=? AND active=1',(user['id'],)).fetchone()
        if not row or not hmac.compare_digest(password_hash(data.current_password,row['password_hash'].split(':')[0]),row['password_hash']):
            raise HTTPException(403,'Current password is incorrect')
        new=password_hash(data.new_password)
        con.execute('UPDATE users SET password_hash=? WHERE id=?',(new,user['id']))
        con.execute('DELETE FROM sessions WHERE user_id=?',(user['id'],))
        con.execute('DELETE FROM recovery_codes WHERE user_id=?',(user['id'],))
        con.execute('INSERT INTO audit_log(actor,action,module,record_id) VALUES(?,?,?,?)',(user['username'],'password_change','accounts',user['id']))
    return {'ok':True}

class RecoveryIssue(BaseModel):
    account_id:int=Field(gt=0)
    current_password:str=Field(max_length=300)

@router.post('/recovery/issue')
def issue_recovery(data:RecoveryIssue,user=Depends(current_user)):
    if user['role']!='admin':raise HTTPException(403,'Administrator access required')
    with connect() as con:
        con.execute('BEGIN IMMEDIATE')
        admin=con.execute('SELECT password_hash FROM users WHERE id=?',(user['id'],)).fetchone()
        if not hmac.compare_digest(password_hash(data.current_password,admin['password_hash'].split(':')[0]),admin['password_hash']):
            raise HTTPException(403,'Current password is incorrect')
        target=con.execute('SELECT id,username,role,active FROM users WHERE id=?',(data.account_id,)).fetchone()
        if not target or not target['active']:raise HTTPException(404,'Active account not found')
        if target['role']=='admin':raise HTTPException(422,'Administrator recovery requires the existing administrator reset or secure hosting recovery')
        code=secrets.token_urlsafe(32)
        con.execute('DELETE FROM recovery_codes WHERE user_id=? OR expires<=?',(target['id'],int(time.time())))
        con.execute('INSERT INTO recovery_codes(user_id,code_hash,expires) VALUES(?,?,?)',(target['id'],hashlib.sha256(code.encode()).hexdigest(),int(time.time())+900))
        con.execute('INSERT INTO audit_log(actor,action,module,record_id) VALUES(?,?,?,?)',(user['username'],'recovery_issue','accounts',target['id']))
        return {'code':code,'username':target['username'],'expires_minutes':15}

class RecoveryRedeem(BaseModel):
    username:str=Field(max_length=100)
    code:str=Field(min_length=20,max_length=100)
    new_password:str=Field(max_length=300)

@router.post('/recovery/redeem')
def redeem_recovery(data:RecoveryRedeem,request:Request):
    validate_password(data.new_password,data.username)
    keys=login_keys('recovery:'+data.username,request.client.host if request.client else 'unknown')
    error=None
    with connect() as con:
        con.execute('BEGIN IMMEDIATE')
        retry=throttle_check(con,keys)
        if retry:error=HTTPException(429,'Try again later',headers={'Retry-After':str(retry)})
        else:
            row=con.execute('SELECT u.id,u.username FROM recovery_codes c JOIN users u ON u.id=c.user_id WHERE c.code_hash=? AND c.expires>? AND u.username=? AND u.active=1 AND u.role!=?',(hashlib.sha256(data.code.encode()).hexdigest(),int(time.time()),data.username,'admin')).fetchone()
            if not row:
                throttle_fail(con,keys);error=HTTPException(400,'Invalid or expired recovery code')
            else:
                con.execute('UPDATE users SET password_hash=? WHERE id=?',(password_hash(data.new_password),row['id']))
                con.execute('DELETE FROM recovery_codes WHERE user_id=?',(row['id'],))
                con.execute('DELETE FROM sessions WHERE user_id=?',(row['id'],))
                throttle_clear(con,keys)
                con.execute('INSERT INTO audit_log(actor,action,module,record_id) VALUES(?,?,?,?)',(row['username'],'recovery_redeem','accounts',row['id']))
    if error:raise error
    return {'ok':True}
