from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from uuid import uuid4
import time
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session
from app import main
from test_registration import client, payload

TODAY=datetime.now(ZoneInfo('Asia/Singapore')).date()

def registered(client):
    assert client.post('/api/auth/register',json=payload(client)).status_code==201
    with Session(main.engine) as db: return db.scalar(select(main.User)).id

def add(user_id,day,**values):
    with Session(main.engine) as db:
        db.add(main.ProgressLog(id=str(uuid4()),user_id=user_id,logged_on=day,source='user',**values));db.commit()

def test_default_empty_state_and_no_registration_baseline(client):
    registered(client)
    data=client.get('/api/analytics/progress').json()
    assert data['points']==[] and data['empty_message']
    assert data['start']==(TODAY-timedelta(days=29)).isoformat()
    assert data['end']==TODAY.isoformat()
    assert data['summary']['weight_kg']['latest'] is None

@pytest.mark.parametrize('path',['/api/analytics/progress','/api/analytics/report.pdf'])
def test_analytics_requires_auth(client,path):
    assert client.get(path).status_code==401

def test_data_is_ordered_inclusive_and_summary_handles_missing_and_zero(client):
    uid=registered(client)
    add(uid,TODAY,weight_kg=79,steps=0)
    add(uid,TODAY-timedelta(days=2),weight_kg=80,steps=2000,sleep_hours=7)
    add(uid,TODAY-timedelta(days=1),weight_kg=None,steps=None,sleep_hours=8)
    add(uid,TODAY-timedelta(days=3),weight_kg=100)
    start=(TODAY-timedelta(days=2)).isoformat()
    data=client.get('/api/analytics/progress',params={'start':start,'end':TODAY.isoformat()}).json()
    assert len(data['points'])==3 and data['points'][0]['date']==start
    weight=data['summary']['weight_kg']
    assert weight=={'count':2,'first':80,'latest':79,'average':79.5,'change':-1}
    assert data['summary']['steps']['average']==1000
    assert data['points'][1]['weight_kg'] is None
    assert data['summary']['stress_level']['count']==0

def test_single_point_needs_two_values_for_change(client):
    uid=registered(client);add(uid,TODAY,weight_kg=80)
    assert client.get('/api/analytics/progress').json()['summary']['weight_kg']['change'] is None

@pytest.mark.parametrize('params',[
    {'start':'not-a-date'},
    {'start':TODAY.isoformat(),'end':(TODAY-timedelta(days=1)).isoformat()},
    {'end':(TODAY+timedelta(days=1)).isoformat()},
    {'start':(TODAY-timedelta(days=366)).isoformat(),'end':TODAY.isoformat()},
])
def test_invalid_date_filters(client,params):
    registered(client)
    assert client.get('/api/analytics/progress',params=params).status_code==422
    assert client.get('/api/analytics/report.pdf',params=params).status_code==422

def test_report_is_pdf_attachment_and_private(client):
    uid=registered(client);add(uid,TODAY,weight_kg=80,steps=1500,sleep_hours=7,stress_level=5,active_minutes=20)
    response=client.get('/api/analytics/report.pdf')
    assert response.status_code==200 and response.content.startswith(b'%PDF-')
    assert response.headers['content-type']=='application/pdf'
    assert 'attachment;' in response.headers['content-disposition']
    assert response.headers['cache-control']=='no-store'
    assert 'bryan@example.com' not in response.headers['content-disposition']

def test_empty_report_still_exports(client):
    registered(client)
    assert client.get('/api/analytics/report.pdf').content.startswith(b'%PDF-')

def test_self_only_and_demo_marker(client):
    uid=registered(client);add(uid,TODAY,weight_kg=80)
    assert client.post('/api/auth/register',json=payload(client,'second@example.com')).status_code==201
    data=client.get('/api/analytics/progress').json()
    assert data['points']==[]
    with Session(main.engine) as db:
        second=db.scalar(select(main.User).where(main.User.email=='second@example.com'))
        db.add(main.ProgressLog(id=str(uuid4()),user_id=second.id,logged_on=TODAY,weight_kg=60,source='demo'));db.commit()
    data=client.get('/api/analytics/progress').json()
    assert data['has_demo_data'] and data['points'][0]['weight_kg']==60

@pytest.mark.parametrize('state',['expired','suspended'])
def test_expired_and_suspended_analytics(client,state):
    registered(client)
    with Session(main.engine) as db:
        if state=='expired': db.scalar(select(main.LoginSession)).expires_at=time.time()-1
        else: db.scalar(select(main.AccountAccess)).status='suspended'
        db.commit()
    for path in ['/api/analytics/progress','/api/analytics/report.pdf']:
        assert client.get(path).status_code==(401 if state=='expired' else 403)
