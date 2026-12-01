"""Worker task xử lý gửi thông báo nhắc việc."""

import logging
from datetime import UTC, datetime, timedelta, timezone
from uuid import UUID

import procrastinate

from app.core.channel_crypto import decrypt_token
from app.db.session import get_worker_db_context
from app.repositories import channel_bot_repo, channel_session_repo
from app.repositories.task_item import TaskItemRepository
from app.worker.procrastinate_app import procrastinate_app

logger = logging.getLogger(__name__)
VN_TZ = timezone(timedelta(hours=7))


def _format_reminder_message(
    title: str, description: str | None, due_at: datetime | None, priority: str
) -> str:
    lines = [
        "⏰ *NHẮC VIỆC*",
        f"📌 *{title}*",
        f"⚡ Ưu tiên: `{priority}`",
    ]
    if due_at:
        due_vn = due_at.astimezone(VN_TZ).strftime("%H:%M %d/%m/%Y")
        lines.append(f"🗓 Hạn hoàn thành: `{due_vn}`")
    if description:
        lines.append(f"📝 Chi tiết: {description}")
    return "\n".join(lines)


async def _deliver_to_telegram(db, item, text: str) -> bool:
    """Tìm bot + chat_id để gửi thông báo nhắc việc qua Telegram."""
    # Lazy import để tránh circular import với channel router -> agent_invocation -> research -> planner_tools -> task_item
    from app.services.channels.base import OutgoingMessage
    from app.services.channels.telegram import TelegramAdapter

    adapter = TelegramAdapter()

    # Trường hợp 1: Task được tạo trực tiếp từ cuộc trò chuyện Telegram
    if item.notify_bot_id and item.notify_chat_id:
        bot = await channel_bot_repo.get_by_id(db, item.notify_bot_id)
        if bot and bot.is_active:
            token = decrypt_token(bot.token_encrypted)
            await adapter.send_message(
                token, OutgoingMessage(platform_chat_id=item.notify_chat_id, text=text)
            )
            return True

    # Trường hợp 2: Task tạo trên Web UI bởi user đã /link tài khoản Telegram
    try:
        user_uuid = UUID(item.owner_key)
    except ValueError:
        return False

    sessions = await channel_session_repo.get_sessions_for_user(db, user_uuid, limit=1)
    if not sessions:
        return False

    target_session = sessions[0]
    bot = await channel_bot_repo.get_by_id(db, target_session.bot_id)
    if not bot or not bot.is_active:
        return False

    token = decrypt_token(bot.token_encrypted)
    await adapter.send_message(
        token, OutgoingMessage(platform_chat_id=target_session.platform_chat_id, text=text)
    )
    return True


@procrastinate_app.task(
    name="reminders.send_task_reminder",
    queue="reminders",
    retry=procrastinate.RetryStrategy(max_attempts=3, wait=10),
)
async def send_task_reminder(task_id: str) -> None:
    """Thực thi nhắc việc khi đến thời điểm `remind_at`."""
    repo = TaskItemRepository()

    async with get_worker_db_context() as db:
        item = await repo.get_by_id_internal(db, UUID(task_id))
        if not item:
            logger.info("Bỏ qua nhắc việc: task %s không còn tồn tại.", task_id)
            return

        if item.status in ("done", "cancelled"):
            logger.info("Bỏ qua nhắc việc: task %s đã ở trạng thái %s.", task_id, item.status)
            return

        if item.reminded_at is not None:
            logger.info("Bỏ qua nhắc việc: task %s đã được nhắc lúc %s.", task_id, item.reminded_at)
            return

        # Phòng trường hợp job cũ chạy sót sau khi người dùng đã dời lịch sang tương lai
        now = datetime.now(UTC)
        if item.remind_at and item.remind_at > now + timedelta(seconds=30):
            logger.info("Bỏ qua job cũ: task %s đã dời remind_at sang %s.", task_id, item.remind_at)
            return

        text = _format_reminder_message(item.title, item.description, item.due_at, item.priority)
        delivered = await _deliver_to_telegram(db, item, text)
        if delivered:
            logger.info("Đã gửi nhắc việc Telegram cho task %s (title=%r).", task_id, item.title)
        else:
            logger.warning(
                "Không tìm thấy kênh Telegram cho task %s (owner=%s). Ghi log nhắc việc.",
                task_id,
                item.owner_key,
            )

        await repo.update(
            db,
            item,
            {
                "reminded_at": now,
                "reminder_job_id": None,
            },
        )
