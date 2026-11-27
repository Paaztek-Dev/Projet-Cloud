from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.models import InspectionStatus, ReportStatus, Role


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=256)


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"  # noqa: S105 - type de jeton, pas un secret


class UserOut(ORM):
    id: int
    email: str
    full_name: str
    role: Role
    is_active: bool


class UserIn(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=1, max_length=255)
    password: str = Field(min_length=12, max_length=256)
    role: Role


class LotIn(BaseModel):
    order_number: str = Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9._-]+$")
    board_reference: str = Field(min_length=1, max_length=128)
    production_line: str = Field(min_length=1, max_length=64)


class LotOut(ORM):
    id: int
    order_number: str
    board_reference: str
    production_line: str
    created_at: datetime


class LotSummary(LotOut):
    total: int
    pending: int
    ok: int
    ko: int


class InspectionOut(ORM):
    id: int
    lot_id: int
    component_ref: str
    status: InspectionStatus
    has_thumbnail: bool
    submitted_at: datetime
    reviewed_at: datetime | None
    review_comment: str | None


class ReviewIn(BaseModel):
    decision: Literal["ok", "ko"]
    comment: str | None = Field(default=None, max_length=2000)


class ReportOut(ORM):
    id: int
    lot_id: int
    status: ReportStatus
    created_at: datetime
    completed_at: datetime | None
