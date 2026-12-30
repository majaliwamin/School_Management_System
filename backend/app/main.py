from contextlib import asynccontextmanager
from pathlib import Path
import os, sqlite3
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

@asynccontextmanager
async def lifespan(app):
    init_db()
    yield

app=FastAPI(title=SCHOOL_NAME+' — School Management System',version='0.5.1',lifespan=lifespan)
origins=[s.strip() for s in os.environ.get('SMS_CORS_ORIGINS','').split(',') if s.strip()]
@app.middleware('http')
async def protect_api_cache(request,call_next):
    response=await call_next(request)
    if request.url.path.startswith('/api/'):
        response.headers['Cache-Control']='no-store'
    elif request.url.path in ('/','/index.html'):
        response.headers['Cache-Control']='no-cache, must-revalidate'
    return response

if origins: app.add_middleware(CORSMiddleware,allow_origins=origins,allow_methods=['GET','POST','PUT','DELETE'],allow_headers=['Authorization','Content-Type'])
@app.get('/api/health')
def health():
    try:
        with connect() as con: con.execute("SELECT 1 FROM app_meta LIMIT 1").fetchone()
    except sqlite3.Error: raise HTTPException(503,'Database unavailable')
    return {'status':'ok','demo':os.environ.get('SMS_DEMO_MODE','1')=='1','school':profile()}
@app.get('/api/school')
def school_profile():
    return profile()
app.include_router(auth_router)
app.include_router(accounts_router)
app.include_router(module_router)
app.include_router(academic_router)
app.include_router(examinations_router)
app.include_router(finance_router)
app.mount('/',StaticFiles(directory=Path(__file__).parent/'static',html=True),name='web')
