"""CLI commands khởi tạo bảng và chạy Procrastinate worker độc lập."""

import asyncio
import sys

import click

from app.commands import command, info, success
from app.worker.procrastinate_app import procrastinate_app


def _setup_windows_loop() -> None:
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())


@command("worker-init-schema", help="Tạo các bảng của Procrastinate trong PostgreSQL")
def worker_init_schema() -> None:
    _setup_windows_loop()

    async def _run() -> None:
        async with procrastinate_app.open_async():
            await procrastinate_app.schema_manager.apply_schema_async()
        success("Đã khởi tạo schema cho Procrastinate thành công!")

    asyncio.run(_run())


@command("worker-run", help="Chạy tiến trình Procrastinate worker độc lập")
@click.option("--queues", "-q", default="reminders", help="Danh sách queue, cách nhau bởi dấu phẩy")
@click.option("--concurrency", "-c", default=5, type=int, help="Số lượng job xử lý đồng thời")
def worker_run(queues: str, concurrency: int) -> None:
    _setup_windows_loop()
    queue_list = [q.strip() for q in queues.split(",") if q.strip()]

    async def _run() -> None:
        info(
            f"Đang chạy Procrastinate worker cho queues={queue_list} (concurrency={concurrency})..."
        )
        async with procrastinate_app.open_async():
            await procrastinate_app.run_worker_async(
                queues=queue_list,
                concurrency=concurrency,
            )

    asyncio.run(_run())
