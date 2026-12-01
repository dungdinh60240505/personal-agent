"""Bộ tool quản lý thông tin, tài liệu & media cá nhân cho subagent `vault`."""

from datetime import timedelta, timezone
from typing import Any
from uuid import UUID

from pydantic_ai import RunContext

from app.agents.assistant import Deps
from app.core.channel_crypto import decrypt_token
from app.db.models.info_item import InfoItem
from app.db.session import get_db_context
from app.repositories import channel_bot_repo, channel_session_repo
from app.schemas.info_item import (
    InfoItemCreate,
    InfoItemDetailResponse,
    InfoItemResponse,
    InfoItemType,
    InfoItemUpdate,
)
from app.services.file_storage import get_file_storage
from app.services.info_item import InfoItemService

VN_TZ = timezone(timedelta(hours=7))


def _resolve_owner(ctx: RunContext[Deps]) -> str:
    return ctx.deps.user_id or str(ctx.deps.metadata.get("owner_key", "default"))


def _serialize_info(item: InfoItem, *, include_full_extracted: bool = False) -> dict[str, Any]:
    schema_cls = InfoItemDetailResponse if include_full_extracted else InfoItemResponse
    data = schema_cls.model_validate(item).model_dump(mode="json")
    data["created_at"] = item.created_at.astimezone(VN_TZ).isoformat(timespec="seconds")
    if item.updated_at is not None:
        data["updated_at"] = item.updated_at.astimezone(VN_TZ).isoformat(timespec="seconds")
    if not include_full_extracted and item.extracted_text:
        data["extracted_preview"] = item.extracted_text[:300]
    return data


def _find_staged_file(
    ctx: RunContext[Deps],
    storage_path: str | None,
    telegram_file_id: str | None,
    file_name: str | None,
) -> dict[str, Any] | None:
    staged: list[dict[str, Any]] = ctx.deps.metadata.get("staged_files") or []
    if not staged:
        return None
    for f in staged:
        if storage_path and f.get("storage_path") == storage_path:
            return f
        if telegram_file_id and f.get("telegram_file_id") == telegram_file_id:
            return f
        if file_name and f.get("file_name") == file_name:
            return f
    if len(staged) == 1:
        return staged[0]
    return None


async def save_info_item(
    ctx: RunContext[Deps],
    title: str,
    item_type: InfoItemType = "text",
    content: str | None = None,
    tags: list[str] | None = None,
    file_name: str | None = None,
    mime_type: str | None = None,
    file_size: int | None = None,
    storage_path: str | None = None,
    telegram_file_id: str | None = None,
) -> dict[str, Any]:
    """Lưu một thông tin cá nhân mới (ghi chú văn bản hoặc file/media đính kèm) vào cơ sở dữ liệu.

    Args:
        title: Tiêu đề ngắn gọn, dễ nhớ (VD: 'Mật khẩu Wifi nhà', 'Ảnh CCCD mặt trước', 'Báo cáo chi tiêu T11').
        item_type: Loại dữ liệu ('text', 'photo', 'video', 'audio', 'voice', 'pdf', 'excel', 'document').
        content: Nội dung ghi chú chi tiết (với 'text') hoặc mô tả/caption của file.
        tags: Danh sách thẻ phân loại (VD: ['cá nhân', 'giấy tờ'], ['tài chính', 'báo cáo']).
        file_name: Tên file gốc (nếu lưu file/media).
        mime_type: MIME type của file (nếu lưu file/media).
        file_size: Dung lượng file tính bằng bytes (nếu lưu file/media).
        storage_path: Đường dẫn lưu trữ local từ thông tin tệp đính kèm.
        telegram_file_id: Mã file_id của Telegram từ thông tin tệp đính kèm.
    """
    extracted_text: str | None = None
    has_file_hint = any([storage_path, telegram_file_id, file_name]) or item_type != "text"

    if has_file_hint:
        staged = _find_staged_file(ctx, storage_path, telegram_file_id, file_name)
        if staged is not None:
            file_name = file_name or staged.get("file_name")
            item_type = staged.get("item_type") or item_type
            mime_type = mime_type or staged.get("mime_type")
            file_size = file_size if file_size is not None else staged.get("file_size")
            storage_path = storage_path or staged.get("storage_path")
            telegram_file_id = telegram_file_id or staged.get("telegram_file_id")
            extracted_text = staged.get("extracted_text")

    async with get_db_context() as db:
        svc = InfoItemService(db)
        item = await svc.create(
            InfoItemCreate(
                title=title,
                content=content,
                item_type=item_type,
                tags=tags or [],
                owner_key=_resolve_owner(ctx),
                file_name=file_name,
                mime_type=mime_type,
                file_size=file_size,
                storage_path=storage_path,
                telegram_file_id=telegram_file_id,
                extracted_text=extracted_text,
            )
        )
        return _serialize_info(item)


