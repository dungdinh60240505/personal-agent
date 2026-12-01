"""Service xử lý nghiệp vụ quản lý thông tin & tài liệu cá nhân (InfoItem)."""

import csv
import io
import logging
from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError
from app.db.models.info_item import InfoItem
from app.repositories.info_item import InfoItemRepository
from app.schemas.info_item import InfoItemCreate, InfoItemType, InfoItemUpdate
from app.services.file_storage import get_file_storage

logger = logging.getLogger(__name__)

MAX_EXTRACTED_CHARS = 50_000
MAX_EXCEL_ROWS_PER_SHEET = 500

_TEXT_EXTENSIONS = {"txt", "md", "json", "yaml", "yml", "xml", "log", "py", "js", "ts", "html"}
_EXCEL_EXTENSIONS = {"xlsx", "xlsm", "xls", "csv"}


def _normalize_tags(tags: list[str] | None) -> list[str]:
    if not tags:
        return []
    seen: set[str] = set()
    result: list[str] = []
    for raw in tags:
        cleaned = raw.strip().lower()
        if cleaned and cleaned not in seen:
            seen.add(cleaned)
            result.append(cleaned)
    return result


def classify_info_file(
    mime_type: str | None,
    filename: str | None,
    media_hint: str | None = None,
) -> InfoItemType:
    """Phân loại `item_type` dựa trên gợi ý từ Telegram, phần mở rộng và MIME type."""
    if media_hint in ("photo", "video", "audio", "voice"):
        return media_hint  # type: ignore[return-value]

    fname = (filename or "").lower()
    ext = fname.rsplit(".", 1)[-1] if "." in fname else ""
    mtype = (mime_type or "").lower()

    if ext == "pdf" or mtype == "application/pdf":
        return "pdf"
    if ext in _EXCEL_EXTENSIONS or any(
        k in mtype for k in ("spreadsheetml", "ms-excel", "text/csv", "application/csv")
    ):
        return "excel"
    if mtype.startswith("image/") or ext in {"jpg", "jpeg", "png", "webp", "gif"}:
        return "photo"
    if mtype.startswith("video/") or ext in {"mp4", "mov", "mkv", "avi", "webm"}:
        return "video"
    if mtype.startswith("audio/") or ext in {"mp3", "m4a", "wav", "flac"}:
        return "audio"
    if ext == "ogg" and "ogg" in mtype:
        return "voice"
    return "document"


def extract_file_text(
    data: bytes,
    item_type: str,
    filename: str = "",
    mime_type: str = "",
) -> str | None:
    """Trích xuất nội dung chữ từ file PDF, Excel (.xlsx/.csv) hoặc file văn bản."""
    if not data:
        return None

    fname = filename.lower()
    ext = fname.rsplit(".", 1)[-1] if "." in fname else ""
    mtype = mime_type.lower()

    text: str | None = None
    if item_type == "pdf":
        text = _extract_pdf(data)
    elif item_type == "excel":
        text = _extract_csv(data) if ext == "csv" or "csv" in mtype else _extract_xlsx(data)
    elif ext in _TEXT_EXTENSIONS or mtype.startswith("text/") or mtype == "application/json":
        text = _decode_bytes(data)

    if not text:
        return None
    text = text.strip()
    if not text:
        return None
    if len(text) > MAX_EXTRACTED_CHARS:
        return text[:MAX_EXTRACTED_CHARS] + "\n...[Đã cắt bớt nội dung dài]"
    return text


