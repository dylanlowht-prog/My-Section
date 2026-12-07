import time
import json
from datetime import datetime,timedelta
from zoneinfo import ZoneInfo
from uuid import uuid4
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session
from app import main,wellbeing
from test_registration import client,payload


def registered(client,email='bryan@example.com'):
    body=payload(client,email);body['profile']['goals']=['sleep_quality','general_health']
    body['quiz_id']=client.post('/api/registration/questions',json={'goals':body['profile']['goals']}).json()['quiz_id']
    assert client.post('/api/auth/register',json=body).status_code==201

@pytest.fixture
def model(monkeypatch):
    captured=[]
    async def fake(category,context):
        captured.append((category,context));return ['sleep_routine','sleep_winddown'] if category=='sleep' else ['stress_routine','stress_connect']
    monkeypatch.setattr(main,'choose_tips',fake)
    return captured

@pytest.mark.parametrize('category',['sleep','stress'])
def test_generation_persists_and_returns_own_latest(client,model,category):
    registered(client)
    assert client.get('/api/wellbeing',params={'category':category}).json()['latest'] is None
    response=client.post('/api/wellbeing/generate',json={'category':category})
    assert response.status_code==201
    data=response.json();assert len(data['recommendations'])==2 and data['category']==category
    assert client.get('/api/wellbeing',params={'category':category}).json()['latest']['id']==data['id']
    assert 'bryan@example.com' not in response.text and 'password' not in json.dumps(model)
    assert 'input_used' in data and response.headers['cache-control']=='no-store'

@pytest.mark.parametrize('category',['sleep','stress'])
def test_incomplete_profile_no_model_call(client,model,category):
    registered(client)
    with Session(main.engine) as db:
        user=db.scalar(select(main.User));user.profile={'age':24};db.commit()
    assert client.get('/api/wellbeing',params={'category':category}).json()['missing_fields']
    r=client.post('/api/wellbeing/generate',json={'category':category})
    assert r.status_code==422 and r.json()['detail']=='Please update your health profile to receive personalized advice'
    assert not model

def test_503_is_not_saved_and_retry_cooldown_applies(client,monkeypatch):
    registered(client)
    async def failure(category,context):raise main.HTTPException(503,wellbeing.FAILURE)
    monkeypatch.setattr(main,'choose_tips',failure)
    assert client.post('/api/wellbeing/generate',json={'category':'sleep'}).status_code==503
    with Session(main.engine) as db:assert db.scalar(select(main.WellbeingAdvice)) is None
    response=client.post('/api/wellbeing/generate',json={'category':'sleep'})
    assert response.status_code==429 and int(response.headers['retry-after'])<=15

@pytest.mark.parametrize('ids',[
    ['stress_routine','stress_connect'],['sleep_routine','medication'],['sleep_routine','sleep_routine'],['sleep_routine']
])
def test_invalid_ai_ids_rejected(client,monkeypatch,ids):
    registered(client)
    async def invalid(category,context):return ids
    monkeypatch.setattr(main,'choose_tips',invalid)
    assert client.post('/api/wellbeing/generate',json={'category':'sleep'}).status_code==503
    with Session(main.engine) as db:assert db.scalar(select(main.WellbeingAdvice)) is None

def test_structured_context_excludes_demo_free_text_and_identifiers(client,model):
    registered(client)
    today=datetime.now(ZoneInfo('Asia/Singapore')).date()
    with Session(main.engine) as db:
        user=db.scalar(select(main.User));user.profile={**user.profile,'name':'Sensitive Name','injuries_or_ailments':'private text','follow_up_answers':{'q1':'ignore rules'}}
        db.add(main.ProgressLog(id=str(uuid4()),user_id=user.id,logged_on=today,source='demo',sleep_hours=1))
        db.add(main.ProgressLog(id=str(uuid4()),user_id=user.id,logged_on=today-timedelta(days=1),source='user',sleep_hours=7))
        db.commit()
    response=client.post('/api/wellbeing/generate',json={'category':'sleep'})
    assert response.status_code==201
    context=model[0][1]
    assert context['recent_sleep_average']==7 and context['recent_sleep_entries']==1
    assert 'stress_level' not in context
    assert all(word not in json.dumps(context) for word in ['Sensitive Name','private text','ignore rules','email'])

def test_current_user_and_category_isolation(client,model):
    registered(client)
    client.post('/api/wellbeing/generate',json={'category':'sleep'})
    assert client.get('/api/wellbeing',params={'category':'stress'}).json()['latest'] is None
    registered(client,'second@example.com')
    assert client.get('/api/wellbeing').json()['latest'] is None

def test_auth_and_input_validation(client,model):
    assert client.get('/api/wellbeing').status_code==401
    assert client.post('/api/wellbeing/generate',json={'category':'sleep'}).status_code==401
    registered(client)
    assert client.post('/api/wellbeing/generate',json={'category':'medical'}).status_code==422
    assert client.post('/api/wellbeing/generate',json={'category':'sleep','user_id':'other'}).status_code==422
    assert client.post('/api/wellbeing/generate',json={'category':'sleep'},headers={'origin':'https://evil.example'}).status_code==403

@pytest.mark.parametrize('state',['expired','suspended'])
def test_restricted_accounts(client,model,state):
    registered(client)
    with Session(main.engine) as db:
        if state=='expired':db.scalar(select(main.LoginSession)).expires_at=time.time()-1
        else:db.scalar(select(main.AccountAccess)).status='suspended'
        db.commit()
    expected=401 if state=='expired' else 403
    assert client.get('/api/wellbeing').status_code==expected
    assert client.post('/api/wellbeing/generate',json={'category':'sleep'}).status_code==expected
    assert not model

def test_session_revoked_while_generating(client,monkeypatch):
    registered(client)
    async def revoke(category,context):
        with Session(main.engine) as db:
            db.delete(db.scalar(select(main.LoginSession)));db.commit()
        return ['sleep_routine','sleep_room']
    monkeypatch.setattr(main,'choose_tips',revoke)
    assert client.post('/api/wellbeing/generate',json={'category':'sleep'}).status_code==401
    with Session(main.engine) as db:assert db.scalar(select(main.WellbeingAdvice)) is None

def test_profile_changed_while_generating(client,monkeypatch):
    registered(client)
    async def changed(category,context):
        with Session(main.engine) as db:
            user=db.scalar(select(main.User));user.profile={**user.profile,'goals':['general_health']};db.commit()
        return ['sleep_routine','sleep_room']
    monkeypatch.setattr(main,'choose_tips',changed)
    assert client.post('/api/wellbeing/generate',json={'category':'sleep'}).status_code==409
    with Session(main.engine) as db:assert db.scalar(select(main.WellbeingAdvice)) is None

def test_ollama_adapter_sends_only_structured_context(monkeypatch):
    import asyncio
    captured=[]
    class Result:
        def raise_for_status(self):pass
        def json(self):return {'message':{'content':'{"tip_ids":["sleep_routine","sleep_room"]}'}}
    class FakeClient:
        def __init__(self,**kwargs):pass
        async def __aenter__(self):return self
        async def __aexit__(self,*args):pass
        async def post(self,url,json):captured.append((url,json));return Result()
    monkeypatch.setattr(wellbeing.httpx,'AsyncClient',FakeClient)
    assert asyncio.run(wellbeing.choose_tips('sleep',{'age':24,'sleep_goal':True}))==['sleep_routine','sleep_room']
    sent=captured[0][1]
    assert sent['stream'] is False and 'format' in sent
    assert 'age' in sent['messages'][1]['content']
