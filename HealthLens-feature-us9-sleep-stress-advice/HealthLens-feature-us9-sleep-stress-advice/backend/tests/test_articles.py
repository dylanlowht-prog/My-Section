import time
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session
from app import main
from test_registration import client,payload

def registered(client):
    assert client.post('/api/auth/register',json=payload(client)).status_code==201

def test_list_has_titles_summaries_categories_not_bodies(client):
    registered(client)
    response=client.get('/api/articles')
    assert response.status_code==200
    data=response.json()
    assert data['total']==4 and len(data['articles'])==4
    assert set(data['categories'])=={'nutrition','fitness','sleep','mental_health'}
    assert all(a['title'] and a['summary'] and a['category'] for a in data['articles'])
    assert all('paragraphs' not in a for a in data['articles'])
    assert response.headers['cache-control']=='no-store'

@pytest.mark.parametrize('category',['nutrition','fitness','sleep','mental_health'])
def test_category_filter(client,category):
    registered(client)
    data=client.get('/api/articles',params={'category':category}).json()
    assert data['total']==1 and data['articles'][0]['category']==category

def test_detail_returns_original_summary_and_attribution(client):
    registered(client)
    response=client.get('/api/articles/balanced-plate-basics')
    data=response.json()
    assert response.status_code==200 and len(data['paragraphs'])>=2
    assert data['source_url'].startswith('https://www.healthhub.sg/')
    assert 'not the publisher' in data['attribution']
    assert data['content_type']=='HealthLens educational summary'
    assert 'password' not in response.text

def test_no_articles_for_category(client):
    registered(client)
    with Session(main.engine) as db:
        db.scalar(select(main.HealthArticle).where(main.HealthArticle.category=='sleep')).is_available=False;db.commit()
    data=client.get('/api/articles',params={'category':'sleep'}).json()
    assert data['articles']==[] and data['empty_message']=='No articles found for this category'

@pytest.mark.parametrize('slug',['not-found','balanced-plate-basics'])
def test_unavailable_detail(client,slug):
    registered(client)
    with Session(main.engine) as db:
        article=db.get(main.HealthArticle,'balanced-plate-basics');article.is_available=False;db.commit()
    response=client.get('/api/articles/'+slug)
    assert response.status_code==404 and response.json()['detail']=='This article is currently unavailable'

def test_seed_does_not_duplicate_or_republish(client):
    registered(client)
    with Session(main.engine) as db:
        article=db.get(main.HealthArticle,'balanced-plate-basics');article.is_available=False;article.title='Editor title';db.commit()
    main.seed_health_articles();main.seed_health_articles()
    with Session(main.engine) as db:
        assert len(db.scalars(select(main.HealthArticle)).all())==4
        article=db.get(main.HealthArticle,'balanced-plate-basics')
        assert not article.is_available and article.title=='Editor title'

def test_search_case_insensitive_and_literal_wildcards(client):
    registered(client)
    result=client.get('/api/articles',params={'q':'BALANCED'}).json()
    assert result['total']==1
    result=client.get('/api/articles',params={'q':'%'}).json()
    assert result['total']==0 and result['empty_message']=='No articles match your search'

def test_pagination(client):
    registered(client)
    with Session(main.engine) as db:
        for i in range(8):
            db.add(main.HealthArticle(slug='test-'+str(i),title='Extra test article',category='fitness',summary='Test summary',paragraphs=['Test only'],source_name='Test source',source_url='https://example.com',source_checked_on=main.date(2026,12,7),is_available=True))
        db.commit()
    first=client.get('/api/articles').json();second=client.get('/api/articles',params={'page':2}).json()
    assert first['total']==12 and len(first['articles'])==len(second['articles'])==6
    assert not {a['slug'] for a in first['articles']} & {a['slug'] for a in second['articles']}

@pytest.mark.parametrize('params',[{'category':'unknown'},{'page':0},{'q':'x'*101}])
def test_invalid_filters(client,params):
    registered(client)
    assert client.get('/api/articles',params=params).status_code==422

@pytest.mark.parametrize('path',['/api/articles','/api/articles/balanced-plate-basics'])
def test_articles_require_authentication(client,path):
    assert client.get(path).status_code==401

@pytest.mark.parametrize('state',['expired','suspended'])
def test_invalid_session_rejected(client,state):
    registered(client)
    with Session(main.engine) as db:
        if state=='expired':db.scalar(select(main.LoginSession)).expires_at=time.time()-1
        else:db.scalar(select(main.AccountAccess)).status='suspended'
        db.commit()
    expected=401 if state=='expired' else 403
    assert client.get('/api/articles').status_code==expected
    assert client.get('/api/articles/balanced-plate-basics').status_code==expected
