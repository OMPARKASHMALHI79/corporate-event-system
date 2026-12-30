import os
from fastapi import Form, Response
from fastapi.responses import RedirectResponse
from .auth import browser_user, browser_admin
from fastapi import Request
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from contextlib import asynccontextmanager
from fastapi import FastAPI, Depends, HTTPException, Query
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import select, func, delete
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from .database import Base, engine, get_db, settings
from .models import User, Event, Registration
from .schemas import *
from .auth import password_hash, token_for, current_user, admin

@asynccontextmanager
async def lifespan(app):
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield
    await engine.dispose()

app = FastAPI(title='Acme Corporate Events', version='1.0', lifespan=lifespan)

async def commit(db):
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(409, 'Duplicate or conflicting record')

async def event_locked(db, eid):
    event = await db.scalar(select(Event).where(Event.id == eid).with_for_update())
    if not event:
        raise HTTPException(404, 'Event not found')
    return event

async def count_regs(db, eid):
    return await db.scalar(select(func.count()).select_from(Registration).where(Registration.event_id == eid))
# Static files
app.mount(
    "/static",
    StaticFiles(directory="app/static"),
    name="static"
)

# HTML templates
templates = Jinja2Templates(
    directory="app/templates"
)

@app.get("/", name="home")
async def home(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="home.html",
        context={
            "page_title": "Home"
        }
    )
COOKIE_SECURE = os.getenv(
    "COOKIE_SECURE", "false"
).lower() == "true"


@app.get("/login")
async def login_page(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="login.html",
        context={"error": None}
    )


@app.post("/login")
async def browser_login(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
    db: AsyncSession = Depends(get_db)
):
    email = username.strip().lower()

    user = await db.scalar(
        select(User).where(User.email == email)
    )

    if not user or not password_hash.verify(
        password, user.hashed_password
    ):
        return templates.TemplateResponse(
            request=request,
            name="login.html",
            context={"error": "Invalid email or password"},
            status_code=401
        )

    response = RedirectResponse(
        url="/admin" if user.role == "admin" else "/dashboard",
        status_code=303
    )

    response.set_cookie(
        key="access_token",
        value=token_for(user),
        httponly=True,
        secure=COOKIE_SECURE,
        samesite="lax",
        max_age=1800,
        path="/"
    )

    return response


@app.post("/logout")
async def browser_logout():
    response = RedirectResponse("/", status_code=303)
    response.delete_cookie(
        key="access_token",
        path="/",
        httponly=True,
        secure=COOKIE_SECURE,
        samesite="lax"
    )
    return response

@app.post('/auth/signup', response_model=UserOut, status_code=201, tags=['Auth'])
async def signup(data: Signup, db: AsyncSession = Depends(get_db)):
    email = str(data.email).lower()
    user = User(name=data.name, email=email, hashed_password=password_hash.hash(data.password), role='attendee')
    db.add(user)
    await commit(db)
    return user

@app.post('/auth/login', response_model=Token, tags=['Auth'])
async def login(form: OAuth2PasswordRequestForm = Depends(), db: AsyncSession = Depends(get_db)):
    user = await db.scalar(select(User).where(User.email == form.username.lower()))
    if not user or not password_hash.verify(form.password, user.hashed_password):
        raise HTTPException(401, 'Invalid credentials', headers={'WWW-Authenticate':'Bearer'})
    return Token(access_token=token_for(user))

@app.get('/auth/me', response_model=UserOut, tags=['Auth'])
async def me(user: User = Depends(current_user)):
    return user

@app.post('/events', response_model=EventOut, status_code=201, tags=['Events'])
async def create_event(data: EventIn, db: AsyncSession = Depends(get_db), user: User = Depends(admin)):
    event = Event(**data.model_dump())
    db.add(event)
    await commit(db)
    return event

@app.get('/events', response_model=list[EventOut], tags=['Events'])
async def list_events(search: str = '', status: str | None = None, offset: int = Query(0, ge=0), limit: int = Query(20, ge=1, le=100), db: AsyncSession = Depends(get_db), user: User = Depends(current_user)):
    q = select(Event)
    if user.role != 'admin':
        q = q.where(Event.status == 'published')
    if status:
        q = q.where(Event.status == status)
    if search:
        q = q.where(Event.title.icontains(search, autoescape=True))
    return (await db.scalars(q.order_by(Event.id).offset(offset).limit(limit))).all()

@app.get('/events/{eid}', response_model=EventOut, tags=['Events'])
async def get_event(eid: int, db: AsyncSession = Depends(get_db), user: User = Depends(current_user)):
    event = await db.get(Event, eid)
    if not event or (user.role != 'admin' and event.status != 'published'):
        raise HTTPException(404, 'Event not found')
    return event