def _decode_bytes(data: bytes) -> str | None:
    for enc in ("utf-8-sig", "utf-8", "cp1258", "latin-1"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return None


def _extract_pdf(data: bytes) -> str | None:
    try:
        import pymupdf

        doc: Any = pymupdf.open(stream=data, filetype="pdf")
        pages: list[str] = []
        try:
            for idx, page in enumerate(doc):
                page_text = page.get_text("text").strip()
                if page_text:
                    pages.append(f"[Trang {idx + 1}]\n{page_text}")
        finally:
            doc.close()
        return "\n\n".join(pages) if pages else None
    except Exception as exc:
        logger.warning("Không thể trích xuất text từ PDF: %s", exc)
        return None


def _extract_csv(data: bytes) -> str | None:
    decoded = _decode_bytes(data)
    if not decoded:
        return None
    try:
        reader = csv.reader(io.StringIO(decoded))
        lines: list[str] = []
        for idx, row in enumerate(reader):
            if idx >= MAX_EXCEL_ROWS_PER_SHEET:
                lines.append(f"...[Còn tiếp, chỉ hiển thị {MAX_EXCEL_ROWS_PER_SHEET} dòng đầu]")
                break
            if any(cell.strip() for cell in row):
                lines.append(" | ".join(cell.strip() for cell in row))
        return "\n".join(lines) if lines else None
    except Exception as exc:
        logger.warning("Không thể đọc file CSV: %s", exc)
        return decoded


def _extract_xlsx(data: bytes) -> str | None:
    try:
        import openpyxl

        wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        sections: list[str] = []
        try:
            for sheet in wb.worksheets:
                rows_text: list[str] = []
                for idx, row in enumerate(sheet.iter_rows(values_only=True)):
                    if idx >= MAX_EXCEL_ROWS_PER_SHEET:
                        rows_text.append(
                            f"...[Còn tiếp, chỉ hiển thị {MAX_EXCEL_ROWS_PER_SHEET} dòng đầu]"
                        )
                        break
                    cells = ["" if v is None else str(v).strip() for v in row]
                    if any(cells):
                        rows_text.append(" | ".join(cells))
                if rows_text:
                    sections.append(f"[Sheet: {sheet.title}]\n" + "\n".join(rows_text))
        finally:
            wb.close()
        return "\n\n".join(sections) if sections else None
    except Exception as exc:
        logger.warning("Không thể trích xuất nội dung Excel: %s", exc)
        return None


class InfoItemService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self.repo = InfoItemRepository()

    async def create(self, data: InfoItemCreate) -> InfoItem:
        payload = data.model_dump()
        payload["tags"] = _normalize_tags(data.tags)
        return await self.repo.create(self.db, **payload)

    async def search(
        self,
        owner_key: str,
        query: str | None = None,
        item_type: str | None = None,
        tag: str | None = None,
        limit: int = 30,
    ) -> list[InfoItem]:
        clean_tag = tag.strip().lower() if tag else None
        return await self.repo.search_by_owner(
            self.db,
            owner_key=owner_key,
            query=query,
            item_type=item_type,
            tag=clean_tag,
            limit=limit,
        )

    async def get_detail(self, item_id: UUID, owner_key: str) -> InfoItem:
        item = await self.repo.get_by_id(self.db, item_id, owner_key)
        if not item:
            raise NotFoundError(
                message="Không tìm thấy mục thông tin cá nhân",
                details={"id": str(item_id)},
            )
        return item

    async def update(self, item_id: UUID, owner_key: str, data: InfoItemUpdate) -> InfoItem:
        item = await self.repo.get_by_id(self.db, item_id, owner_key)
        if not item:
            raise NotFoundError(
                message="Không tìm thấy mục thông tin cá nhân",
                details={"id": str(item_id)},
            )
        changes = data.model_dump(exclude_unset=True)
        if "tags" in changes and changes["tags"] is not None:
            changes["tags"] = _normalize_tags(changes["tags"])
        return await self.repo.update(self.db, item, changes)

    async def delete(self, item_id: UUID, owner_key: str) -> None:
        item = await self.repo.get_by_id(self.db, item_id, owner_key)
        if not item:
            raise NotFoundError(
                message="Không tìm thấy mục thông tin cá nhân",
                details={"id": str(item_id)},
            )
        storage_path = item.storage_path
        await self.repo.delete(self.db, item)
        if storage_path:
            try:
                await get_file_storage().delete(storage_path)
            except Exception as exc:
                logger.warning("Không thể xóa file vật lý %s: %s", storage_path, exc)
