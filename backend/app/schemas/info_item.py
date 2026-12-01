"""Pydantic schemas cho quản lý thông tin & tài liệu cá nhân (InfoItem)."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

InfoItemType = Literal[
    "text",
    "photo",
    "video",
    "audio",
    "voice",
    "pdf",
    "excel",
    "document",
]


class InfoItemCreate(BaseModel):
    title: str
    content: str | None = None
    item_type: InfoItemType = "text"
    tags: list[str] = Field(default_factory=list)
    owner_key: str = "default"
    file_name: str | None = None
    mime_type: str | None = None
    file_size: int | None = None
    storage_path: str | None = None
    telegram_file_id: str | None = None
    extracted_text: str | None = None


class InfoItemUpdate(BaseModel):
    title: str | None = None
    content: str | None = None
    tags: list[str] | None = None


class InfoItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    title: str
    content: str | None
    item_type: str
    tags: list[str]
    file_name: str | None
    mime_type: str | None
    file_size: int | None
    storage_path: str | None
    telegram_file_id: str | None
    created_at: datetime
    updated_at: datetime | None = None


class InfoItemDetailResponse(InfoItemResponse):
    extracted_text: str | None = None