@app.patch('/events/{eid}', response_model=EventOut, tags=['Events'])
async def update_event(eid: int, data: EventPatch, db: AsyncSession = Depends(get_db), user: User = Depends(admin)):
    event = await event_locked(db, eid)
    if event.status in ('cancelled','completed'):
        raise HTTPException(409, 'Event is closed')
    values = data.model_dump(exclude_unset=True)
    if any(v is None for v in values.values()):
        raise HTTPException(422, 'Fields cannot be null')
    if 'capacity' in values and values['capacity'] < await count_regs(db, eid):
        raise HTTPException(409, 'Capacity below registration count')
    for k,v in values.items():
        setattr(event,k,v)
    await commit(db)
    return event

@app.patch('/events/{eid}/status', response_model=EventOut, tags=['Events'])
async def change_status(eid: int, data: StatusIn, db: AsyncSession = Depends(get_db), user: User = Depends(admin)):
    event = await event_locked(db, eid)
    allowed = {'draft': {'published','cancelled'}, 'published': {'cancelled','completed'}}
    if data.status not in allowed.get(event.status, set()):
        raise HTTPException(409, 'Invalid status transition')
    event.status = data.status
    await commit(db)
    return event

@app.delete('/events/{eid}', status_code=204, tags=['Events'])
async def delete_event(eid: int, db: AsyncSession = Depends(get_db), user: User = Depends(admin)):
    event = await event_locked(db, eid)
    if event.status != 'draft' or await count_regs(db, eid):
        raise HTTPException(409, 'Only unregistered drafts can be deleted')
    await db.delete(event)
    await commit(db)

@app.post('/events/{eid}/registrations', response_model=RegistrationOut, status_code=201, tags=['Registrations'])
async def register(eid: int, db: AsyncSession = Depends(get_db), user: User = Depends(current_user)):
    event = await event_locked(db, eid)
    if event.status != 'published':
        raise HTTPException(409, 'Event is not open')
    existing = await db.scalar(select(Registration.id).where(Registration.event_id == eid, Registration.user_id == user.id))
    if existing:
        raise HTTPException(409, 'Already registered')
    if await count_regs(db, eid) >= event.capacity:
        raise HTTPException(409, 'Event is full')
    reg = Registration(event_id=eid, user_id=user.id)
    db.add(reg)
    await commit(db)
    return reg

@app.get('/registrations/me', response_model=list[RegistrationOut], tags=['Registrations'])
async def my_regs(db: AsyncSession = Depends(get_db), user: User = Depends(current_user)):
    return (await db.scalars(select(Registration).where(Registration.user_id == user.id).order_by(Registration.id))).all()

@app.delete('/events/{eid}/registrations/me', status_code=204, tags=['Registrations'])
async def cancel_reg(eid: int, db: AsyncSession = Depends(get_db), user: User = Depends(current_user)):
    event = await event_locked(db, eid)
    if event.status != 'published':
        raise HTTPException(409, 'Event is closed')
    reg = await db.scalar(select(Registration).where(Registration.event_id == eid, Registration.user_id == user.id))
    if not reg:
        raise HTTPException(404, 'Registration not found')
    await db.delete(reg)
    await commit(db)

@app.get('/admin/dashboard', tags=['Admin'])
async def dashboard(db: AsyncSession = Depends(get_db), user: User = Depends(admin)):
    async def total(model):
        return await db.scalar(select(func.count()).select_from(model))
    statuses = (await db.execute(select(Event.status, func.count()).group_by(Event.status))).all()
    return {'users': await total(User), 'events': await total(Event), 'registrations': await total(Registration), 'events_by_status': dict(statuses)}

@app.get('/admin/attendees', response_model=list[UserOut], tags=['Admin'])
async def attendees(offset: int = Query(0, ge=0), limit: int = Query(20, ge=1, le=100), db: AsyncSession = Depends(get_db), user: User = Depends(admin)):
    return (await db.scalars(select(User).where(User.role == 'attendee').order_by(User.id).offset(offset).limit(limit))).all()

@app.get('/admin/events/{eid}/attendees', response_model=list[UserOut], tags=['Admin'])
async def event_attendees(eid: int, db: AsyncSession = Depends(get_db), user: User = Depends(admin)):
    if not await db.get(Event, eid):
        raise HTTPException(404, 'Event not found')
    return (await db.scalars(select(User).join(Registration, Registration.user_id == User.id).where(Registration.event_id == eid))).all()
