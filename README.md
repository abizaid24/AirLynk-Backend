# AirLynk — Airline Booking Platform Backend

Production-style **FastAPI + PostgreSQL/SQLite** backend for an airline booking platform with:

- JWT auth (access + refresh), email OTP verification, guest checkout  
- Multi-class flight search (Economy / Premium Economy / Business / First)  
- DB-based seat locking (`locked_until` — no Redis)  
- **Unified Order ID** (flight + seats + baggage + ancillaries)  
- Stripe payments + **demo-confirm** mode for zero-cost demos  
- Loyalty tiers, price-drop alerts, fare-trend history, carbon estimates  
- Gemini AI Assistant with **function-calling only** for real data  
- APScheduler jobs (seat-lock cleanup, price alerts)  
- Admin analytics (revenue, occupancy)

---

## Quick start (VS Code / local)

### 1. Prerequisites

- **Python 3.12+** ([python.org](https://www.python.org/downloads/))
- **Git**
- Optional: **Docker Desktop** (for PostgreSQL)

### 2. Get the project on your machine

If you received this folder as a zip/archive:

```bash
# Extract, then:
cd airlynk-backend
```

Or clone from your GitHub remote after you push it:

```bash
git clone <your-repo-url> airlynk-backend
cd airlynk-backend
```

### 3. Create virtual environment & install deps

**Windows (PowerShell):**

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install --upgrade pip
pip install -r requirements.txt
```

**macOS / Linux:**

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
```

### 4. Environment file

```bash
# Already included: .env (SQLite zero-setup)
# Or copy the example:
cp .env.example .env
```

Default `.env` uses **SQLite** (`airlynk.db`) so you can run without Postgres.

To use **PostgreSQL** (recommended for production showcase):

```env
DATABASE_URL=postgresql+asyncpg://postgres:postgres@localhost:5432/airlynk
```

Start Postgres with Docker:

```bash
docker compose up -d db
```

### 5. Open in VS Code & run

1. Open the `airlynk-backend` folder in VS Code  
2. Select the `.venv` interpreter (`Ctrl/Cmd+Shift+P` → *Python: Select Interpreter*)  
3. In the terminal (venv active):

```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

4. Open interactive docs: **http://127.0.0.1:8000/docs**

On first start the app will:

- Create all tables  
- Seed airports, 14 days of flights, seats (first 3 days), admin + demo users  

### 6. Demo accounts

| Role  | Email               | Password     |
|-------|---------------------|--------------|
| Admin | `admin@airlynk.demo`| `Admin@12345`|
| User  | `demo@airlynk.demo` | `Demo@12345` |

OTP in development is always **`123456`**.

---

## Full booking flow (try in Swagger)

1. **Login** → `POST /api/v1/auth/login`  
2. **Search** → `GET /api/v1/flights?origin=LHE&destination=DXB`  
3. **Seat map** → `GET /api/v1/flights/{id}/seats`  
4. **Lock seat** → `POST /api/v1/seats/{seat_id}/lock`  
5. **Create order** → `POST /api/v1/orders` (flight + passengers + ancillaries)  
6. **Pay (demo)** → `POST /api/v1/payments/create-intent` then `POST /api/v1/payments/demo-confirm`  
7. **E-ticket PDF** → `GET /api/v1/orders/{id}/ticket`  
8. **AI chat** → `POST /api/v1/ai/chat`  
   Example: `"Find flights from LHE to DXB"`

---

## Docker (API + Postgres)

```bash
cp .env.example .env
# set DATABASE_URL to postgresql+asyncpg://postgres:postgres@db:5432/airlynk
docker compose up --build
```

API: http://localhost:8000/docs  

---

## Tests

```bash
pip install aiosqlite pytest pytest-asyncio httpx
pytest -q
```

---

## Project structure

```
airlynk-backend/
├── app/
│   ├── main.py              # FastAPI app, CORS, routers, lifespan
│   ├── scheduler.py         # APScheduler jobs
│   ├── core/                # config, security, deps, exceptions
│   ├── database/            # async engine, seed data
│   ├── models/              # SQLAlchemy ORM
│   ├── schemas/             # Pydantic v2
│   ├── routers/             # HTTP layer
│   ├── services/            # Business logic
│   └── utils/               # constants, logger
├── alembic/                 # Migrations
├── tests/
├── requirements.txt
├── Dockerfile
├── docker-compose.yml
└── .env.example
```

---

## API modules

| Module | Prefix |
|--------|--------|
| Auth | `/api/v1/auth` |
| Users | `/api/v1/users` |
| Flights | `/api/v1/flights` |
| Orders | `/api/v1/orders` |
| Seats | `/api/v1/seats` |
| Payments | `/api/v1/payments` |
| Price alerts | `/api/v1/price-alerts` |
| Reviews | `/api/v1/reviews` |
| AI | `/api/v1/ai` |
| Admin | `/api/v1/admin` |

---

## Optional integrations

| Service | Env vars |
|---------|----------|
| **Neon Postgres** | `DATABASE_URL=postgresql+asyncpg://...@...neon.tech/...?sslmode=require` |
| **Stripe test** | `STRIPE_SECRET_KEY`, `STRIPE_WEBHOOK_SECRET` |
| **Gemini AI** | `GEMINI_API_KEY` (without it, rule-based AI still uses real DB tools) |
| **Resend email** | `EMAIL_PROVIDER=resend`, `RESEND_API_KEY` |

---

## Design highlights

- **No Redis / Celery** — seat locks & OTP use DB columns; background work uses FastAPI `BackgroundTasks` + APScheduler  
- **Order unification** — one `order_id` for the whole trip (Lufthansa/Amadeus-inspired)  
- **Transparent pricing** — subtotal, 12% tax, flat booking fee, loyalty discount shown separately  
- **AI guardrails** — flight/price/status answers only via function calls against the live database  

---

## License

MIT — built as a portfolio / client showcase project.
