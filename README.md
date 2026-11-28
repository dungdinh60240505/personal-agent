# my_multi_agent

A FastAPI project

> Generated with [Full-Stack AI Agent Template](https://github.com/vstorm-co/full-stack-ai-agent-template).

---

## Stack

| Component | Technology |
|-----------|-----------|
| **Backend** | FastAPI + Pydantic v2 |
| **Database** | PostgreSQL (async via asyncpg) |
| **Auth** | JWT + refresh tokens + API keys |
| **AI Framework** | pydantic_ai (google) |

---

## Prerequisites

| Tool | Version | Install |
|---|---|---|
| **Docker** | Desktop / Engine 24+ | <https://docs.docker.com/get-docker/> |
| **Make** | GNU Make 3.81+ (preinstalled on macOS/Linux) | Windows: install via [chocolatey](https://chocolatey.org/) `choco install make` or use WSL2 |
| **uv** | latest | `curl -LsSf https://astral.sh/uv/install.sh \| sh` |

> **Windows users:** the Makefile and shell helpers assume bash. Use **WSL2** or **Git Bash** for the smoothest experience. The Docker workflow below works identically on macOS, Linux, and WSL2.

---

## Quick Start (Local Dev)

### First time (Windows CMD + venv + pip)

1. Khởi chạy PostgreSQL bằng Docker (tại thư mục gốc dự án):

```cmd
docker compose -f docker-compose.dev.yml up -d db
```

2. Tạo môi trường ảo, cài thư viện bằng `pip` và chạy migration:

```cmd
cd backend
python -m venv .venv
.venv\Scripts\activate.bat
pip install -e .
alembic upgrade head
```

3. Đăng ký Telegram bot (nếu chưa đăng ký) và chạy FastAPI:

```cmd
my_multi_agent cmd channel-add-bot --platform telegram --name "CoordinatorBot" --token "<BOT_TOKEN>" --mode open
uvicorn app.main:app --port 8000
```

**Then access:**

- API: <http://localhost:8000>
- Docs: <http://localhost:8000/docs>
- Admin: <http://localhost:8000/admin>

### Subsequent runs (CMD)

```cmd
docker compose -f docker-compose.dev.yml up -d db
cd backend
.venv\Scripts\activate.bat
uvicorn app.main:app --port 8000
```

### Day-to-day commands (CMD)

```cmd
docker compose -f docker-compose.dev.yml up -d db   :: Khởi động PostgreSQL
docker compose -f docker-compose.dev.yml down       :: Dừng các container Docker
docker compose -f docker-compose.dev.yml logs -f db :: Xem log PostgreSQL
alembic upgrade head                                :: Chạy migration mới nhất
my_multi_agent cmd channel-list-bots                :: Xem danh sách bot đã đăng ký
uvicorn app.main:app --port 8000                    :: Chạy FastAPI (bỏ --reload để tránh ngắt Telegram polling)
```

---

## Environments

| Lệnh / Compose file | Mục đích |
|---|---|
| `docker compose -f docker-compose.dev.yml up -d db` | Khởi chạy PostgreSQL cho dev local (chạy backend qua `.venv`). |
| `docker compose -f docker-compose.dev.yml up -d --build` | Chạy cả stack bằng Docker dev (hot-reload). |
| `docker compose -f docker-compose.yml up -d --build` | Chạy bản build giống production trên localhost. |
| `docker compose -f docker-compose.prod.yml up -d --build` | Production (cần cấu hình `backend/.env` thật và Nginx dùng `nginx/nginx.conf`). |

---

## Project Structure

```
backend/app/
├── main.py               # FastAPI app + lifespan
├── api/
│   ├── deps.py           # Annotated DI aliases (DBSession, CurrentUser, *Svc)
│   ├── exception_handlers.py
│   └── routes/v1/        # HTTP endpoints — call services, never repos
├── core/
│   ├── config.py         # pydantic-settings (reads .env)
│   ├── security.py       # JWT, bcrypt, API key verification
│   ├── exceptions.py     # AppException → NotFound / Auth / etc.
│   └── middleware.py
├── db/
│   ├── base.py           # DeclarativeBase + TimestampMixin
│   └── models/           # SQLAlchemy models (Mapped[] type hints)
├── schemas/              # Pydantic v2: *Create / *Update / *Read / *List
├── repositories/         # Data access — db.flush() never commit
├── services/             # Business logic — raises domain exceptions
├── agents/               # AI agent wrappers + tools
└── commands/             # Click CLI commands (auto-discovered by `my_multi_agent cmd …`)
```

---

## CLI

The generated project ships a Click CLI exposed as `my_multi_agent` (after `make install`):

```bash
my_multi_agent server run --reload          # dev server
my_multi_agent db upgrade                   # apply migrations
my_multi_agent db migrate -m "message"      # create new migration
my_multi_agent user create-admin            # interactive admin creation
```

Run `make help` for a categorized list, or `my_multi_agent --help` for full CLI docs.

---

## Configuration

All backend config lives in `backend/.env` (committed for dev defaults). Key variables:

```bash
POSTGRES_HOST=localhost
POSTGRES_PORT=5432
POSTGRES_USER=postgres
POSTGRES_PASSWORD=postgres
POSTGRES_DB=my_multi_agent
GOOGLE_API_KEY=…
```

See `backend/.env.example` for the full list with comments.

For production, **never** commit secrets — `backend/.env` is gitignored. Fill it with real values on the server (or inject them via your platform's secret manager: Doppler, AWS Secrets Manager, GitHub Actions secrets, etc.). The same `backend/.env` is used for dev and prod — there is no separate `.env.prod`.

---

## Development

| Command | What it does |
|---|---|
| `make test` | Run pytest |
| `make lint` | Run ruff check + format check + ty |
| `make format` | Auto-format with ruff |
| `make db-migrate` | Generate a new migration from model changes (interactive) |
| `make db-upgrade` | Apply pending migrations |
| `make db-downgrade` | Roll back one migration |
| `make db-current` | Show current head |
| `make create-admin` | Interactive admin creation |
| `make user-list` | List all users |

---

---

## Deployment

### Frontend → Vercel

```bash
cd frontend && npx vercel --prod
```

Set in the Vercel dashboard:

- `BACKEND_URL` = `https://api.your-domain.com` (server-side only)
- `NEXT_PUBLIC_API_URL` = `https://api.your-domain.com`
- `NEXT_PUBLIC_WS_URL` = `wss://api.your-domain.com`
- `NEXT_PUBLIC_SITE_URL` = `https://your-domain.com`

`NEXT_PUBLIC_*` values are inlined into the browser bundle at build time, so
changing one needs a redeploy, and each must be an address the **browser** can
reach.

### Backend → your server

```bash
# 1. SSH to the box, clone the repo
# 2. cp backend/.env.example backend/.env, fill in real secrets
# 3. Configure nginx using nginx/nginx.conf as reference
# 4. Bring up the stack:
make prod

# Day-to-day:
make prod-logs
make prod-down
```

Migrations run automatically on `make prod`. For a fresh deploy on a new host, the same `make prod` is the bootstrap command.

---

## Guides

| Guide | What |
|-------|-------|
| `docs/howto/add-api-endpoint.md` | Add a new REST endpoint |
| `docs/howto/add-agent-tool.md` | Create an agent tool |
| `docs/howto/customize-agent-prompt.md` | Tune system prompts |

---

*Generated with [Full-Stack AI Agent Template](https://github.com/vstorm-co/full-stack-ai-agent-template) v0.2.24.*
"# personal-agent" 
