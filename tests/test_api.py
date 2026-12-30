import os
os.environ['JWT_SECRET'] = 'test-only-secret-at-least-32-characters'
os.environ['DATABASE_URL'] = 'sqlite+aiosqlite:///:memory:'
import pytest
import pytest_asyncio
from httpx import AsyncClient, ASGITransport
from app.main import app
from app.database import Base, engine, Session
from app.models import User
from app.auth import password_hash
from app.create_admin import reset_admin

@pytest_asyncio.fixture
async def client():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    async with Session() as db:
        db.add(User(name='Admin', email='admin@example.com', role='admin', hashed_password=password_hash.hash('password123')))
        await db.commit()
    async with AsyncClient(transport=ASGITransport(app=app), base_url='http://test') as c:
        yield c
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()

async def login(c, email):
    r = await c.post('/auth/login', data={'username':email,'password':'password123'})
    assert r.status_code == 200
    return {'Authorization':'Bearer ' + r.json()['access_token']}

@pytest.mark.asyncio
async def test_registration_rules(client):
    c = client
    for name in ['alice','bob']:
        r = await c.post('/auth/signup', json={'name':name,'email':name+'@example.com','password':'password123'})
        assert r.status_code == 201
    admin = await login(c,'admin@example.com')
    alice = await login(c,'alice@example.com')
    bob = await login(c,'bob@example.com')
    data = {'title':'Workshop','description':'Python','location':'Hall A','event_date':'2030-01-01T10:00:00Z','capacity':1}
    assert (await c.post('/events',json=data,headers=alice)).status_code == 403
    r = await c.post('/events',json=data,headers=admin)
    assert r.status_code == 201
    eid = r.json()['id']
    url = f'/events/{eid}'
    assert (await c.post(url+'/registrations',headers=alice)).status_code == 409
    assert (await c.patch(url+'/status',json={'status':'published'},headers=admin)).status_code == 200
    assert (await c.post(url+'/registrations',headers=alice)).status_code == 201
    assert (await c.post(url+'/registrations',headers=alice)).status_code == 409
    assert (await c.post(url+'/registrations',headers=bob)).status_code == 409
    assert len((await c.get('/registrations/me',headers=alice)).json()) == 1
    assert (await c.delete(url+'/registrations/me',headers=alice)).status_code == 204
    assert (await c.post(url+'/registrations',headers=bob)).status_code == 201

@pytest.mark.asyncio
async def test_validation_and_auth(client):
    assert (await client.get('/events')).status_code == 401
    assert (await client.post('/auth/signup',json={'name':'A','email':'bad','password':'short'})).status_code == 422
    assert (await client.post('/auth/login',data={'username':'admin@example.com','password':'wrong'})).status_code == 401

@pytest.mark.asyncio
async def test_reset_existing_admin_password(client):
    assert await reset_admin('admin@example.com', 'new-password-123') == 'reset'
    assert (await client.post(
        '/auth/login',
        data={'username': 'admin@example.com', 'password': 'new-password-123'},
    )).status_code == 200
    assert (await client.post(
        '/auth/login',
        data={'username': 'admin@example.com', 'password': 'password123'},
    )).status_code == 401
