import time
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session
from app import main
from test_registration import client, payload

PASSWORD = 'correct horse battery'

def registered(client):
    assert client.post('/api/auth/register', json=payload(client)).status_code == 201

def login(client, email='bryan@example.com', password=PASSWORD, **kw):
    return client.post('/api/auth/login', json={'email':email,'password':password,**kw})

def test_login_rotates_cookie(client):
    registered(client)
    old = client.cookies.get('healthlens_session')
    r = login(client, email='BRYAN@example.com')
    assert r.status_code == 200 and r.json()['redirect_to'] == '/dashboard'
    assert 'HttpOnly' in r.headers['set-cookie'] and 'Max-Age' not in r.headers['set-cookie']
    assert client.cookies.get('healthlens_session') != old
    with Session(main.engine) as db:
        assert db.get(main.LoginSession,main.digest(old)) is None
    assert client.get('/api/auth/me').status_code == 200

def test_remember_and_logout(client):
    registered(client)
    r = login(client,remember_me=True)
    assert 'Max-Age=2592000' in r.headers['set-cookie']
    token = client.cookies.get('healthlens_session')
    with Session(main.engine) as db:
        assert db.get(main.LoginSession,main.digest(token)).expires_at > time.time()+29*86400
    assert client.post('/api/auth/logout').status_code == 200
    assert client.get('/api/auth/me').status_code == 401
    with Session(main.engine) as db:
        assert db.get(main.LoginSession,main.digest(token)) is None

@pytest.mark.parametrize('email,password',[('unknown@example.com',PASSWORD),('bryan@example.com','wrong')])
def test_invalid_credentials(client,email,password):
    registered(client)
    client.post('/api/auth/logout')
    r=login(client,email,password)
    assert r.status_code == 401 and r.json()['detail']=='Invalid email or password'
    assert client.get('/api/auth/me').status_code == 401

def test_us1_compatibility(client):
    registered(client)
    with Session(main.engine) as db:
        db.delete(db.scalar(select(main.AccountAccess)));db.commit()
    assert login(client).json()['role']=='user'

@pytest.mark.parametrize('status',['suspended','locked'])
def test_restricted_account(client,status):
    registered(client)
    with Session(main.engine) as db:
        db.scalar(select(main.AccountAccess)).status=status;db.commit()
    assert login(client).status_code == 403
    assert client.get('/api/auth/me').status_code == 403

def test_failed_attempt_lockout_and_expiry(client):
    registered(client)
    for _ in range(5): assert login(client,password='wrong').status_code==401
    assert login(client).status_code==403
    with Session(main.engine) as db:
        db.scalar(select(main.AccountAccess)).locked_until=time.time()-1;db.commit()
    assert login(client).status_code==200

def test_role_authorization(client):
    registered(client)
    assert client.get('/api/admin/overview').status_code==403
    assert login(client,role='admin').status_code==422
    with Session(main.engine) as db:
        db.scalar(select(main.AccountAccess)).role='admin';db.commit()
    assert login(client).json()['redirect_to']=='/admin'
    assert client.get('/api/admin/overview').status_code==200

def test_reset_unconfigured(client,monkeypatch):
    monkeypatch.delenv('SMTP_HOST',raising=False)
    assert client.post('/api/auth/forgot-password',json={'email':'bryan@example.com'}).status_code==503

def reset_link(client,monkeypatch):
    capture=[]
    monkeypatch.setenv('SMTP_HOST','localhost')
    monkeypatch.setattr(main,'send_reset_email',lambda email,token:capture.append(token))
    r=client.post('/api/auth/forgot-password',json={'email':'bryan@example.com'})
    assert r.status_code==202 and len(capture)==1
    assert capture[0] not in r.text
    return capture[0],capture

def test_reset_single_use_and_session_revocation(client,monkeypatch):
    registered(client)
    token,capture=reset_link(client,monkeypatch)
    known=client.post('/api/auth/forgot-password',json={'email':'bryan@example.com'})
    unknown=client.post('/api/auth/forgot-password',json={'email':'unknown@example.com'})
    assert known.json()==unknown.json() and len(capture)==1
    with Session(main.engine) as db:
        assert db.scalar(select(main.PasswordReset)).token_hash==main.digest(token)
    body={'token':token,'password':'a new strong password','confirm_password':'a new strong password'}
    assert client.post('/api/auth/reset-password',json=body).status_code==200
    assert client.get('/api/auth/me').status_code==401
    assert client.post('/api/auth/reset-password',json=body).status_code==400
    assert login(client).status_code==401
    assert login(client,password=body['password']).status_code==200

def test_reset_expiry_validation_and_status(client,monkeypatch):
    registered(client)
    token,_=reset_link(client,monkeypatch)
    body={'token':token,'password':'a new strong password','confirm_password':'different password'}
    assert client.post('/api/auth/reset-password',json=body).status_code==422
    body['confirm_password']=body['password']
    with Session(main.engine) as db:
        db.scalar(select(main.PasswordReset)).expires_at=time.time()-1;db.commit()
    assert client.post('/api/auth/reset-password',json=body).status_code==400
    token,_=reset_link(client,monkeypatch);body['token']=token
    with Session(main.engine) as db:
        db.scalar(select(main.AccountAccess)).status='suspended';db.commit()
    assert client.post('/api/auth/reset-password',json=body).status_code==200
    assert login(client,password=body['password']).status_code==403

def test_login_origin(client):
    registered(client)
    assert client.post('/api/auth/login',json={'email':'bryan@example.com','password':PASSWORD},headers={'origin':'https://evil.example'}).status_code==403
