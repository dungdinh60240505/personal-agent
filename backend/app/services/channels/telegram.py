"""Telegram channel adapter using aiogram v3."""

import asyncio
import contextlib
import hmac
import io
import logging
from pathlib import Path
from typing import Any

from aiogram import Bot, Dispatcher, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramBadRequest
from aiogram.types import FSInputFile
from aiogram.types import Message as AiogramMessage

from app.db.session import get_db_context
from app.services.channels.base import (
    ChannelAdapter,
    IncomingAttachment,
    IncomingMessage,
    OutgoingMessage,
)
from app.services.channels.router import ChannelMessageRouter

logger = logging.getLogger(__name__)

_telegram_router = Router()


def _extract_attachments_from_dict(msg_data: dict[str, Any]) -> list[IncomingAttachment]:
    """Extract supported media/file attachments from raw Telegram webhook dict."""
    attachments: list[IncomingAttachment] = []

    photos = msg_data.get("photo")
    if isinstance(photos, list) and photos:
        best = photos[-1]
        uid = best.get("file_unique_id", "img")
        attachments.append(
            IncomingAttachment(
                file_id=best["file_id"],
                media_type="photo",
                file_name=f"photo_{uid}.jpg",
                mime_type="image/jpeg",
                file_size=int(best.get("file_size") or 0),
            )
        )

    video = msg_data.get("video")
    if isinstance(video, dict) and video.get("file_id"):
        uid = video.get("file_unique_id", "vid")
        attachments.append(
            IncomingAttachment(
                file_id=video["file_id"],
                media_type="video",
                file_name=video.get("file_name") or f"video_{uid}.mp4",
                mime_type=video.get("mime_type") or "video/mp4",
                file_size=int(video.get("file_size") or 0),
            )
        )

    audio = msg_data.get("audio")
    if isinstance(audio, dict) and audio.get("file_id"):
        uid = audio.get("file_unique_id", "aud")
        attachments.append(
            IncomingAttachment(
                file_id=audio["file_id"],
                media_type="audio",
                file_name=audio.get("file_name") or f"audio_{uid}.mp3",
                mime_type=audio.get("mime_type") or "audio/mpeg",
                file_size=int(audio.get("file_size") or 0),
            )
        )

    voice = msg_data.get("voice")
    if isinstance(voice, dict) and voice.get("file_id"):
        uid = voice.get("file_unique_id", "voice")
        attachments.append(
            IncomingAttachment(
                file_id=voice["file_id"],
                media_type="voice",
                file_name=f"voice_{uid}.ogg",
                mime_type=voice.get("mime_type") or "audio/ogg",
                file_size=int(voice.get("file_size") or 0),
            )
        )

    doc = msg_data.get("document")
    if isinstance(doc, dict) and doc.get("file_id"):
        uid = doc.get("file_unique_id", "doc")
        attachments.append(
            IncomingAttachment(
                file_id=doc["file_id"],
                media_type="document",
                file_name=doc.get("file_name") or f"document_{uid}",
                mime_type=doc.get("mime_type") or "application/octet-stream",
                file_size=int(doc.get("file_size") or 0),
            )
        )

    return attachments


def _extract_attachments_from_aiogram(message: AiogramMessage) -> list[IncomingAttachment]:
    """Extract supported media/file attachments from an aiogram Message object."""
    attachments: list[IncomingAttachment] = []

    if message.photo:
        best = message.photo[-1]
        attachments.append(
            IncomingAttachment(
                file_id=best.file_id,
                media_type="photo",
                file_name=f"photo_{best.file_unique_id}.jpg",
                mime_type="image/jpeg",
                file_size=best.file_size or 0,
            )
        )

    if message.video:
        v = message.video
        attachments.append(
            IncomingAttachment(
                file_id=v.file_id,
                media_type="video",
                file_name=v.file_name or f"video_{v.file_unique_id}.mp4",
                mime_type=v.mime_type or "video/mp4",
                file_size=v.file_size or 0,
            )
        )

    if message.audio:
        a = message.audio
        attachments.append(
            IncomingAttachment(
                file_id=a.file_id,
                media_type="audio",
                file_name=a.file_name or f"audio_{a.file_unique_id}.mp3",
                mime_type=a.mime_type or "audio/mpeg",
                file_size=a.file_size or 0,
            )
        )

    if message.voice:
        vo = message.voice
        attachments.append(
            IncomingAttachment(
                file_id=vo.file_id,
                media_type="voice",
                file_name=f"voice_{vo.file_unique_id}.ogg",
                mime_type=vo.mime_type or "audio/ogg",
                file_size=vo.file_size or 0,
            )
        )

    if message.document:
        d = message.document
        attachments.append(
            IncomingAttachment(
                file_id=d.file_id,
                media_type="document",
                file_name=d.file_name or f"document_{d.file_unique_id}",
                mime_type=d.mime_type or "application/octet-stream",
                file_size=d.file_size or 0,
            )
        )

    return attachments


