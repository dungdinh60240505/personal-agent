"""Service xử lý nghiệp vụ quản lý công việc."""

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError
from app.db.models.task_item import TaskItem
from app.repositories.task_item import TaskItemRepository
from app.schemas.task_item import TaskItemCreate, TaskItemUpdate


class TaskItemService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self.repo = TaskItemRepository()

    async def create(self, data: TaskItemCreate) -> TaskItem:
        return await self.repo.create(self.db, **data.model_dump())

    async def list_tasks(self, owner_key: str, status: str | None = None) -> list[TaskItem]:
        return await self.repo.list_by_owner(self.db, owner_key=owner_key, status=status)

    async def update(self, task_id: UUID, owner_key: str, data: TaskItemUpdate) -> TaskItem:
        item = await self.repo.get_by_id(self.db, task_id, owner_key)
        if not item:
            raise NotFoundError(message="Không tìm thấy công việc", details={"id": str(task_id)})
        return await self.repo.update(self.db, item, data.model_dump(exclude_unset=True))

    async def delete(self, task_id: UUID, owner_key: str) -> None:
        item = await self.repo.get_by_id(self.db, task_id, owner_key)
        if not item:
            raise NotFoundError(message="Không tìm thấy công việc", details={"id": str(task_id)})
        await self.repo.delete(self.db, item)

