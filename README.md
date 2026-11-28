# Town Discovery Platform (TownPulse) — Development Guide

Monorepo foundation for the multi-town, bilingual (English / Telugu) hyperlocal discovery platform.  
See [docs/README.md](./docs/README.md) for the complete Phase 0 PRD, HLD/LLD, ERD, domain modules, API/security standards, ADRs, and roadmap.

---

## 1. Repository Structure

```text
/
├── .github/workflows/ci.yml    # GitHub Actions CI (backend, frontend, docker)
├── docker-compose.yml          # Local PostgreSQL/PostGIS, Redis, API, Web stack
├── .env.example                # Root Docker Compose environment template
├── docs/                       # Phase 0 product, architecture, standards & ADRs
├── backend/                    # Python FastAPI modular monolith (SQLAlchemy, Alembic, PostGIS, Redis)
│   ├── alembic/                # Async Alembic migration environment
│   ├── app/
│   │   ├── api/v1/             # Versioned HTTP routes (/api/v1/health/live, /ready)
│   │   ├── core/               # Config, structlog logging, exceptions, DB & Redis managers
│   │   ├── modules/            # Domain modules (populated in Phase 2)
│   │   └── shared/             # Base ORM mixins & standard API envelopes
│   └── tests/                  # Pytest async test suite
└── frontend/                   # Next.js App Router (TypeScript strict, Tailwind v4, shadcn/ui)
    └── src/
        ├── app/                # Next.js App Router pages & responsive layout
        ├── components/ui/      # shadcn/ui components
        ├── features/           # Feature-based slices (e.g., features/health)
        └── lib/                # Env config, cn() util, typed API client
```

---

## 2. Prerequisites

- **Python** 3.12+
- **Node.js** 22+ & **npm** 10+
- **Docker** & **Docker Compose** (for PostgreSQL/PostGIS, Redis, or full-stack containers)

---

## 3. Environment Variables

Copy the `.env.example` templates and provide local values (never commit `.env` files):

| File | Key Variables | Purpose |
| :--- | :--- | :--- |
| `.env` (from `.env.example`) | `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`, `POSTGRES_PORT`, `REDIS_PORT`, `BACKEND_PORT`, `FRONTEND_PORT` | Root Docker Compose infrastructure |
| `backend/.env` (from `backend/.env.example`) | `APP_ENV`, `LOG_LEVEL`, `CORS_ORIGINS`, `DATABASE_URL`, `REDIS_URL` | FastAPI runtime, PostGIS & Redis connections |
| `frontend/.env.local` (from `frontend/.env.example`) | `NEXT_PUBLIC_API_BASE_URL`, `INTERNAL_API_BASE_URL` | Browser & server-side FastAPI base URLs |

---

## 4. Running Locally (Without Docker for App Processes)

### Backend (FastAPI on `http://localhost:8000`)
```bash
cd backend
python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# macOS / Linux:
# source .venv/bin/activate

pip install -e ".[dev]"
cp .env.example .env
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Health endpoints:
- Liveness: `GET http://localhost:8000/api/v1/health/live`
- Readiness (PostgreSQL/PostGIS + Redis): `GET http://localhost:8000/api/v1/health/ready`
- Swagger UI (non-production): `http://localhost:8000/api/v1/docs`

### Frontend (Next.js on `http://localhost:3000`)
```bash
cd frontend
npm install
cp .env.example .env.local
npm run dev
```

---

## 5. Running with Docker Compose

```bash
cp .env.example .env
# Edit .env and set POSTGRES_USER and POSTGRES_PASSWORD
docker compose up --build
```

Services started:
- `postgres` (`postgis/postgis:16-3.4-alpine`) on port `5432`
- `redis` (`redis:7-alpine`) on port `6379`
- `api` (FastAPI) on `http://localhost:8000`
- `web` (Next.js) on `http://localhost:3000`

Stop and clean up:
```bash
docker compose down
```

---

## 6. Linting, Formatting, Typechecking & Tests

### Backend (`backend/`)
```bash
ruff check app tests            # Lint
ruff format --check app tests   # Format check
mypy app tests                  # Strict typecheck
pytest -v                       # Tests
```

### Frontend (`frontend/`)
```bash
npm run lint                    # ESLint
npm run format:check            # Prettier check
npm run typecheck               # TypeScript strict check
npm test                        # Vitest
npm run build                   # Production build verification
```
