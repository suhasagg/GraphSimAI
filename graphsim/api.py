import logging, os, re
from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI, Depends, HTTPException, Header, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from .auth import load_keys,auth_dependency,require
from .models import Snapshot,Scenario,Decision,Principal,Strict
from pydantic import Field
import httpx

class Proposal(Strict):
    question: str = Field(min_length=3,max_length=2000)
from .store import Store,NotFound,Conflict,Forbidden,digest
from .workflow import Workflow
from .demo import snapshot as demo_snapshot

log=logging.getLogger('graphsim')
def create_app(store=None,workflow=None,keys=None):
    store=store or Store(); workflow=workflow or Workflow(); auth=auth_dependency(keys if keys is not None else load_keys())
    app=FastAPI(title='GraphSim AI',version='1.0.0',docs_url=None,redoc_url=None,description='Evidence-grounded scenario simulation and governed decision queue')
    @app.middleware('http')
    async def headers(request,call_next):
        response=await call_next(request); response.headers['X-Content-Type-Options']='nosniff'; response.headers['X-Frame-Options']='DENY'; response.headers['Referrer-Policy']='no-referrer'; response.headers['Content-Security-Policy']="default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; object-src 'none'; frame-ancestors 'none'"; response.headers['Cache-Control']='no-store'; return response
    for exc,status in [(NotFound,404),(Conflict,409),(Forbidden,403),(ValueError,422)]:
        async def handler(request,err,status=status): return JSONResponse(status_code=status,content={'detail':str(err)})
        app.add_exception_handler(exc,handler)
    @app.get('/health')
    def health():
        with store.tx(False) as c: store.sql(c,'SELECT 1').fetchone()
        return {'status':'ok','engine':workflow.mode}
    @app.post('/v1/graphs',status_code=201)
    def ingest(body:Snapshot,p:Principal=Depends(auth)):
        require(p,'admin'); return store.add_snapshot(p.tenant,body,p.actor)
    @app.post('/v1/graphs/demo',status_code=201)
    def seed(p:Principal=Depends(auth)):
        require(p,'admin'); return store.add_snapshot(p.tenant,demo_snapshot(),p.actor)
    @app.get('/v1/graphs/latest')
    def latest(p:Principal=Depends(auth)):
        rev,snap=store.snapshot(p.tenant); return {'revision':rev,**snap.model_dump(mode='json')}
    @app.post('/v1/graphs/{revision}/project')
    def projection(revision:str,p:Principal=Depends(auth)):
        require(p,'admin'); rev,snap=store.snapshot(p.tenant,revision=revision)
        if not os.getenv('NEO4J_URI'): raise HTTPException(503,'Neo4j projection not configured')
        from .neo4j_adapter import Neo4jProjection
        adapter=Neo4jProjection()
        try: return adapter.project(p.tenant,rev,snap)
        finally: adapter.close()
    @app.post('/v1/proposals')
    def proposal(body:Proposal,p:Principal=Depends(auth)):
        require(p,'admin','analyst')
        if not os.getenv('LLM_API_KEY') or not os.getenv('LLM_MODEL'): raise HTTPException(503,'LLM planner not configured')
        rev,snap=store.snapshot(p.tenant)
        from .llm import propose
        try: return {'revision':rev,**propose(snap,body.question)}
        except (httpx.HTTPError,KeyError,IndexError,ValueError): raise HTTPException(502,'Planner failed validation or provider unavailable')
    @app.post('/v1/runs')
    def run(body:Scenario,p:Principal=Depends(auth),key:str=Header(alias='Idempotency-Key',min_length=1,max_length=128)):
        require(p,'admin','analyst'); h=digest(body.model_dump(mode='json')); old=store.existing(p.tenant,p.actor,key,h)
        if old: return old
        rev,snap=store.snapshot(p.tenant,body.as_of)
        result=workflow.run(snap,body)
        return store.save_run(p.tenant,p.actor,key,h,rev,result)
    @app.get('/v1/runs')
    def runs(p:Principal=Depends(auth)): return store.list(p.tenant)
    @app.get('/v1/runs/{rid}')
    def get(rid:str,p:Principal=Depends(auth)): return store.get(p.tenant,rid)
    @app.post('/v1/runs/{rid}/review')
    def review(rid:str,decision:Decision,p:Principal=Depends(auth)):
        require(p,'reviewer','admin'); return store.review(p.tenant,rid,p.actor,decision.approve,decision.reason)
    @app.post('/v1/runs/{rid}/queue')
    def queue(rid:str,p:Principal=Depends(auth)):
        require(p,'admin'); return store.dispatch(p.tenant,rid,p.actor)
    @app.get('/v1/runs/{rid}/audit')
    def audit(rid:str,p:Principal=Depends(auth)): return store.audit_log(p.tenant,rid)
    web=Path(__file__).resolve().parent.parent/'web'
    if web.exists(): app.mount('/',StaticFiles(directory=web,html=True),name='dashboard')
    return app