class TelegramAdapter(ChannelAdapter):
    """Concrete Telegram adapter using aiogram v3."""

    platform: str = "telegram"

    def __init__(self) -> None:
        self._polling_tasks: dict[str, asyncio.Task[None]] = {}

    async def send_message(self, bot_token: str, msg: OutgoingMessage) -> None:
        """Send a reply back to Telegram.

        Tries Markdown parse mode first; falls back to plain text if
        Telegram rejects the formatting (common with LLM-generated markdown).
        """
        bot = Bot(
            token=bot_token,
            default=DefaultBotProperties(parse_mode=ParseMode.MARKDOWN),
        )
        reply_to = int(msg.reply_to_message_id) if msg.reply_to_message_id else None
        try:
            try:
                await bot.send_message(
                    chat_id=msg.platform_chat_id,
                    text=msg.text,
                    parse_mode=msg.parse_mode,  # type: ignore[arg-type]
                    reply_to_message_id=reply_to,
                )
            except TelegramBadRequest:
                # Markdown parsing failed — send as plain text
                await bot.send_message(
                    chat_id=msg.platform_chat_id,
                    text=msg.text,
                    parse_mode=None,
                    reply_to_message_id=reply_to,
                )
        finally:
            await bot.session.close()

    async def download_file(self, bot_token: str, telegram_file_id: str) -> bytes:
        """Download file bytes from Telegram using file_id (up to 20MB Bot API limit)."""
        bot = Bot(token=bot_token)
        try:
            buf = io.BytesIO()
            await bot.download(telegram_file_id, destination=buf)
            return buf.getvalue()
        finally:
            await bot.session.close()

    async def send_media(
        self,
        bot_token: str,
        *,
        chat_id: str,
        item_type: str,
        telegram_file_id: str | None = None,
        file_path: Path | None = None,
        file_name: str | None = None,
        caption: str | None = None,
    ) -> None:
        """Send a stored media/document item back to a Telegram chat."""
        bot = Bot(token=bot_token)
        try:
            sources: list[Any] = []
            if telegram_file_id:
                sources.append(telegram_file_id)
            if file_path is not None and file_path.exists():
                sources.append(FSInputFile(path=file_path, filename=file_name))

            if not sources:
                raise FileNotFoundError("Không tìm thấy dữ liệu file để gửi lại qua Telegram.")

            last_err: Exception | None = None
            for src in sources:
                try:
                    await self._dispatch_media(bot, chat_id, item_type, src, caption)
                    return
                except TelegramBadRequest as exc:
                    last_err = exc
                    logger.warning(
                        "Gửi media nguồn %r thất bại, thử nguồn dự phòng: %s", type(src), exc
                    )
            if last_err is not None:
                raise last_err
        finally:
            await bot.session.close()

    @staticmethod
    async def _dispatch_media(
        bot: Bot,
        chat_id: str,
        item_type: str,
        media_source: Any,
        caption: str | None,
    ) -> None:
        if item_type == "photo":
            await bot.send_photo(chat_id=chat_id, photo=media_source, caption=caption)
        elif item_type == "video":
            await bot.send_video(chat_id=chat_id, video=media_source, caption=caption)
        elif item_type == "audio":
            await bot.send_audio(chat_id=chat_id, audio=media_source, caption=caption)
        elif item_type == "voice":
            await bot.send_voice(chat_id=chat_id, voice=media_source, caption=caption)
        else:
            await bot.send_document(chat_id=chat_id, document=media_source, caption=caption)

    async def start_polling(self, bot_id: str, bot_token: str) -> None:
        """Start a supervised polling loop for this bot."""
        if bot_id in self._polling_tasks and not self._polling_tasks[bot_id].done():
            logger.info("Polling already running for bot %s", bot_id)
            return

        task = asyncio.create_task(
            self._polling_supervisor(bot_id, bot_token),
            name=f"telegram_polling_{bot_id}",
        )
        self._polling_tasks[bot_id] = task
        logger.info("Started Telegram polling for bot %s", bot_id)

    async def stop_polling(self, bot_id: str) -> None:
        """Cancel the polling task for this bot."""
        task = self._polling_tasks.pop(bot_id, None)
        if task and not task.done():
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task
        logger.info("Stopped Telegram polling for bot %s", bot_id)

    async def _polling_supervisor(self, bot_id: str, bot_token: str) -> None:
        """Supervised loop: restart polling on crash, stop on CancelledError."""
        while True:
            try:
                await self._run_polling_once(bot_id, bot_token)
            except asyncio.CancelledError:
                break
            except Exception:
                logger.exception("Telegram polling crashed for bot %s, restarting in 5s", bot_id)
                await asyncio.sleep(5)

    async def _run_polling_once(self, bot_id: str, bot_token: str) -> None:
        """Run one polling session using aiogram Dispatcher."""
        bot = Bot(
            token=bot_token,
            default=DefaultBotProperties(parse_mode=ParseMode.MARKDOWN),
        )
        dp = Dispatcher()

        @dp.message()
        async def on_message(message: AiogramMessage) -> None:
            await self._handle_update(message, bot_id)

        try:
            await dp.start_polling(bot, handle_signals=False)
        finally:
            await bot.session.close()

    async def register_webhook(self, bot_token: str, url: str, secret: str | None) -> bool:
        """Register a webhook URL with Telegram."""
        bot = Bot(token=bot_token)
        try:
            await bot.set_webhook(url=url, secret_token=secret)
            return True
        except Exception:
            logger.exception("Failed to register Telegram webhook")
            return False
        finally:
            await bot.session.close()

    async def delete_webhook(self, bot_token: str) -> bool:
        """Remove the webhook from Telegram."""
        bot = Bot(token=bot_token)
        try:
            await bot.delete_webhook()
            return True
        except Exception:
            logger.exception("Failed to delete Telegram webhook")
            return False
        finally:
            await bot.session.close()

    def verify_webhook_signature(
        self, headers: dict[str, str], secret: str, body: str | None = None
    ) -> bool:
        """Verify that the request came from Telegram via the secret token header."""
        received = headers.get("x-telegram-bot-api-secret-token", "")
        return hmac.compare_digest(received.encode(), secret.encode())

    def parse_incoming(self, raw_payload: dict[str, Any], bot_id: str) -> IncomingMessage | None:
        """Parse a Telegram update payload into IncomingMessage (text + media/files)."""
        msg_data: dict[str, Any] | None = raw_payload.get("message") or raw_payload.get(
            "edited_message"
        )

        if not msg_data:
            return None

        attachments = _extract_attachments_from_dict(msg_data)
        text: str = msg_data.get("text") or msg_data.get("caption") or ""
        if not text and not attachments:
            return None

        chat = msg_data.get("chat", {})
        from_user = msg_data.get("from", {})

        chat_type: str = chat.get("type", "private")
        platform_chat_id: str = str(chat.get("id", ""))
        platform_user_id: str = str(from_user.get("id", ""))

        username: str | None = from_user.get("username")
        first_name: str = from_user.get("first_name", "")
        last_name: str = from_user.get("last_name", "")
        display_name: str = f"{first_name} {last_name}".strip() or username or platform_user_id

        message_id: str | None = str(msg_data["message_id"]) if "message_id" in msg_data else None

        return IncomingMessage(
            platform="telegram",
            bot_id=bot_id,
            platform_user_id=platform_user_id,
            platform_chat_id=platform_chat_id,
            chat_type=chat_type,
            text=text,
            raw=raw_payload,
            platform_username=username,
            platform_display_name=display_name,
            message_id=message_id,
            attachments=attachments,
        )

    async def _handle_update(self, message: AiogramMessage, bot_id: str) -> None:
        """Handle an incoming aiogram Message inside the polling loop."""
        attachments = _extract_attachments_from_aiogram(message)
        text = message.text or message.caption or ""
        if not text and not attachments:
            return

        chat = message.chat
        from_user = message.from_user

        if from_user is None:
            return

        chat_type: str = chat.type.value if hasattr(chat.type, "value") else str(chat.type)

        incoming = IncomingMessage(
            platform="telegram",
            bot_id=bot_id,
            platform_user_id=str(from_user.id),
            platform_chat_id=str(chat.id),
            chat_type=chat_type,
            text=text,
            raw={},
            platform_username=from_user.username,
            platform_display_name=from_user.full_name,
            message_id=str(message.message_id),
            attachments=attachments,
        )

        router = ChannelMessageRouter()

        async with get_db_context() as db:
            await router.route(incoming, db)
