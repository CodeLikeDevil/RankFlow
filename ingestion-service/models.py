from datetime import datetime
from uuid import UUID, uuid4
from pydantic import BaseModel, Field


class InteractionEvent(BaseModel):
    event_id: UUID = Field(default_factory=uuid4)
    user_id: str
    item_id: str
    interaction_type: str
    timestamp: datetime

    class Config:
        extra = "forbid"
