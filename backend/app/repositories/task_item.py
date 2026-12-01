"""Repository truy vấn bảng task_items."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.task_item import TaskItem


class TaskItemRepository:
    async def create(self, db: AsyncSession, **kwargs) -> TaskItem:
        item = TaskItem(**kwargs)
        db.add(item)
        await db.flush()
        await db.refresh(item)
        return item

    async def get_by_id(self, db: AsyncSession, task_id: UUID, owner_key: str) -> TaskItem | None:
        result = await db.execute(
            select(TaskItem).where(TaskItem.id == task_id, TaskItem.owner_key == owner_key)
        )
        return result.scalar_one_or_none()

    async def list_by_owner(
        self,
        db: AsyncSession,
        owner_key: str,
        status: str | None = None,
        limit: int = 50,
    ) -> list[TaskItem]:
        stmt = select(TaskItem).where(TaskItem.owner_key == owner_key)
        if status:
            stmt = stmt.where(TaskItem.status == status)
        stmt = stmt.order_by(TaskItem.due_at.asc().nulls_last(), TaskItem.created_at.desc()).limit(
            limit
        )
        result = await db.execute(stmt)
        return list(result.scalars().all())

    async def update(self, db: AsyncSession, db_item: TaskItem, update_data: dict) -> TaskItem:
        for field, value in update_data.items():
            setattr(db_item, field, value)
        db.add(db_item)
        await db.flush()
        await db.refresh(db_item)
        return db_item

    async def delete(self, db: AsyncSession, db_item: TaskItem) -> None:
        await db.delete(db_item)
        await db.flush()

    async def get_by_id_internal(self, db: AsyncSession, task_id: UUID) -> TaskItem | None:
        return await db.get(TaskItem, task_id)
