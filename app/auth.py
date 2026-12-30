import os
from fastapi import Cookie
from datetime import datetime, timedelta, timezone
import jwt
from fastapi import Depends, HTTPException
from fastapi.security import OAuth2PasswordBearer
from pwdlib import PasswordHash
from sqlalchemy.ext.asyncio import AsyncSession
from .database import settings, get_db
from .models import User

password_hash = PasswordHash.recommended()
oauth = OAuth2PasswordBearer(tokenUrl='/auth/login')

def token_for(user):
    return jwt.encode({'sub': str(user.id), 'exp': datetime.now(timezone.utc) + timedelta(minutes=30)}, settings.jwt_secret, algorithm='HS256')

async def current_user(token: str = Depends(oauth), db: AsyncSession = Depends(get_db)):
    error = HTTPException(401, 'Invalid or expired token', headers={'WWW-Authenticate': 'Bearer'})
    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=['HS256'], options={'require': ['sub','exp']})
        uid = int(payload['sub'])
    except (jwt.InvalidTokenError, ValueError, TypeError):
        raise error
    user = await db.get(User, uid)
    if not user:
        raise error
    return user
#This keeps your existing bearer-token API authentication intact and introduces separate dependencies for browser pages.
async def browser_user(
    token: str | None = Cookie(default=None, alias="access_token"),
    db: AsyncSession = Depends(get_db)
):
    if not token:
        raise HTTPException(401, "Please log in")

    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret,
            algorithms=["HS256"],
            options={"require": ["sub", "exp"]}
        )
        uid = int(payload["sub"])
    except (jwt.InvalidTokenError, ValueError, TypeError):
        raise HTTPException(401, "Invalid or expired session")

    user = await db.get(User, uid)

    if not user:
        raise HTTPException(401, "User not found")

    return user


async def browser_admin(
    user: User = Depends(browser_user)
):
    if user.role != "admin":
        raise HTTPException(403, "Admin access required")

    return user

async def admin(user: User = Depends(current_user)):
    if user.role != 'admin':
        raise HTTPException(403, 'Admin access required')
    return user
