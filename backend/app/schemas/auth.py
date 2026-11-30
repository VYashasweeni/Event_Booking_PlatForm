from uuid import UUID
from datetime import datetime
from pydantic import BaseModel, EmailStr, Field, constr, ConfigDict


class UserRegister(BaseModel):
    full_name: str = Field(default="", max_length=200)
    email: EmailStr
    password: constr(min_length=8, max_length=128)
    role: str = "USER"


class UserLogin(BaseModel):
    email: EmailStr
    password: str


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserOut(BaseModel):
    id: UUID
    full_name: str
    email: str
    role: str
    is_active: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
