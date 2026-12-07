from datetime import datetime,timedelta
from zoneinfo import ZoneInfo
import time
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session
from app import main
from app.dietary import build_plan,parse_allergies,filter_plan
from test_registration import client,payload

TODAY=datetime.now(ZoneInfo('Asia/Singapore')).date()
MONDAY=TODAY-timedelta(days=TODAY.weekday())

def registered(client,email='bryan@example.com',**updates):
    body=payload(client,email)
    body['profile'].update(updates)
    assert client.post('/api/auth/register',json=body).status_code==201

def test_week_schedule_and_stable_cache(client):
    registered(client)
    data=client.get('/api/dietary/plan').json()
    assert data['mode']=='profile_matched'
    assert data['week_start']==MONDAY.isoformat()
    assert len(data['days'])==7 and data['match_count']==21
    assert all(len(day['meals'])==3 for day in data['days'])
    assert client.get('/api/dietary/plan').json()==data
    with Session(main.engine) as db: assert len(db.scalars(select(main.MealSchedule)).all())==1
    assert 'password' not in str(data)

def test_keyword_search_case_insensitive_without_mutating_stored_plan(client):
    registered(client)
    data=client.get('/api/dietary/plan',params={'q':'TOFU'}).json()
    assert data['match_count']>0
    assert all('tofu' in ' '.join([meal['title'],*meal['ingredients']]).lower() for day in data['days'] for meal in day['meals'])
    assert client.get('/api/dietary/plan').json()['match_count']==21
    assert client.get('/api/dietary/plan',params={'q':'xyz-no-match'}).json()['match_count']==0

@pytest.mark.parametrize('diet,forbidden',[('vegan',{'milk','egg'}),('dairy-free',{'milk'}),('gluten-free',{'gluten','wheat','oats'})])
def test_diet_filters(client,diet,forbidden):
    registered(client,diet=diet)
    data=client.get('/api/dietary/plan').json()
    assert data['match_count']==21
    assert all(not set(meal['allergens']) & forbidden for day in data['days'] for meal in day['meals'])

@pytest.mark.parametrize('allergies',['soy, peanuts','milk and eggs','nuts','gluten'])
def test_allergy_exclusions(client,allergies):
    registered(client,allergies=allergies)
    data=client.get('/api/dietary/plan').json()
    excluded=set(data['excluded_allergens'])
    assert data['match_count']==21
    assert all(not set(meal['allergens']) & excluded for day in data['days'] for meal in day['meals'])

@pytest.mark.parametrize('allergies',['not sure','banana','no peanuts except milk','peanuts and unknown'])
def test_uncertain_allergies_hold_meals(client,allergies):
    registered(client,allergies=allergies)
    data=client.get('/api/dietary/plan').json()
    assert data['mode']=='guidance_only' and data['days']==[] and data['warnings']

def test_missing_metrics_baseline_and_no_fabrication(client):
    registered(client)
    with Session(main.engine) as db:
        user=db.scalar(select(main.User));user.profile={'diet':'vegan','allergies':'None'};db.commit()
    data=client.get('/api/dietary/plan').json()
    assert data['mode']=='baseline' and data['missing_metrics'] and data['guidelines']
    assert data['match_count']==21

def test_unsupported_diet_no_false_compatibility(client):
    registered(client,diet='halal and ketogenic')
    data=client.get('/api/dietary/plan').json()
    assert data['mode']=='guidance_only' and data['days']==[]

def test_profile_changes_refresh_cache(client):
    registered(client)
    client.get('/api/dietary/plan')
    with Session(main.engine) as db:
        user=db.scalar(select(main.User));user.profile={**user.profile,'diet':'vegan','allergies':'soy'};db.commit()
    data=client.get('/api/dietary/plan').json()
    assert data['matched_diet']=='vegan' and data['excluded_allergens']==['soy']
    with Session(main.engine) as db: assert len(db.scalars(select(main.MealSchedule)).all())==1

def test_account_isolation(client):
    registered(client,diet='vegan')
    client.get('/api/dietary/plan')
    registered(client,'second@example.com',allergies='unknown')
    data=client.get('/api/dietary/plan').json()
    assert data['mode']=='guidance_only'
    with Session(main.engine) as db: assert len(db.scalars(select(main.MealSchedule)).all())==2

@pytest.mark.parametrize('params',[{'week':'invalid'},{'week':(TODAY+timedelta(days=91)).isoformat()},{'q':'x'*101}])
def test_invalid_filters(client,params):
    registered(client)
    assert client.get('/api/dietary/plan',params=params).status_code==422

def test_auth_and_cache_headers(client):
    assert client.get('/api/dietary/plan').status_code==401
    registered(client)
    assert client.get('/api/dietary/plan').headers['cache-control']=='no-store'
    client.post('/api/auth/logout')
    assert client.get('/api/dietary/plan').status_code==401

@pytest.mark.parametrize('state',['expired','suspended'])
def test_restricted_access(client,state):
    registered(client)
    with Session(main.engine) as db:
        if state=='expired':db.scalar(select(main.LoginSession)).expires_at=time.time()-1
        else:db.scalar(select(main.AccountAccess)).status='suspended'
        db.commit()
    assert client.get('/api/dietary/plan').status_code==(401 if state=='expired' else 403)

def test_grocery_list_matches_filtered_meals(client):
    registered(client)
    data=client.get('/api/dietary/plan',params={'q':'breakfast'}).json()
    expected=sorted({ingredient for day in data['days'] for meal in day['meals'] for ingredient in meal['ingredients']})
    assert data['shopping_list']==expected and data['match_count']==7
