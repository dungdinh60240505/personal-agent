"""Khởi tạo ứng dụng hàng đợi Procrastinate."""

import procrastinate

from app.core.config import settings

procrastinate_app = procrastinate.App(
    connector=procrastinate.PsycopgConnector(
        conninfo=settings.PROCRASTINATE_DB_URL,
    ),
    import_paths=["app.worker.tasks.reminders"],
)
