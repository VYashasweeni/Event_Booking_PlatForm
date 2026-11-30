from uuid import UUID
from datetime import datetime
from pydantic import BaseModel, ConfigDict


class BaseOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class MessageOut(BaseOut):
    detail: str
