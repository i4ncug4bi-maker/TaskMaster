from datetime import date, datetime, timezone
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, StringConstraints, field_validator, model_validator

Priority = Literal["Low", "Medium", "High"]
Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Category = Annotated[str, StringConstraints(strip_whitespace=True, max_length=80)]


class InputModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class UserCreate(InputModel):
    email: EmailStr = Field(max_length=255)
    password: str = Field(min_length=8, max_length=128)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    email: EmailStr
    is_active: bool


class Token(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"


def valid_date(value):
    if value is None:
        return None
    if not isinstance(value, str) or len(value) != 10:
        raise ValueError("Deadline must be YYYY-MM-DD")
    try:
        parsed = date.fromisoformat(value)
    except ValueError:
        raise ValueError("Deadline must be a valid calendar date") from None
    if parsed.isoformat() != value:
        raise ValueError("Deadline must be YYYY-MM-DD")
    return value


class TaskBase(InputModel):
    title: Title
    category: Category | None = None
    due_date: str | None = None
    priority: Priority = "Medium"
    done: bool = Field(default=False, strict=True)

    @field_validator("due_date")
    @classmethod
    def validate_date(cls, value):
        return valid_date(value)

    @field_validator("category")
    @classmethod
    def clean_category(cls, value):
        return value or None


class TaskCreate(TaskBase):
    pass


class TaskUpdate(InputModel):
    title: Title | None = None
    category: Category | None = None
    due_date: str | None = None
    priority: Priority | None = None
    done: bool | None = Field(default=None, strict=True)

    @field_validator("due_date")
    @classmethod
    def validate_date(cls, value):
        return valid_date(value)

    @field_validator("category")
    @classmethod
    def clean_category(cls, value):
        return value or None

    @model_validator(mode="after")
    def reject_required_nulls(self):
        for field in ("title", "priority", "done"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null")
        return self


class TaskOut(BaseModel):
    # Keep legacy stored values readable while validating all new writes.
    model_config = ConfigDict(from_attributes=True)
    id: int
    title: str
    category: str | None
    due_date: str | None
    priority: Priority
    done: bool
    owner_id: int
    created_at: datetime
    updated_at: datetime

    @field_validator("created_at", "updated_at")
    @classmethod
    def as_utc(cls, value):
        return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)
