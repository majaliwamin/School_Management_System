"""Simple password policy and durable, bounded login throttling."""
import hashlib, time
from fastapi import HTTPException

PASSWORD_MIN=8
# No compulsory special characters, uppercase letters, or digits.
COMMON={'password','password1','12345678','123456789','qwertyui','qwerty123','admin123','tayob123','tayob','letmein1','iloveyou','11111111','00000000'}
def password_error(password,username=''):
    if not isinstance(password,str) or len(password)<PASSWORD_MIN:
        return 'Use at least 8 characters; no special character is required.'
    if len(password)>300: return 'Password is too long.'
    simple=password.strip().lower()
    if simple in COMMON or simple==username.lower() or len(set(simple))<3:
        return 'Choose a less predictable password.'
    return None

def validate_password(password,username=''):
    error=password_error(password,username)
    if error: raise HTTPException(422,error)

WINDOW=600
ACCOUNT_LIMIT=8
NETWORK_LIMIT=100
def login_keys(username,host):
    return tuple(hashlib.sha256(x.encode()).hexdigest() for x in ('account:'+username.casefold()+':'+host,'network:'+host))
def throttle_check(con,keys,now=None):
    now=int(time.time()) if now is None else now
    con.execute('DELETE FROM login_attempts WHERE until_at<=?',(now,))
    for key,limit in zip(keys,(ACCOUNT_LIMIT,NETWORK_LIMIT)):
        row=con.execute('SELECT failures,until_at FROM login_attempts WHERE attempt_key=?',(key,)).fetchone()
        if row and row['failures']>=limit:
            return max(1,row['until_at']-now)
    return 0
def throttle_fail(con,keys,now=None):
    now=int(time.time()) if now is None else now
    for key in keys:
        con.execute('''INSERT INTO login_attempts(attempt_key,failures,until_at) VALUES(?,1,?)
            ON CONFLICT(attempt_key) DO UPDATE SET failures=login_attempts.failures+1''',(key,now+WINDOW))
def throttle_clear(con,keys):
    con.execute('DELETE FROM login_attempts WHERE attempt_key=?',(keys[0],))
