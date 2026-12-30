from datetime import datetime
from typing import Literal
from pydantic import BaseModel, ConfigDict, EmailStr, Field, AwareDatetime

class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)
class Signup(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
class UserOut(ORM):
    id: int
    name: str
    email: EmailStr
    role: str
class Token(BaseModel):
    access_token: str
    token_type: str = 'bearer'
class EventIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=1, max_length=2000)
    location: str = Field(min_length=1, max_length=200)
    event_date: AwareDatetime
    capacity: int = Field(gt=0, le=100000)
class EventPatch(BaseModel):
    title: str | None = Field(None, min_length=1, max_length=200)
    description: str | None = Field(None, min_length=1, max_length=2000)
    location: str | None = Field(None, min_length=1, max_length=200)
    event_date: AwareDatetime | None = None
    capacity: int | None = Field(None, gt=0, le=100000)
class EventOut(ORM):
    id: int
    title: str
    description: str
    location: str
    event_date: datetime
    capacity: int
    status: str
class StatusIn(BaseModel):
    status: Literal['published', 'cancelled', 'completed']
class RegistrationOut(ORM):
    id: int
    user_id: int
    event_id: int
    registered_at: datetime
