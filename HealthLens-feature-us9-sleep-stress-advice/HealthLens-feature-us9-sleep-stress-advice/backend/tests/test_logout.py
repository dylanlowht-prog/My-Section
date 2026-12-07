import time
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session
from app import main
from test_registration import client, payload


def register(client):
    assert client.post('/api/auth/register', json=payload(client)).status_code == 201
    return client.cookies.get('healthlens_session')


@pytest.mark.parametrize('role', ['user', 'admin'])
def test_logout_revokes_current_session_and_cookie(client, role):
    token = register(client)
    with Session(main.engine) as db:
        db.scalar(select(main.AccountAccess)).role = role
        db.commit()
    response = client.post('/api/auth/logout')
    assert response.status_code == 200
    assert response.json() == {'message':'You have been successfully logged out.', 'session_expired':False}
    assert 'Max-Age=0' in response.headers['set-cookie']
    assert 'HttpOnly' in response.headers['set-cookie']
    assert response.headers['cache-control'] == 'no-store'
    with Session(main.engine) as db:
        assert db.get(main.LoginSession, main.digest(token)) is None
    assert client.get('/api/auth/me').status_code == 401
    # Replaying the deleted token cannot regain access.
    assert client.get('/api/auth/me', headers={'cookie':'healthlens_session='+token}).status_code == 401
    assert client.get('/api/admin/overview', headers={'cookie':'healthlens_session='+token}).status_code == 401


def test_expired_logout_skips_invalidation_but_clears_cookie(client):
    token = register(client)
    with Session(main.engine) as db:
        db.get(main.LoginSession, main.digest(token)).expires_at = time.time()-1
        db.commit()
    response = client.post('/api/auth/logout')
    assert response.status_code == 200 and response.json()['session_expired'] is True
    assert 'Max-Age=0' in response.headers['set-cookie']
    # Expired row is left for routine expiry cleanup; it cannot authenticate.
    with Session(main.engine) as db:
        assert db.get(main.LoginSession, main.digest(token)) is not None
    assert client.get('/api/auth/me', headers={'cookie':'healthlens_session='+token}).status_code == 401


def test_missing_cookie_and_repeated_logout_are_successful(client):
    for _ in range(2):
        response = client.post('/api/auth/logout')
        assert response.status_code == 200 and response.json()['session_expired'] is True


def test_logout_only_revokes_current_device_session(client):
    current = register(client)
    with Session(main.engine) as db:
        user = db.scalar(select(main.User))
        db.add(main.LoginSession(token_hash=main.digest('other-device-token'), user_id=user.id, expires_at=time.time()+3600))
        db.commit()
    client.post('/api/auth/logout')
    with Session(main.engine) as db:
        assert db.get(main.LoginSession, main.digest(current)) is None
        assert db.get(main.LoginSession, main.digest('other-device-token')) is not None


def test_cross_origin_logout_is_rejected(client):
    register(client)
    response = client.post('/api/auth/logout', headers={'origin':'https://untrusted.example'})
    assert response.status_code == 403
    assert client.get('/api/auth/me').status_code == 200
