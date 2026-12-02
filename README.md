# my_multi_agent

Trợ lý AI cá nhân đa tác tử (Multi-Agent) hỗ trợ quản lý công việc (`planner` + nhắc việc đúng giờ bằng **Procrastinate**), lưu trữ thông tin & tài liệu cá nhân (`vault`: text, ảnh, video, âm thanh, PDF, Excel) và tương tác trực tiếp qua **Telegram Bot** hoặc Web API.

## Công nghệ sử dụng

| Thành phần | Công nghệ |
|---|---|
| **Backend** | FastAPI + Pydantic v2 |
| **Database** | PostgreSQL (SQLAlchemy async + `asyncpg` / `psycopg3`) |
| **Background Queue** | Procrastinate (trên nền PostgreSQL, không cần Redis) |
| **AI Framework** | `pydantic_ai` (Google Gemini) + `subagents-pydantic-ai` |
| **Messaging** | Telegram Bot (`aiogram` v3 — hỗ trợ Polling & Webhook) |
| **Auth** | JWT + Refresh Token + API Key |

---

## Yêu cầu hệ thống (Prerequisites)

- **Python**: `>= 3.12`
- **uv**: Công cụ quản lý package & virtualenv ([hướng dẫn cài](https://docs.astral.sh/uv/getting-started/installation/))
- **Docker**: Docker Desktop / Docker Engine `24+` (để chạy PostgreSQL)

---

## Hướng dẫn khởi chạy từ đầu

### Bước 1: Tạo file cấu hình `backend/.env`

Sao chép từ file mẫu và điền các biến quan trọng:

```bash
cp backend/.env.example backend/.env
```

Mở `backend/.env` và kiểm tra / cập nhật các giá trị sau:

```dotenv
# PostgreSQL (khớp với docker-compose.dev.yml)
POSTGRES_HOST=localhost
POSTGRES_PORT=5432
POSTGRES_USER=postgres
POSTGRES_PASSWORD=postgres
POSTGRES_DB=my_multi_agent

# Google Gemini API Key
GOOGLE_API_KEY=<YOUR_GOOGLE_API_KEY>

# Khóa mã hóa Fernet cho Telegram Bot token
# Tạo nhanh bằng lệnh:
# python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
CHANNEL_ENCRYPTION_KEY=<FERNET_KEY>

# Chạy worker nhắc việc nhúng trong FastAPI (true khi dev, false nếu tách worker riêng)
RUN_EMBEDDED_WORKER=true
```

> **Lưu ý:** Nếu bạn kết nối tới database PostgreSQL sẵn có ở ngoài Docker (ví dụ `POSTGRES_DB=postgres`), hãy chỉnh `POSTGRES_*` trong `backend/.env` cho khớp.

---

### Bước 2: Khởi động PostgreSQL bằng Docker

Chạy tại **thư mục gốc dự án**:

```bash
docker compose -f docker-compose.dev.yml up -d db
```

Kiểm tra container đã chạy ổn định:

```bash
docker compose -f docker-compose.dev.yml ps
```

---

### Bước 3: Cài đặt thư viện Python

Di chuyển vào thư mục `backend` và đồng bộ môi trường bằng `uv`:

```bash
cd backend
uv sync --dev
```

---

### Bước 4: Khởi tạo Database & Schema Procrastinate

Chạy migration của ứng dụng (`users`, `conversations`, `task_items`, `info_items`, `channel_bots`, ...):

```bash
uv run alembic upgrade head
```

Khởi tạo các bảng hàng đợi nội bộ của **Procrastinate** (`procrastinate_jobs`, `procrastinate_events`, ...) — chỉ cần chạy **1 lần đầu**:

```bash
uv run my_multi_agent cmd worker-init-schema
```

---

### Bước 5: Đăng ký Telegram Bot (nếu dùng Telegram)

Tạo bot qua `@BotFather` trên Telegram để lấy token, sau đó đăng ký vào hệ thống:

```bash
uv run my_multi_agent cmd channel-add-bot --platform telegram --name "CoordinatorBot" --token "<BOT_TOKEN>" --mode open
```

Kiểm tra danh sách bot đã đăng ký:

```bash
uv run my_multi_agent cmd channel-list-bots
```

---

### Bước 6: Khởi chạy Server

Chạy bằng CLI của dự án (tại thư mục `backend` — đã cấu hình sẵn `SelectorEventLoop` tương thích `psycopg3` trên Windows):

```bash
uv run my_multi_agent server run --port 8000
```

> **Lưu ý:**
> - Khi `RUN_EMBEDDED_WORKER=true`, worker nhắc việc (`reminders`) sẽ chạy cùng tiến trình FastAPI.
> - Nếu đặt `RUN_EMBEDDED_WORKER=false` (khuyến nghị khi deploy production), chạy thêm worker ở một terminal riêng:
>   ```bash
>   cd backend
>   uv run my_multi_agent cmd worker-run -q reminders
>   ```
> - Nếu chạy trực tiếp bằng `uvicorn` trên Windows (không dùng `--reload`), cần truyền thêm `--loop`:
>   ```bash
>   uv run uvicorn app.main:app --port 8000 --loop app.core.event_loop:selector_loop_factory
>   ```

Sau khi server khởi động:
- **API:** <http://localhost:8000>
- **Swagger Docs:** <http://localhost:8000/docs>
- **ReDoc:** <http://localhost:8000/redoc>

---

## Các lần chạy tiếp theo (Hằng ngày)

```bash
# 1. Bật PostgreSQL (tại thư mục gốc)
docker compose -f docker-compose.dev.yml up -d db

# 2. Chạy Backend + Worker (tại thư mục backend)
cd backend
uv run my_multi_agent server run --port 8000
```

---

## Lệnh phát triển & Kiểm thử

Chạy trong thư mục `backend` (thêm `--no-sync` nếu server đang chạy và khóa file `.exe` trên Windows):

```bash
# Chạy toàn bộ unit & integration tests
uv run pytest

# Kiểm tra & tự sửa lint / format với Ruff
uv run ruff check . --fix
uv run ruff format .

# Kiểm tra kiểu tĩnh với ty
uv run ty check

# Quản lý migration Alembic
uv run alembic revision --autogenerate -m "Mô tả thay đổi"
uv run alembic upgrade head
uv run alembic current
```

### Lệnh Docker khác (tại thư mục gốc)

| Lệnh | Mục đích |
|---|---|
| `docker compose -f docker-compose.dev.yml up -d db` | Chỉ chạy PostgreSQL cho dev local |
| `docker compose -f docker-compose.dev.yml up -d --build` | Chạy cả stack dev bằng Docker (hot-reload) |
| `docker compose -f docker-compose.yml up -d --build` | Chạy bản build giống production trên localhost |
| `docker compose -f docker-compose.prod.yml up -d --build` | Production (cần cấu hình `backend/.env` thật) |
| `docker compose -f docker-compose.dev.yml down` | Dừng các container Docker |

---

## Cấu trúc thư mục Backend

```text
backend/app/
├── main.py               # FastAPI app + lifespan (Telegram polling + Procrastinate)
├── api/
│   ├── deps.py           # Dependency Injection aliases
│   ├── exception_handlers.py
│   └── routes/v1/        # REST & WebSocket endpoints
├── core/
│   ├── config.py         # pydantic-settings (đọc backend/.env)
│   ├── event_loop.py     # SelectorEventLoop factory cho Windows + psycopg3
│   ├── security.py       # JWT, bcrypt, API key
│   └── exceptions.py
├── db/
│   ├── base.py           # DeclarativeBase + TimestampMixin
│   ├── session.py        # AsyncSession & worker DB context
│   └── models/           # SQLAlchemy models (TaskItem, InfoItem, ChannelBot, ...)
├── schemas/              # Pydantic v2 schemas (*Create / *Update / *Response)
├── repositories/         # Data access layer (chỉ dùng db.flush())
├── services/             # Business logic + Telegram adapter/router
├── agents/               # PydanticAI Coordinator + tools (planner_tools, vault_tools)
├── worker/               # Procrastinate app & reminder tasks
└── commands/             # Click CLI commands (auto-discovered bởi `my_multi_agent cmd`)
```
