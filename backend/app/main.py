from contextlib import asynccontextmanager
from pathlib import Path
import os, sqlite3, asyncio
from contextlib import suppress
from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from .db import init_db, connect
from .school import profile, SCHOOL_NAME
from .auth import router as auth_router
from .accounts import router as accounts_router
from .modules.routes import router as module_router
from .modules.academic import router as academic_router
from .modules.examinations import router as examinations_router
from .modules.finance import router as finance_router
from .operations import router as operations_router
from .backups import router as backup_router, backup_loop
from .storage import backend_name
from .modules.insights import router as insights_router
from .modules.production import router as production_router
from .modules.messaging import router as messaging_router

@asynccontextmanager
async def lifespan(app):
    if os.environ.get('SMS_DEMO_MODE','1')!='1' and backend_name()!='postgresql' and os.environ.get('SMS_ALLOW_SQLITE_PRODUCTION')!='1':
        raise RuntimeError('Production requires PostgreSQL (or an explicitly authorized durable local SQLite store).')
    init_db()
    task=asyncio.create_task(backup_loop())
    try:yield
    finally:
        task.cancel()
        with suppress(asyncio.CancelledError):await task

app=FastAPI(title=SCHOOL_NAME+' — School Management System',version='0.9.0',lifespan=lifespan)
origins=[s.strip() for s in os.environ.get('SMS_CORS_ORIGINS','').split(',') if s.strip()]
@app.middleware('http')
async def protect_api_cache(request,call_next):
    response=await call_next(request)
    if request.url.path.startswith('/api/'):
        response.headers['Cache-Control']='no-store'
    elif request.url.path in ('/','/index.html','/sw.js','/manifest.webmanifest'):
        response.headers['Cache-Control']='no-cache, must-revalidate'
    response.headers['X-Content-Type-Options']='nosniff'
    response.headers['Referrer-Policy']='same-origin'
    response.headers['X-Frame-Options']='DENY'
    return response

if origins: app.add_middleware(CORSMiddleware,allow_origins=origins,allow_methods=['GET','POST','PUT','DELETE'],allow_headers=['Authorization','Content-Type'])
@app.get('/api/health')
def health():
    try:
        with connect() as con: con.execute("SELECT 1 FROM app_meta LIMIT 1").fetchone()
    except sqlite3.Error: raise HTTPException(503,'Database unavailable')
    return {'status':'ok','demo':os.environ.get('SMS_DEMO_MODE','1')=='1','school':profile(),'storage':backend_name()}
@app.get('/api/school')
def school_profile():
    return profile()
app.include_router(auth_router)
app.include_router(accounts_router)
app.include_router(module_router)
app.include_router(academic_router)
app.include_router(examinations_router)
app.include_router(finance_router)
app.include_router(operations_router)
app.include_router(backup_router)
app.include_router(insights_router)
app.include_router(production_router)
app.include_router(messaging_router)
app.mount('/',StaticFiles(directory=Path(__file__).parent/'static',html=True),name='web')
