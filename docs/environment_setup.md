## 1. Database Initialization (Supabase PostgreSQL)

1. Create a new project in [Supabase](https://supabase.com) (or start local Supabase via `supabase start`).
2. Open the **SQL Editor** in your Supabase Dashboard and execute the files in order:
   * `supabase/schema.sql` — Creates tables (`tickets`, `ticket_messages`, `audit_events`, `webhook_dead_letters`, `teams`), indexes, triggers, and Row-Level Security (RLS) policies.
   * `supabase/seed.sql` — Populates default support teams, SLA thresholds, and deterministic demo tickets.
3. Under **Authentication $\rightarrow$ URL Configuration**, set **Site URL** to `http://localhost:5173` and add `http://localhost:5173/**` to **Redirect URLs**.

---

## 2. Environment Configuration

Copy the sanitized templates for both services:

```bash
cp backend/.env.example backend/.env
cp frontend/.env.example frontend/.env.local
```

### Backend Variables (`backend/.env`)

| Variable | Required | Description |
| :--- | :---: | :--- |
| `SUPABASE_URL` | Yes | Supabase project URL (`https://<project-ref>.supabase.co`) |
| `SUPABASE_ANON_KEY` | Yes | Public anon key from **Supabase $\rightarrow$ Settings $\rightarrow$ API** |
| `SUPABASE_SERVICE_ROLE_KEY` | Yes | Service role key used by background workers and admin operations |
| `SUPABASE_JWT_SECRET` | Yes | JWT secret used by `SupabaseJWTMiddleware` to validate Bearer tokens |
| `DATABASE_URL` | No | PostgreSQL connection string (`postgresql://postgres:...@db.<ref>.supabase.co:5432/postgres`) |
| `WEBHOOK_SECRET` | Yes | Shared secret header (`X-Webhook-Secret`) required by `/api/v1/webhooks/*` |
| `SLA_POLL_INTERVAL_SECONDS` | No | SLA escalation sweep interval in seconds (default: `60`) |
| `RETRY_POLL_INTERVAL_SECONDS` | No | Dead-letter webhook retry sweep interval in seconds (default: `30`) |

### Frontend Variables (`frontend/.env.local`)

| Variable | Required | Description |
| :--- | :---: | :--- |
| `VITE_SUPABASE_URL` | Yes | Supabase project URL (`https://<project-ref>.supabase.co`) |
| `VITE_SUPABASE_ANON_KEY` | Yes | Public anon key from **Supabase $\rightarrow$ Settings $\rightarrow$ API** |
| `VITE_API_BASE_URL` | Yes | FastAPI backend URL (`http://localhost:8000` locally) |

---

## 3. One-Command Startup (`Docker Compose`)

From the repository root, build and launch both `supportflow-api` and `supportflow-frontend`:

```bash
docker compose up --build
```

Once both services report healthy:

* **SupportFlow Web Portal:** [http://localhost:5173](http://localhost:5173)
* **Interactive Swagger UI:** [http://localhost:8000/docs](http://localhost:8000/docs)
* **ReDoc API Reference:** [http://localhost:8000/redoc](http://localhost:8000/redoc)
* **Health & Worker Status:** [http://localhost:8000/health](http://localhost:8000/health)

Stop the stack with:

```bash
docker compose down
```

---

## 4. Native Local Development (Without Docker)

### Backend (`Python 3.13`)
```bash
cd backend
python -m venv .venv
source .venv/bin/activate        # Windows PowerShell: .\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
uvicorn app.main:app --reload --port 8000
```

### Frontend (`Node.js 22`)
```bash
cd frontend
npm install
npm run dev
```