import hashlib, hmac, secrets, time
from typing import Annotated, Literal
from fastapi import APIRouter, Depends, HTTPException, Header
from pydantic import BaseModel, Field
from .db import connect, password_hash

router=APIRouter(prefix='/api/auth',tags=['Authentication'])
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
def login(data: Credentials):
    with connect() as con:
        user=con.execute('SELECT * FROM users WHERE username=?',(data.username,)).fetchone()
        expected=user['password_hash'] if user else password_hash('placeholder', '00'*16)
        actual=password_hash(data.password,expected.split(':')[0])
        if not user or not hmac.compare_digest(actual,expected) or not user['active']: raise HTTPException(401,'Incorrect username or password')
        if data.portal is not None and data.portal!=user['role']: raise HTTPException(403,'This account belongs to a different portal. Select the correct portal.')
        token=secrets.token_hex(32)
        con.execute('DELETE FROM sessions WHERE expires<=?',(int(time.time()),))
        con.execute('INSERT INTO sessions VALUES(?,?,?)',(hashlib.sha256(token.encode()).hexdigest(),user['id'],int(time.time())+28800))
    return {'token':token,'user':{'username':user['username'],'role':user['role']}}

@router.get('/me')
def me(user=Depends(current_user)): return user

@router.post('/logout')
def logout(authorization: Annotated[str,Header()],user=Depends(current_user)):
    with connect() as con: con.execute('DELETE FROM sessions WHERE token_hash=?',(hashlib.sha256(authorization[7:].encode()).hexdigest(),))
    return {'ok':True}

class PasswordChange(BaseModel):
    current_password: str=Field(max_length=300)
    new_password: str=Field(min_length=12,max_length=300)

@router.post('/password')
def change_password(data: PasswordChange,user=Depends(current_user)):
    with connect() as con:
        con.execute('BEGIN IMMEDIATE')
        row=con.execute('SELECT password_hash FROM users WHERE id=? AND active=1',(user['id'],)).fetchone()
        if not row or not hmac.compare_digest(password_hash(data.current_password,row['password_hash'].split(':')[0]),row['password_hash']):
            raise HTTPException(403,'Current password is incorrect')
        new=password_hash(data.new_password)
        con.execute('UPDATE users SET password_hash=? WHERE id=?',(new,user['id']))
        con.execute('DELETE FROM sessions WHERE user_id=?',(user['id'],))
        con.execute('INSERT INTO audit_log(actor,action,module,record_id) VALUES(?,?,?,?)',(user['username'],'password_change','accounts',user['id']))
    return {'ok':True}
