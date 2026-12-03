import pytest
from fastapi.testclient import TestClient
from graphsim.demo import snapshot
from graphsim.models import Scenario,Principal,Snapshot
from graphsim.simulation import simulate,finance,evaluate
from graphsim.workflow import Workflow
from graphsim.api import create_app
from graphsim.store import Store

def scenario(operation='degrade',disruption=.5,delta=0):
    return dict(question='Kafka degradation effect on checkout',changes=[dict(entity_id='kafka',operation=operation,disruption=disruption,monthly_cost_delta=delta)],hours=2)
@pytest.fixture
def client(tmp_path):
    keys=[(k,Principal(tenant=t,actor=a,role=r)) for k,t,a,r in [('admin','a','admin','admin'),('analyst','a','analyst','analyst'),('reviewer','a','reviewer','reviewer'),('other','b','other','admin')]]
    with TestClient(create_app(Store('sqlite:///'+str(tmp_path/'db')),Workflow('local'),keys)) as c:
        assert c.post('/v1/graphs/demo',headers=hdr('admin')).status_code==201
        yield c

def hdr(k='analyst',key='one'): return {'X-API-Key':k,'Idempotency-Key':key}
def run(c,body=None,key='one',actor='analyst'):
    r=c.post('/v1/runs',json=body or scenario(),headers=hdr(actor,key)); assert r.status_code==200,r.text;return r.json()

def test_cascade():
    s=snapshot(); q=Scenario.model_validate(scenario()); result=simulate(s,q)
    x={i['entity_id']:i for i in result['impacts']}; assert x['checkout']['disruption']==pytest.approx(.4275); assert x['checkout']['path']==['kafka','orders','checkout']; assert 'catalog' not in x
    f=finance(s,q,result);assert f['estimated_revenue_loss']==15390;assert evaluate(s,q,result,f)['passed']
def test_cycles():
    s=snapshot().model_dump();s['relations'].append(dict(source='kafka',target='checkout',kind='DEPENDS_ON',propagation=1,evidence='cycle'))
    result=simulate(Snapshot.model_validate(s),Scenario.model_validate(scenario())); assert len(result['impacts'])<=len(s['entities'])
def test_policy_blocks(client):
    r=run(client,scenario('outage',1));assert r['status']=='blocked';assert client.post('/v1/runs/'+r['id']+'/queue',headers=hdr('admin')).status_code==409
def test_lifecycle(client):
    r=run(client); p='/v1/runs/'+r['id']; assert r['status']=='pending_review'
    assert client.post(p+'/queue',headers=hdr('admin')).status_code==409
    assert client.post(p+'/review',json={'approve':True,'reason':'Reviewed evidence'},headers=hdr('analyst')).status_code==403
    assert client.post(p+'/review',json={'approve':True,'reason':'Reviewed evidence'},headers=hdr('reviewer')).json()['status']=='approved'
    assert client.post(p+'/queue',headers=hdr('admin')).json()['external_execution'] is False
    assert client.post(p+'/queue',headers=hdr('admin')).json()['status']=='queued'
    assert len(client.get(p+'/audit',headers=hdr()).json())==3
def test_self_review(client):
    r=run(client,actor='admin');assert client.post('/v1/runs/'+r['id']+'/review',json={'approve':True,'reason':'Reviewed evidence'},headers=hdr('admin')).status_code==403
def test_idempotency(client):
    a=run(client);b=run(client);assert a['id']==b['id']; assert client.post('/v1/runs',json=scenario('degrade',.2),headers=hdr()).status_code==409
def test_isolation(client):
    r=run(client); assert client.get('/v1/runs/'+r['id'],headers=hdr('other')).status_code==404;assert client.get('/v1/runs',headers=hdr('other')).json()==[];assert client.get('/v1/graphs/latest',headers=hdr('other')).status_code==404
def test_stale_approval(client):
    r=run(client);client.post('/v1/graphs/demo',headers=hdr('admin'));assert client.post('/v1/runs/'+r['id']+'/review',json={'approve':True,'reason':'Reviewed evidence'},headers=hdr('reviewer')).status_code==409
def test_stale_queue(client):
    r=run(client);p='/v1/runs/'+r['id'];client.post(p+'/review',json={'approve':True,'reason':'Reviewed evidence'},headers=hdr('reviewer'));client.post('/v1/graphs/demo',headers=hdr('admin'));assert client.post(p+'/queue',headers=hdr('admin')).status_code==409
def test_validation(client):
    assert client.get('/v1/runs').status_code==401; assert client.post('/v1/graphs/demo',headers=hdr()).status_code==403
    assert client.post('/v1/runs',json=scenario('outage',.5),headers=hdr()).status_code==422
    s=scenario();s['changes'][0]['entity_id']='missing';assert client.post('/v1/runs',json=s,headers=hdr()).status_code==422
    assert client.get('/').status_code==200
    assert client.get('/openapi.json').status_code==200
def test_temporal(tmp_path):
    st=Store('sqlite:///'+str(tmp_path/'t')); from datetime import datetime
    a=st.add_snapshot('a',snapshot(),'admin');st.add_snapshot('a',snapshot(),'admin');assert st.snapshot('a',datetime.fromisoformat(a['created']))[0]==a['revision']
def test_native_parity():
    pytest.importorskip('langgraph');s=snapshot();q=Scenario.model_validate(scenario());a=Workflow('local').run(s,q);b=Workflow('langgraph').run(s,q);a.pop('engine');b.pop('engine');assert a==b
def test_grounded_advisory(monkeypatch):
    from graphsim import llm
    monkeypatch.setenv('LLM_API_KEY','test');monkeypatch.setenv('LLM_MODEL','test')
    class MockClient:
        def __init__(self,**kwargs): pass
        def __enter__(self): return self
        def __exit__(self,*args): pass
        def post(self,*args,**kwargs):
            import httpx,json
            return httpx.Response(200,request=httpx.Request('POST','https://example.com'),json={'choices':[{'message':{'content':json.dumps({'actions':[{'action':'review_evidence','entities':['kafka']} ]})}}]})
    monkeypatch.setattr(llm.httpx,'Client',MockClient)
    b=Workflow('local').run(snapshot(),Scenario.model_validate(scenario()));assert b['advisory']['mode']=='grounded_llm_selection';assert b['advisory']['actions'][0]['entities']==['kafka']
def test_tampered_evidence():
    s=snapshot();q=Scenario.model_validate(scenario());result=simulate(s,q);f=finance(s,q,result);result['impacts'][0]['evidence']=['fake'];assert not evaluate(s,q,result,f)['passed']
