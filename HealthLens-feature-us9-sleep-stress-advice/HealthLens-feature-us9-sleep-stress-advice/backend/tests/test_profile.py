import io
import time
import pytest
from PIL import Image
from sqlalchemy import select
from sqlalchemy.orm import Session
from app import main
from test_registration import client, payload


def registered(client):
    body = payload(client)
    assert client.post('/api/auth/register', json=body).status_code == 201
    return body


def image_bytes(fmt='PNG',size=(32,32)):
    out=io.BytesIO()
    Image.new('RGB',size,'blue').save(out,format=fmt)
    return out.getvalue()


def test_profile_displays_saved_details_and_no_auth_secrets(client):
    body=registered(client)
    with Session(main.engine) as db:
        user=db.scalar(select(main.User))
        user.profile={**user.profile,'unexpected_secret':'not-for-public-response'}
        db.commit()
    response=client.get('/api/profile')
    assert response.status_code==200
    data=response.json()
    assert data['account']['email']==body['email']
    assert data['account']['name'] is None
    assert data['account']['phone'] is None
    assert data['account']['role']=='user'
    assert data['health']['age']==body['profile']['age']
    assert data['health']['follow_up_answers']==body['answers']
    assert data['has_avatar'] is False
    assert 'password_hash' not in response.text and 'unexpected_secret' not in response.text
    assert response.headers['cache-control']=='no-store'


@pytest.mark.parametrize('path',['/api/profile','/api/profile/avatar'])
def test_profile_requires_auth(client,path):
    assert client.get(path).status_code==401


def test_missing_avatar_returns_404(client):
    registered(client)
    assert client.get('/api/profile/avatar').status_code==404


@pytest.mark.parametrize('fmt,mime',[('PNG','image/png'),('JPEG','image/jpeg')])
def test_avatar_upload_is_normalized_private_and_persisted(client,fmt,mime):
    registered(client)
    response=client.put('/api/profile/avatar',content=image_bytes(fmt),headers={'content-type':mime})
    assert response.status_code==200
    assert client.get('/api/profile').json()['has_avatar'] is True
    picture=client.get('/api/profile/avatar')
    assert picture.status_code==200 and picture.headers['content-type']=='image/jpeg'
    assert picture.headers['cache-control']=='no-store'
    assert picture.headers['x-content-type-options']=='nosniff'
    with Image.open(io.BytesIO(picture.content)) as image:
        assert image.format=='JPEG'
        assert not image.getexif()
    client.post('/api/auth/logout')
    assert client.get('/api/profile/avatar').status_code==401


@pytest.mark.parametrize('data,mime,status',[
    (b'<svg/>','image/svg+xml',415),
    (b'fake image','image/png',422),
    (b'','image/jpeg',422),
    (b'x'*(2*1024*1024+1),'image/jpeg',413),
])
def test_invalid_avatar_rejected(client,data,mime,status):
    registered(client)
    assert client.put('/api/profile/avatar',content=data,headers={'content-type':mime}).status_code==status
    assert client.get('/api/profile').json()['has_avatar'] is False


def test_spoofed_type_and_oversized_dimensions_rejected(client):
    registered(client)
    assert client.put('/api/profile/avatar',content=image_bytes('PNG'),headers={'content-type':'image/jpeg'}).status_code==422
    assert client.put('/api/profile/avatar',content=image_bytes('PNG',(4097,1)),headers={'content-type':'image/png'}).status_code==422


def test_avatar_replacement_and_account_isolation(client):
    registered(client)
    assert client.put('/api/profile/avatar',content=image_bytes(),headers={'content-type':'image/png'}).status_code==200
    assert client.put('/api/profile/avatar',content=image_bytes('JPEG',(16,16)),headers={'content-type':'image/jpeg'}).status_code==200
    with Session(main.engine) as db:
        assert len(db.scalars(select(main.ProfileAvatar)).all())==1
    # Registering a second user changes the session; profile always resolves self.
    assert client.post('/api/auth/register',json=payload(client,'second@example.com')).status_code==201
    assert client.get('/api/profile').json()['account']['email']=='second@example.com'
    assert client.get('/api/profile/avatar').status_code==404
    assert client.get('/api/profile/another-user').status_code==404


@pytest.mark.parametrize('state',['expired','suspended'])
def test_profile_blocks_invalidated_access(client,state):
    registered(client)
    with Session(main.engine) as db:
        if state=='expired': db.scalar(select(main.LoginSession)).expires_at=time.time()-1
        else: db.scalar(select(main.AccountAccess)).status='suspended'
        db.commit()
    expected=401 if state=='expired' else 403
    assert client.get('/api/profile').status_code==expected
    assert client.put('/api/profile/avatar',content=image_bytes(),headers={'content-type':'image/png'}).status_code==expected


def test_upload_origin_and_no_session(client):
    assert client.put('/api/profile/avatar',content=image_bytes(),headers={'content-type':'image/png'}).status_code==401
    registered(client)
    assert client.put('/api/profile/avatar',content=image_bytes(),headers={'content-type':'image/png','origin':'https://evil.example'}).status_code==403
