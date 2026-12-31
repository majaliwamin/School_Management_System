"""Explicit opt-in guardian messaging; provider credentials are never sent to the browser."""
import base64
import json
import os
import re
import urllib.parse
import urllib.request
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from ..auth import current_user
from ..db import connect
from .finance_store import audit

router=APIRouter(prefix='/api/messaging',tags=['Guardian messaging'])

def guard(user):
    if user['role'] not in ('admin','headteacher'):raise HTTPException(403,'School management access required')

def configuration():
    if os.environ.get('SMS_DEMO_MODE','1')=='1' or os.environ.get('SMS_NOTIFICATION_PROVIDER')!='twilio':return {}
    sid=os.environ.get('SMS_TWILIO_ACCOUNT_SID','')
    secret=os.environ.get('SMS_TWILIO_AUTH_TOKEN','')
    if not re.fullmatch(r'AC[0-9a-fA-F]{32}',sid) or not secret:return {}
    result={'sid':sid,'secret':secret}
    sender=os.environ.get('SMS_TWILIO_SMS_FROM','')
    if sender:result['SMS']=sender
    whatsapp=os.environ.get('SMS_TWILIO_WHATSAPP_FROM','')
    template=os.environ.get('SMS_TWILIO_WHATSAPP_CONTENT_SID','')
    if re.fullmatch(r'whatsapp:\+[1-9]\d{7,14}',whatsapp) and re.fullmatch(r'HX[0-9a-fA-F]{32}',template):
        result['WhatsApp']=whatsapp;result['template']=template
    return result

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None

def send_to_provider(cfg,channel,phone,message):
    to=phone if channel=='SMS' else 'whatsapp:'+phone
    params={'To':to,'From':cfg[channel]}
    if channel=='SMS':params['Body']=message
    else:params.update(ContentSid=cfg['template'],ContentVariables=json.dumps({'1':message}))
    credentials=base64.b64encode((cfg['sid']+':'+cfg['secret']).encode()).decode()
    req=urllib.request.Request('https://api.twilio.com/2010-04-01/Accounts/'+cfg['sid']+'/Messages.json',
        data=urllib.parse.urlencode(params).encode(),headers={'Authorization':'Basic '+credentials,'Content-Type':'application/x-www-form-urlencoded'},method='POST')
    with urllib.request.build_opener(NoRedirect()).open(req,timeout=15) as response:
        result=json.loads(response.read(128000))
    sid=result.get('sid','');state=result.get('status','')
    if not re.fullmatch(r'(SM|MM)[0-9a-fA-F]{32}',sid):raise ValueError('Invalid provider response')
    return sid,state if state in ('accepted','queued','sending','sent','delivered','failed','undelivered','canceled','scheduled','read') else 'unknown'

@router.get('/status')
def status(user=Depends(current_user)):
    guard(user);cfg=configuration()
    with connect() as con:
        return {'channels':[ch for ch in ('SMS','WhatsApp') if ch in cfg],
                'dispatches':[dict(r) for r in con.execute('SELECT draft_id,state,provider_status,created_at FROM notification_dispatches ORDER BY draft_id DESC')]}

class Send(BaseModel):
    model_config=ConfigDict(extra='forbid')
    phone:str=Field(max_length=16)
    channel:str=Field(max_length=10)
    message:str=Field(min_length=1,max_length=250)
    confirmed:bool

@router.post('/{draft_id}/send')
def send(draft_id:int,body:Send,user=Depends(current_user)):
    guard(user);cfg=configuration()
    if body.channel not in ('SMS','WhatsApp') or body.channel not in cfg:raise HTTPException(409,'Messaging provider not configured for this channel')
    if not body.confirmed:raise HTTPException(422,'Review the intended recipient and message before sending')
    with connect() as con:
        con.execute('BEGIN IMMEDIATE')
        row=con.execute('''SELECT q.status,q.message,c.phone,c.channel,c.consent FROM notification_queue q
          JOIN guardian_contacts c ON c.id=q.contact_id WHERE q.id=?''',(draft_id,)).fetchone()
        if not row or row['status']!='Draft' or row['consent']!='Granted':raise HTTPException(409,'Active draft and guardian consent required')
        if any(row[k]!=getattr(body,k) for k in ('phone','message','channel')):raise HTTPException(409,'Recipient or draft changed. Review it again.')
        if con.execute('SELECT 1 FROM notification_dispatches WHERE draft_id=?',(draft_id,)).fetchone():raise HTTPException(409,'Dispatch already attempted. Verify provider status before creating a new draft.')
        con.execute("INSERT INTO notification_dispatches(draft_id,state,provider_status) VALUES(?,'Pending','')",(draft_id,))
        audit(con,user,'dispatch_attempt','notification_queue',draft_id)
    # Reserve before network call. Ambiguous provider or network failures must not trigger an automatic duplicate.
    sid=None
    try:
        sid,provider_status=send_to_provider(cfg,body.channel,body.phone,body.message)
        state='Accepted' if provider_status not in ('failed','undelivered','canceled','unknown') else 'Review'
    except Exception:
        provider_status='unknown';state='Review'
    with connect() as con:
        con.execute('BEGIN IMMEDIATE')
        con.execute('UPDATE notification_dispatches SET state=?,provider_status=?,provider_sid=? WHERE draft_id=?',(state,provider_status,sid,draft_id))
        audit(con,user,'dispatch_'+state.lower(),'notification_queue',draft_id)
    return {'state':state,'provider_status':provider_status}
