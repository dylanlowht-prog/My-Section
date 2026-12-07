import time
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session
from app import main
from test_registration import client, payload

PASSWORD='correct horse battery'

def registered(client):
    body=payload(client)
    assert client.post('/api/auth/register',json=body).status_code==201
    return body

def details(**changes):
    return {'name':'Bryan Lee','phone':'+65 8123 4567','address':'Example Street\nSingapore','current_password':PASSWORD,**changes}

def change(**changes):
    return {'current_password':PASSWORD,'new_password':'a new secure password','confirm_password':'a new secure password',**changes}

def test_edit_preserves_health_and_persists(client):
    body=registered(client)
    r=client.put('/api/profile',json=details())
    assert r.status_code==200
    assert r.json()['profile']['account']['name']=='Bryan Lee'
    assert r.json()['profile']['account']['address']=='Example Street\nSingapore'
    assert client.get('/api/profile').json()['account']['phone']=='+65 8123 4567'
    with Session(main.engine) as db:
        user=db.scalar(select(main.User))
        assert user.email==body['email']
        assert user.profile['goals']==body['profile']['goals']
        assert user.profile['follow_up_answers']==body['answers']
        assert main.password_hasher.verify(PASSWORD,user.password_hash)
    assert PASSWORD not in r.text

def test_wrong_password_no_changes(client):
    registered(client)
    before=client.get('/api/profile').json()
    r=client.put('/api/profile',json=details(current_password='incorrect'))
    assert r.status_code==403
    assert client.get('/api/profile').json()==before

@pytest.mark.parametrize('extra',[
    {'phone':'abcd'}, {'name':'x'*101}, {'address':'x'*501}, {'phone':'123'},
    {'role':'admin'}, {'email':'new@example.com'}, {'user_id':'someone-else'}, {'age':45},
])
def test_invalid_fields_and_mass_assignment_rejected(client,extra):
    registered(client)
    response=client.put('/api/profile',json=details(**extra))
    assert response.status_code==422
    assert PASSWORD not in response.text
    assert client.get('/api/profile').json()['account']['name'] is None

def test_optional_fields_can_be_cleared(client):
    registered(client)
    assert client.put('/api/profile',json=details()).status_code==200
    assert client.put('/api/profile',json=details(name='',phone='',address='')).status_code==200
    account=client.get('/api/profile').json()['account']
    assert account['name'] is account['phone'] is account['address'] is None

def test_unauthenticated_and_origin(client):
    assert client.put('/api/profile',json=details()).status_code==401
    registered(client)
    assert client.put('/api/profile',json=details(),headers={'origin':'https://evil.example'}).status_code==403

@pytest.mark.parametrize('state',['expired','suspended'])
def test_expired_or_suspended_cannot_edit(client,state):
    registered(client)
    with Session(main.engine) as db:
        if state=='expired': db.scalar(select(main.LoginSession)).expires_at=time.time()-1
        else: db.scalar(select(main.AccountAccess)).status='suspended'
        db.commit()
    assert client.put('/api/profile',json=details()).status_code==(401 if state=='expired' else 403)

def test_reauth_bruteforce_locks(client):
    registered(client)
    for _ in range(5): assert client.put('/api/profile',json=details(current_password='wrong')).status_code==403
    assert client.put('/api/profile',json=details()).status_code==403

def test_change_password_revokes_all_sessions_resets_and_cookie(client):
    registered(client)
    token=client.cookies.get('healthlens_session')
    with Session(main.engine) as db:
        user=db.scalar(select(main.User))
        db.add(main.LoginSession(token_hash=main.digest('second-device'),user_id=user.id,expires_at=time.time()+3600))
        db.add(main.PasswordReset(token_hash=main.digest('old-reset-token'),user_id=user.id,expires_at=time.time()+1800))
        db.commit()
    r=client.post('/api/auth/change-password',json=change())
    assert r.status_code==200 and 'Max-Age=0' in r.headers['set-cookie']
    assert client.get('/api/auth/me').status_code==401
    with Session(main.engine) as db:
        assert db.scalar(select(main.LoginSession)) is None
        assert db.scalar(select(main.PasswordReset)) is None
    assert client.get('/api/auth/me',headers={'cookie':'healthlens_session='+token}).status_code==401
    assert client.post('/api/auth/login',json={'email':'bryan@example.com','password':PASSWORD}).status_code==401
    assert client.post('/api/auth/login',json={'email':'bryan@example.com','password':'a new secure password'}).status_code==200

@pytest.mark.parametrize('extra,status',[
    ({'current_password':'incorrect'},403),
    ({'confirm_password':'does not match'},422),
    ({'new_password':'short','confirm_password':'short'},422),
    ({'new_password':PASSWORD,'confirm_password':PASSWORD},422),
])
def test_change_password_invalid_leaves_existing_credentials(client,extra,status):
    registered(client)
    r=client.post('/api/auth/change-password',json=change(**extra))
    assert r.status_code==status
    assert PASSWORD not in r.text
    with Session(main.engine) as db:
        assert main.password_hasher.verify(PASSWORD,db.scalar(select(main.User)).password_hash)

def test_edit_only_current_account(client):
    registered(client)
    assert client.post('/api/auth/register',json=payload(client,'second@example.com')).status_code==201
    assert client.put('/api/profile',json=details(name='Second User')).status_code==200
    with Session(main.engine) as db:
        first=db.scalar(select(main.User).where(main.User.email=='bryan@example.com'))
        second=db.scalar(select(main.User).where(main.User.email=='second@example.com'))
        assert first.profile.get('name') is None
        assert second.profile['name']=='Second User'
