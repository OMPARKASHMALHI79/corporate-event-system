import asyncio
from getpass import getpass
from sqlalchemy import select
from .database import Base, engine, Session
from .models import User
from .auth import password_hash

async def reset_admin(email: str, password: str) -> str:
    from pydantic import TypeAdapter, EmailStr
    email = str(TypeAdapter(EmailStr).validate_python(email.strip().lower()))
    if len(password) < 8:
        raise ValueError('Password too short')

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    async with Session() as db:
        user = await db.scalar(select(User).where(User.email == email))
        if user:
            user.hashed_password = password_hash.hash(password)
            user.role = 'admin'
            action = 'reset'
        else:
            user = User(
                name='Administrator',
                email=email,
                hashed_password=password_hash.hash(password),
                role='admin',
            )
            db.add(user)
            action = 'created'
        await db.commit()
    return action

async def main():
    email = input('Admin email: ').strip().lower()
    password = getpass('Admin password (8+ characters): ')
    action = await reset_admin(email, password)
    await engine.dispose()
    print(f'Admin {action}')
if __name__ == '__main__':
    asyncio.run(main())
