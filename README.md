# SupportFlow — Full-Stack Customer Support & Ticketing Platform

[![Production CD](https://img.shields.io/badge/CI%2FCD-GitHub%20Actions-2088FF?style=for-the-badge&logo=githubactions&logoColor=white)](https://github.com/vmanjunath19/supportflow_fullstack_service/actions/workflows/cd-production.yml)
[![Frontend](https://img.shields.io/badge/Frontend-React%2019%20%7C%20TypeScript%20%7C%20Vite-61DAFB?style=for-the-badge&logo=react&logoColor=black)](https://supportflow-fullstack-service.vercel.app)
[![Backend](https://img.shields.io/badge/Backend-FastAPI%20%7C%20Python%203.13-009688?style=for-the-badge&logo=fastapi&logoColor=white)](https://supportflow-fullstack-service.onrender.com/docs)
![Database & Auth](https://img.shields.io/badge/Database%20%26%20Auth-Supabase%20PostgreSQL-3ECF8E?style=for-the-badge&logo=supabase&logoColor=white)
[![Deployment](https://img.shields.io/badge/Hosted%20On-Vercel%20%26%20Render-000000?style=for-the-badge&logo=vercel&logoColor=white)](https://supportflow-fullstack-service.vercel.app)

**SupportFlow** is a production-grade full-stack customer support portal and ticketing service built with **React 19 + TypeScript**, **FastAPI (Python 3.13)**, and **Supabase (PostgreSQL & Auth)**. It features role-based ticket management, Help Center self-service workflows, webhook ingestion, cross-device authentication, and a gated CI/CD pipeline with 87 automated backend tests.

**Live Production App:** [https://supportflow-fullstack-service.vercel.app](https://supportflow-fullstack-service.vercel.app)

---

## System Architecture

```mermaid
flowchart LR
    subgraph Client["Client Layer (Vercel CDN)"]
        UI["React 19 + Vite + Tailwind v4<br/>TanStack Query & React Hook Form"]
    end

    subgraph AuthDB["Identity & Persistence (Supabase)"]
        SupaAuth["Supabase Auth<br/>(Email / OAuth / JWT)"]
        SupaDB[("PostgreSQL Database<br/>& Row-Level Security")]
    end

    subgraph API["API Service Layer (Render Docker)"]
        FastAPI["FastAPI (Python 3.13)<br/>Routers · Services · Repositories"]
        Webhook["Webhook Receiver<br/>(HMAC / Secret Verified)"]
    end

    subgraph Auto["Automation Layer (n8n)"]
        N8N["n8n Workflows<br/>Triage · SLA Alerts · Enrichment"]
    end

    subgraph CICD["Automated Quality Gate (GitHub Actions)"]
        Gate["87 Pytest Unit/Pentest Suites<br/>+ Vitest & TypeScript Build"]
    end

    UI -- "Auth & Session Hydration" --> SupaAuth
    UI -- "REST API (Bearer JWT)" --> FastAPI
    FastAPI -- "JWT Verification & Async Pool" --> SupaDB
    FastAPI <-- "Signed Webhook Events" --> N8N
    Webhook -- "Verified Payloads" --> FastAPI
    Gate -. "Gated Deploy on main" .-> Client
    Gate -. "Gated Deploy Hook" .-> API
```

---

## Key Features & Engineering Highlights

* **Clean Layered Backend (`backend/app/`)**: Strict separation of concerns across `routers/`, `services/`, `repositories/`, `schemas/`, `middleware/`, and `core/` for maintainable business logic and testable database access.
* **Security-First Authentication**:
  * Supports Email/Password, OAuth (Google & GitHub), and cross-device email confirmation (`implicit` + `token_hash` callback handling so signups initiated on desktop confirm seamlessly on mobile clients).
  * Backend JWT verification middleware plus dedicated security penetration test suites (`test_security_pentest.py`) validating token signatures, expiry, and role claims.
* **Gated Production CI/CD (`.github/workflows/cd-production.yml`)**:
  * Every push to `main` executes **87 backend `pytest` tests** and **frontend `vitest` + `tsc` typechecks** in `pre-deploy-verify` before triggering Render container rebuilds or Vercel prebuilt production deployments.
* **Containerized & Cloud-Ready**: Ships with multi-environment `Dockerfile`, `docker-compose.yml` for local orchestration, `render.yml` Blueprints, and `vercel.json` SPA routing rules.

---

## Engineering Documentation (`docs/`)

| Document | Description |
| :--- | :--- |
| [`docs/automation.md`](docs/automation.md) | System architecture, Mermaid sequence/state diagrams, and n8n SLA workflows |
| [`docs/api-contract.md`](docs/api-contract.md) | REST API endpoints, request/response payloads, and error codes |
| [`docs/openapi.json`](docs/openapi.json) | Machine-readable OpenAPI 3.1 specification |
| [`docs/schema.md`](docs/schema.md) | PostgreSQL table schemas, relationships, and Row-Level Security (RLS) policies |
| [`docs/security.md`](docs/security.md) | JWT verification, RBAC model, HMAC webhook signing, and threat mitigations |
| [`docs/environment_setup.md`](docs/environment_setup.md) | Local Docker Compose and cloud environment setup guide |
| [`docs/specs/mvp-specification.md`](docs/specs/mvp-specification.md) | Core product requirements and functional acceptance criteria |
---

## Repository Structure

```text
supportflow_fullstack_service/
├── .github/workflows/       # Gated CI/CD pipelines (pre-deploy-verify -> Render & Vercel)
├── automation/              # n8n workflow definitions & automation scripts
├── backend/
│   ├── app/
│   │   ├── core/            # Config, Pydantic settings, JWT & security utilities
│   │   ├── middleware/      # Request logging, CORS, and auth enforcement
│   │   ├── repositories/    # Async PostgreSQL data-access layer
│   │   ├── routers/         # Versioned FastAPI endpoints (/api/auth, tickets, webhooks)
│   │   ├── schemas/         # Pydantic v2 request/response contracts
│   │   ├── services/        # Core domain & ticketing business logic
│   │   ├── dependencies.py  # FastAPI dependency injection providers
│   │   └── main.py          # Application entrypoint & lifespan pool hooks
│   ├── migrations/          # SQL database schema migrations
│   ├── scripts/             # Seed & maintenance scripts
│   ├── test/                # 87 pytest unit, integration, and security pentests
│   ├── Dockerfile           # Production container image definition
│   └── pyproject.toml       # Python 3.13 dependencies & Ruff/Pytest config
├── docs/                    # Architecture, API contracts, security & automation specs
├── frontend/
│   ├── src/                 # React 19 components, pages, hooks, and Supabase client
│   ├── package.json         # Vite, Tailwind CSS v4, TanStack Query, Zod, Vitest
│   └── vercel.json          # Production SPA rewrite & header configuration
├── supabase/                # Supabase local config & database policies
├── docker-compose.yml       # Full-stack local container orchestration
└── render.yml               # Render infrastructure-as-code specification
```

---

## Local Development Setup

### Prerequisites
* **Python 3.13+**
* **Node.js 22+ & npm 10+**
* **Supabase Project** (or local Supabase CLI)

### 1. Clone the Repository
```bash
git clone [https://github.com/vmanjunath19/supportflow_fullstack_service.git](https://github.com/vmanjunath19/supportflow_fullstack_service.git)
cd supportflow_fullstack_service
```

### 2. Backend Setup (`FastAPI`)
```bash
cd backend
python -m venv .venv

# Windows (PowerShell)
.\.venv\Scripts\Activate.ps1
# macOS / Linux
source .venv/bin/activate

pip install -e ".[dev]"
cp .env.example .env
```

Configure `backend/.env` with your credentials:
```env
SUPABASE_URL=https://<your-project-ref>.supabase.co
SUPABASE_ANON_KEY=<your-supabase-anon-key>
SUPABASE_SERVICE_ROLE_KEY=<your-supabase-service-role-key>
SUPABASE_JWT_SECRET=<your-supabase-jwt-secret>
WEBHOOK_SECRET=<your-webhook-signing-secret>
```

Start the FastAPI server:
```bash
uvicorn app.main:app --reload --port 8000
```
Interactive API docs will be available at `http://localhost:8000/docs`.

### 3. Frontend Setup (`React + Vite`)
```bash
cd ../frontend
npm install
cp .env.example .env.local
```

Configure `frontend/.env.local`:
```env
VITE_SUPABASE_URL=https://<your-project-ref>.supabase.co
VITE_SUPABASE_ANON_KEY=<your-supabase-anon-key>
VITE_API_BASE_URL=http://localhost:8000
```

Start the Vite dev server:
```bash
npm run dev
```
The application will run at `http://localhost:5173`.

---

## Running the Test Suites

### Backend (87 Pytest Unit, Integration & Security Pentests)
```bash
cd backend
python -m pytest test -v
```

### Frontend (Vitest + TypeScript Build Check)
```bash
cd frontend
npx vitest run
npm run build
```

---

## Architectural & Technical Decisions

1. **Decoupled CI/CD Over Direct Git Auto-Deploys**:
   Vercel's automatic Git deployment hook was intentionally disconnected in favor of a GitHub Actions `pre-deploy-verify` gate. Production bundles are built and deployed via `vercel build --prebuilt --prod` only after all 87 backend tests and frontend typechecks pass.
2. **Cross-Device Email Confirmation (`implicit` + `token_hash` Fallback)**:
   Pure client-side SPAs lose `localStorage` PKCE verifiers when a user signs up on a desktop browser and taps the confirmation link inside a mobile email client (e.g., iOS Gmail). Configuring `flowType: 'implicit'` alongside a multi-strategy `/auth/callback` handler (`code`, `token_hash`, and hash session hydration) ensures reliable onboarding across devices.
3. **Hermetic CI Test Isolation**:
   `backend/test/conftest.py` automatically mocks external PostgreSQL connection pools and injects synthetic auth overrides for standard route tests while selectively bypassing mocks during `test_security_pentest.py` so real JWT cryptographic validation is verified on every CI run.