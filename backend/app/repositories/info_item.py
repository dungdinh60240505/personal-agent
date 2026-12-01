"""Repository truy vấn bảng info_items."""

from typing import Any
from uuid import UUID

from sqlalchemy import Text, cast, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.info_item import InfoItem


class InfoItemRepository:
    async def create(self, db: AsyncSession, **kwargs: Any) -> InfoItem:
        item = InfoItem(**kwargs)
        db.add(item)
        await db.flush()
        await db.refresh(item)
        return item

    async def get_by_id(self, db: AsyncSession, item_id: UUID, owner_key: str) -> InfoItem | None:
        result = await db.execute(
            select(InfoItem).where(InfoItem.id == item_id, InfoItem.owner_key == owner_key)
        )
        return result.scalar_one_or_none()

    async def search_by_owner(
        self,
        db: AsyncSession,
        owner_key: str,
        query: str | None = None,
        item_type: str | None = None,
        tag: str | None = None,
        limit: int = 30,
    ) -> list[InfoItem]:
        stmt = select(InfoItem).where(InfoItem.owner_key == owner_key)
        if item_type:
            stmt = stmt.where(InfoItem.item_type == item_type)
        if tag:
            stmt = stmt.where(InfoItem.tags.contains([tag]))
        if query and query.strip():
            pattern = f"%{query.strip()}%"
            stmt = stmt.where(
                or_(
                    InfoItem.title.ilike(pattern),
                    InfoItem.content.ilike(pattern),
                    InfoItem.file_name.ilike(pattern),
                    InfoItem.extracted_text.ilike(pattern),
                    cast(InfoItem.tags, Text).ilike(pattern),
                )
            )
        stmt = stmt.order_by(InfoItem.created_at.desc()).limit(limit)
        result = await db.execute(stmt)
        return list(result.scalars().all())

    async def update(
        self, db: AsyncSession, db_item: InfoItem, update_data: dict[str, Any]
    ) -> InfoItem:
        for field, value in update_data.items():
            setattr(db_item, field, value)
        db.add(db_item)
        await db.flush()
        await db.refresh(db_item)
        return db_item

    async def delete(self, db: AsyncSession, db_item: InfoItem) -> None:
        await db.delete(db_item)
        await db.flush()
