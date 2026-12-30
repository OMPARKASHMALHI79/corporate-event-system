from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy.orm import DeclarativeBase
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    database_url: str = 'sqlite+aiosqlite:///./events.db'
    jwt_secret: str
    admin_email: str = ''
    model_config = SettingsConfigDict(env_file='.env', extra='ignore')

settings = Settings()
if len(settings.jwt_secret) < 32:
    raise ValueError('JWT_SECRET must contain at least 32 characters')
engine = create_async_engine(settings.database_url)
Session = async_sessionmaker(engine, expire_on_commit=False)
class Base(DeclarativeBase):
    pass
async def get_db():
    async with Session() as session:
        yield session
