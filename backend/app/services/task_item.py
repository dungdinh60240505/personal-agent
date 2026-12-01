"""Service xử lý nghiệp vụ quản lý công việc."""

import logging
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError
from app.db.models.task_item import TaskItem
from app.repositories.task_item import TaskItemRepository
from app.schemas.task_item import TaskItemCreate, TaskItemUpdate
from app.worker.procrastinate_app import procrastinate_app

logger = logging.getLogger(__name__)


class TaskItemService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self.repo = TaskItemRepository()

    async def _cancel_existing_job(self, job_id: int | None) -> None:
        if not job_id:
            return
        try:
            await procrastinate_app.job_manager.cancel_job_by_id_async(job_id, abort=False)
        except Exception as exc:
            logger.debug("Không thể hủy job %s (có thể đã chạy xong): %s", job_id, exc)

    async def _schedule_if_needed(self, item: TaskItem) -> TaskItem:
        if item.status in ("done", "cancelled") or item.remind_at is None:
            return item

        from app.worker.tasks.reminders import send_task_reminder

        now = datetime.now(UTC)
        schedule_time = item.remind_at if item.remind_at > now else now

        job_id = await send_task_reminder.configure(
            schedule_at=schedule_time,
            queueing_lock=f"task_reminder:{item.id}",
        ).defer_async(task_id=str(item.id))

        return await self.repo.update(
            self.db,
            item,
            {"reminder_job_id": job_id, "reminded_at": None},
        )

    async def create(self, data: TaskItemCreate) -> TaskItem:
        item = await self.repo.create(self.db, **data.model_dump())
        if item.remind_at is not None:
            item = await self._schedule_if_needed(item)
        return item

    async def list_tasks(self, owner_key: str, status: str | None = None) -> list[TaskItem]:
        return await self.repo.list_by_owner(self.db, owner_key=owner_key, status=status)

    async def update(self, task_id: UUID, owner_key: str, data: TaskItemUpdate) -> TaskItem:
        item = await self.repo.get_by_id(self.db, task_id, owner_key)
        if not item:
            raise NotFoundError(message="Không tìm thấy công việc", details={"id": str(task_id)})
        changes = data.model_dump(exclude_unset=True)
        old_job_id = item.reminder_job_id
        remind_changed = "remind_at" in changes
        closing_task = changes.get("status") in ("done", "cancelled")

        item = await self.repo.update(self.db, item, changes)

        if closing_task:
            await self._cancel_existing_job(old_job_id)
            item = await self.repo.update(self.db, item, {"reminder_job_id": None})
        elif remind_changed:
            await self._cancel_existing_job(old_job_id)
            item = await self.repo.update(self.db, item, {"reminder_job_id": None})
            if item.remind_at is not None:
                item = await self._schedule_if_needed(item)

        return item

    async def delete(self, task_id: UUID, owner_key: str) -> None:
        item = await self.repo.get_by_id(self.db, task_id, owner_key)
        if not item:
            raise NotFoundError(message="Không tìm thấy công việc", details={"id": str(task_id)})
        await self._cancel_existing_job(item.reminder_job_id)
        await self.repo.delete(self.db, item)