async def search_info_items(
    ctx: RunContext[Deps],
    query: str | None = None,
    item_type: InfoItemType | None = None,
    tag: str | None = None,
    limit: int = 20,
) -> list[dict[str, Any]]:
    """Tìm kiếm hoặc liệt kê thông tin cá nhân, ghi chú và file đã lưu.

    Để `query=None` nếu muốn liệt kê các mục mới nhất. Tìm kiếm đối sánh trên tiêu đề,
    nội dung ghi chú, tên file, nội dung trích xuất bên trong PDF/Excel và tags.
    """
    async with get_db_context() as db:
        svc = InfoItemService(db)
        items = await svc.search(
            owner_key=_resolve_owner(ctx),
            query=query,
            item_type=item_type,
            tag=tag,
            limit=min(max(limit, 1), 50),
        )
        return [_serialize_info(i) for i in items]


async def get_info_item_detail(
    ctx: RunContext[Deps],
    item_id: str,
) -> dict[str, Any]:
    """Lấy toàn bộ chi tiết của một mục thông tin theo `item_id` (bao gồm `extracted_text` đầy đủ của PDF/Excel)."""
    async with get_db_context() as db:
        svc = InfoItemService(db)
        item = await svc.get_detail(UUID(item_id), _resolve_owner(ctx))
        return _serialize_info(item, include_full_extracted=True)


async def update_info_item(
    ctx: RunContext[Deps],
    item_id: str,
    title: str | None = None,
    content: str | None = None,
    tags: list[str] | None = None,
) -> dict[str, Any]:
    """Cập nhật tiêu đề, nội dung ghi chú/mô tả hoặc gắn lại danh sách `tags` cho một mục theo `item_id`."""
    update_fields: dict[str, Any] = {}
    if title is not None:
        update_fields["title"] = title
    if content is not None:
        update_fields["content"] = content
    if tags is not None:
        update_fields["tags"] = tags

    async with get_db_context() as db:
        svc = InfoItemService(db)
        item = await svc.update(UUID(item_id), _resolve_owner(ctx), InfoItemUpdate(**update_fields))
        return _serialize_info(item)


async def delete_info_item(
    ctx: RunContext[Deps],
    item_id: str,
) -> dict[str, str]:
    """Xóa vĩnh viễn một mục thông tin và tệp đính kèm theo `item_id` (chỉ gọi khi người dùng đã xác nhận xóa)."""
    async with get_db_context() as db:
        svc = InfoItemService(db)
        await svc.delete(UUID(item_id), _resolve_owner(ctx))
        return {"deleted_id": item_id, "status": "deleted"}


async def send_info_item_to_telegram(
    ctx: RunContext[Deps],
    item_id: str,
    caption: str | None = None,
) -> dict[str, Any]:
    """Gửi lại file/media (ảnh, video, âm thanh, voice, PDF, Excel, tài liệu) của mục `item_id` về Telegram cho người dùng."""
    # Lazy import để tránh circular import với channel router
    from app.services.channels.telegram import TelegramAdapter

    owner_key = _resolve_owner(ctx)
    bot_id_raw = ctx.deps.metadata.get("bot_id")
    chat_id = ctx.deps.metadata.get("chat_id")

    async with get_db_context() as db:
        svc = InfoItemService(db)
        item = await svc.get_detail(UUID(item_id), owner_key)

        if item.item_type == "text" and not item.storage_path and not item.telegram_file_id:
            return {
                "sent": False,
                "reason": "Mục này là ghi chú văn bản thuần, không có tệp đính kèm để gửi file.",
                "content": item.content,
            }

        target_bot = None
        target_chat_id: str | None = str(chat_id) if chat_id else None

        if bot_id_raw and target_chat_id:
            target_bot = await channel_bot_repo.get_by_id(db, UUID(str(bot_id_raw)))
        elif ctx.deps.user_id:
            try:
                sessions = await channel_session_repo.get_sessions_for_user(
                    db, UUID(ctx.deps.user_id), limit=1
                )
                if sessions:
                    target_chat_id = sessions[0].platform_chat_id
                    target_bot = await channel_bot_repo.get_by_id(db, sessions[0].bot_id)
            except ValueError:
                pass

        if not target_bot or not target_bot.is_active or not target_chat_id:
            return {
                "sent": False,
                "reason": "Không xác định được phiên chat Telegram đang hoạt động để gửi file.",
            }

        token = decrypt_token(target_bot.token_encrypted)
        full_path = (
            get_file_storage().get_full_path(item.storage_path) if item.storage_path else None
        )
        effective_caption = caption or item.title

        adapter = TelegramAdapter()
        await adapter.send_media(
            bot_token=token,
            chat_id=target_chat_id,
            item_type=item.item_type,
            telegram_file_id=item.telegram_file_id,
            file_path=full_path,
            file_name=item.file_name,
            caption=effective_caption,
        )

        return {
            "sent": True,
            "id": str(item.id),
            "title": item.title,
            "file_name": item.file_name,
            "item_type": item.item_type,
        }
