"""Pydantic schemas cho quản lý công việc (TaskItem)."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict

TaskPriority = Literal["low", "medium", "high"]
TaskStatus = Literal["todo", "in_progress", "done", "cancelled"]


class TaskItemCreate(BaseModel):
    title: str
    description: str | None = None
    priority: TaskPriority = "medium"
    due_at: datetime | None = None
    remind_at: datetime | None = None
    owner_key: str = "default"
    notify_bot_id: UUID | None = None
    notify_chat_id: str | None = None


class TaskItemUpdate(BaseModel):
    title: str | None = None
    description: str | None = None
    priority: TaskPriority | None = None
    status: TaskStatus | None = None
    due_at: datetime | None = None
    remind_at: datetime | None = None


class TaskItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    title: str
    description: str | None
    priority: str
    status: str
    due_at: datetime | None
    remind_at: datetime | None
    created_at: datetime
    reminded_at: datetime | None
