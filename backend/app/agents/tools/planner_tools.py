"""Bộ tool quản lý công việc cho subagent `planner`."""

from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import UUID

from pydantic_ai import RunContext

from app.agents.assistant import Deps
from app.db.models.task_item import TaskItem
from app.db.session import get_db_context
from app.schemas.task_item import (
    TaskItemCreate,
    TaskItemResponse,
    TaskItemUpdate,
    TaskPriority,
    TaskStatus,
)
from app.services.task_item import TaskItemService

VN_TZ = timezone(timedelta(hours=7))


def _resolve_owner(ctx: RunContext[Deps]) -> str:
    return ctx.deps.user_id or str(ctx.deps.metadata.get("owner_key", "default"))


def _parse_iso(dt_str: str | None) -> datetime | None:
    if not dt_str:
        return None
    dt = datetime.fromisoformat(dt_str)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=VN_TZ)
    return dt


def _serialize_task(item: TaskItem) -> dict[str, Any]:
    data = TaskItemResponse.model_validate(item).model_dump(mode="json")
    if item.due_at is not None:
        data["due_at"] = item.due_at.astimezone(VN_TZ).isoformat(timespec="seconds")
    if item.remind_at is not None:
        data["remind_at"] = item.remind_at.astimezone(VN_TZ).isoformat(timespec="seconds")
    data["created_at"] = item.created_at.astimezone(VN_TZ).isoformat(timespec="seconds")
    return data


async def create_task(
    ctx: RunContext[Deps],
    title: str,
    description: str | None = None,
    priority: TaskPriority = "medium",
    due_at_iso: str | None = None,
    remind_at_iso: str | None = None,
) -> dict[str, Any]:
    """Tạo và lưu một công việc hoặc lời nhắc mới vào cơ sở dữ liệu.

    Args:
        title: Tiêu đề công việc ngắn gọn, rõ ràng.
        description: Chi tiết công việc (nếu có).
        priority: Mức ưu tiên ('low', 'medium', 'high').
        due_at_iso: Hạn hoàn thành định dạng ISO 8601 có múi giờ +07:00 (VD: '2026-11-30T19:00:00+07:00').
        remind_at_iso: Thời điểm nhắc nhở định dạng ISO 8601 có múi giờ +07:00 (VD: '2026-11-30T18:30:00+07:00').
    """
    bot_id_raw = ctx.deps.metadata.get("bot_id")
    async with get_db_context() as db:
        svc = TaskItemService(db)
        item = await svc.create(
            TaskItemCreate(
                title=title,
                description=description,
                priority=priority,
                due_at=_parse_iso(due_at_iso),
                remind_at=_parse_iso(remind_at_iso),
                owner_key=_resolve_owner(ctx),
                notify_bot_id=UUID(bot_id_raw) if bot_id_raw else None,
                notify_chat_id=ctx.deps.metadata.get("chat_id"),
            )
        )
        return _serialize_task(item)


async def list_tasks(
    ctx: RunContext[Deps],
    status: TaskStatus | None = None,
) -> list[dict[str, Any]]:
    """Lấy danh sách công việc đã lưu trong cơ sở dữ liệu.

    Mặc định để `status=None` để lấy toàn bộ công việc; chỉ truyền `status` ('todo', 'in_progress', 'done', 'cancelled') khi cần lọc.
    """
    async with get_db_context() as db:
        svc = TaskItemService(db)
        items = await svc.list_tasks(owner_key=_resolve_owner(ctx), status=status)
        return [_serialize_task(i) for i in items]


async def update_task(
    ctx: RunContext[Deps],
    task_id: str,
    title: str | None = None,
    description: str | None = None,
    priority: TaskPriority | None = None,
    status: TaskStatus | None = None,
    due_at_iso: str | None = None,
    remind_at_iso: str | None = None,
) -> dict[str, Any]:
    """Cập nhật thông tin, dời hạn hoặc đánh dấu hoàn thành ('done') cho một công việc theo task_id."""
    update_fields: dict[str, Any] = {}
    if title is not None:
        update_fields["title"] = title
    if description is not None:
        update_fields["description"] = description
    if priority is not None:
        update_fields["priority"] = priority
    if status is not None:
        update_fields["status"] = status
    if due_at_iso is not None:
        update_fields["due_at"] = _parse_iso(due_at_iso)
    if remind_at_iso is not None:
        update_fields["remind_at"] = _parse_iso(remind_at_iso)

    async with get_db_context() as db:
        svc = TaskItemService(db)
        item = await svc.update(UUID(task_id), _resolve_owner(ctx), TaskItemUpdate(**update_fields))
        return _serialize_task(item)


async def delete_task(ctx: RunContext[Deps], task_id: str) -> dict[str, str]:
    """Xóa vĩnh viễn một công việc theo task_id (chỉ gọi khi người dùng đã xác nhận xóa)."""
    async with get_db_context() as db:
        svc = TaskItemService(db)
        await svc.delete(UUID(task_id), _resolve_owner(ctx))
        return {"deleted_id": task_id, "status": "deleted"}
