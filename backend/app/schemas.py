"""Request bodies (validated by Pydantic). Responses are plain dictionaries."""
from datetime import date
from typing import Literal, Optional
from uuid import UUID

from pydantic import BaseModel, Field, field_validator, model_validator

Level = Literal["beginner", "intermediate", "advanced"]
Visibility = Literal["everyone", "event_only", "hidden"]
Priority = Literal["balanced", "skill_gaps_first", "best_skill_match", "weekend_availability"]
TaskStatus = Literal["todo", "in_progress", "done"]
ReportReason = Literal["spam", "fake_profile", "harassment", "inappropriate", "other"]


def _clean_link(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    value = value.strip()
    if not value:
        return None
    if not value.lower().startswith(("http://", "https://")):
        raise ValueError("Links must start with http:// or https://")
    return value


class SkillIn(BaseModel):
    skill_id: int
    level: Level
    proof_link: Optional[str] = Field(default=None, max_length=500)

    _link = field_validator("proof_link")(_clean_link)


class ProfileIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    college: str = Field(min_length=1, max_length=150)
    phone: Optional[str] = Field(default=None, max_length=20)
    bio: Optional[str] = Field(default=None, max_length=500)
    visibility: Visibility = "everyone"
    projects_count: int = Field(default=0, ge=0, le=100)
    competitions_count: int = Field(default=0, ge=0, le=100)
    skills: list[SkillIn] = Field(default_factory=list, max_length=30)
    preferred_role_ids: list[int] = Field(default_factory=list, max_length=6)
    interests: list[str] = Field(default_factory=list, max_length=10)
    weekdays: bool = False
    weekends: bool = False
    hours_per_week: int = Field(default=0, ge=0, le=80)

    @field_validator("name", "college")
    @classmethod
    def _strip(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("must not be empty")
        return v

    @field_validator("interests")
    @classmethod
    def _interests(cls, v: list[str]) -> list[str]:
        cleaned = []
        for item in v:
            item = item.strip().lower()
            if item and len(item) <= 30 and item not in cleaned:
                cleaned.append(item)
        return cleaned

    @model_validator(mode="after")
    def _no_duplicate_skills(self):
        ids = [s.skill_id for s in self.skills]
        if len(ids) != len(set(ids)):
            raise ValueError("Each skill can only be listed once")
        return self


class MatchRequest(BaseModel):
    event_id: int
    needed_role_ids: list[int] = Field(min_length=1, max_length=6)
    team_id: Optional[UUID] = None
    priority: Priority = "balanced"
    limit: int = Field(default=10, ge=1, le=30)


class SkillMatchRequest(BaseModel):
    student_ids: list[UUID] = Field(min_length=1, max_length=10)
    skill_ids: Optional[list[int]] = Field(default=None, max_length=30)
    event_id: Optional[int] = None
    role_ids: Optional[list[int]] = Field(default=None, max_length=6)

    @model_validator(mode="after")
    def _need_skills(self):
        if not self.skill_ids and not (self.event_id and self.role_ids):
            raise ValueError("Send skill_ids, or event_id together with role_ids")
        return self


class TeamCreate(BaseModel):
    event_id: int
    name: str = Field(min_length=1, max_length=80)
    goal: Optional[str] = Field(default=None, max_length=300)
    max_size: int = Field(default=4, ge=2, le=10)
    needed_role_ids: list[int] = Field(default_factory=list, max_length=6)
    my_role_id: Optional[int] = None


class NeededRolesUpdate(BaseModel):
    role_ids: list[int] = Field(max_length=6)


class TaskCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    owner_id: Optional[UUID] = None


class TaskUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=200)
    status: Optional[TaskStatus] = None
    owner_id: Optional[UUID] = None
    clear_owner: bool = False


class LinkCreate(BaseModel):
    label: str = Field(min_length=1, max_length=60)
    url: str = Field(max_length=500)

    @field_validator("url")
    @classmethod
    def _url(cls, v: str) -> str:
        cleaned = _clean_link(v)
        if cleaned is None:
            raise ValueError("url is required")
        return cleaned


class InvitationCreate(BaseModel):
    kind: Literal["invite", "join_request"]
    team_id: UUID
    receiver_id: Optional[UUID] = None   # required for "invite"; ignored for "join_request"
    role_id: Optional[int] = None
    message: str = Field(min_length=1, max_length=500)

    @field_validator("message")
    @classmethod
    def _msg(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("A short message is required")
        return v


class InvitationRespond(BaseModel):
    accept: bool


class ConnectionCreate(BaseModel):
    addressee_id: UUID
    message: Optional[str] = Field(default=None, max_length=300)

    @field_validator("message")
    @classmethod
    def _connection_message(cls, value: Optional[str]) -> Optional[str]:
        value = value.strip() if value else None
        return value or None


class ConnectionRespond(BaseModel):
    accept: bool


class MessageCreate(BaseModel):
    body: str = Field(min_length=1, max_length=1000)


class MessageReport(BaseModel):
    reason: ReportReason
    details: Optional[str] = Field(default=None, max_length=500)


class ChecklistCreate(BaseModel):
    title: str = Field(min_length=1, max_length=100)

    @field_validator("title")
    @classmethod
    def _title(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Title must not be empty")
        return value


class ChecklistItemCreate(BaseModel):
    text: str = Field(min_length=1, max_length=300)
    assignee_id: Optional[UUID] = None
    due_date: Optional[date] = None

    @field_validator("text")
    @classmethod
    def _item_text(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Item text must not be empty")
        return value


class ChecklistItemUpdate(BaseModel):
    text: Optional[str] = Field(default=None, min_length=1, max_length=300)
    done: Optional[bool] = None
    assignee_id: Optional[UUID] = None
    due_date: Optional[date] = None
    position: Optional[int] = Field(default=None, ge=0)

    @model_validator(mode="after")
    def _position_must_not_be_null(self):
        if "position" in self.model_fields_set and self.position is None:
            raise ValueError("Position must be a non-negative integer")
        return self

    @field_validator("text")
    @classmethod
    def _updated_item_text(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        value = value.strip()
        if not value:
            raise ValueError("Item text must not be empty")
        return value


class TeamNoteCreate(BaseModel):
    title: str = Field(min_length=1, max_length=100)
    body: str = Field(default="", max_length=20000)

    @field_validator("title")
    @classmethod
    def _note_title(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Title must not be empty")
        return value


class TeamNoteUpdate(BaseModel):
    title: str = Field(min_length=1, max_length=100)
    body: str = Field(max_length=20000)
    version: int = Field(ge=1)

    @field_validator("title")
    @classmethod
    def _updated_note_title(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Title must not be empty")
        return value


class BlockIn(BaseModel):
    student_id: UUID


class ReportIn(BaseModel):
    student_id: UUID
    reason: ReportReason
    details: Optional[str] = Field(default=None, max_length=500)


class NotificationSettingsIn(BaseModel):
    invites: bool = True
    team_updates: bool = True
    deadlines: bool = True
