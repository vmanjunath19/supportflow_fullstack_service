# Engineering Case Study: Architecting SupportFlow for Zero-Trust Security, Automated Triage, and Quality-Gated Delivery

**Author:** V. Manjunath  
**System:** SupportFlow — Full-Stack Customer Support & Incident Automation Platform  
**Stack:** React 19, TypeScript, FastAPI (Python 3.13), Supabase (PostgreSQL + GoTrue Auth), APScheduler, Docker, GitHub Actions, Vercel, Render  
**Live Deployment:** [https://supportflow-fullstack-service.vercel.app](https://supportflow-fullstack-service.vercel.app)

---

## 1. Executive Summary & Business Context

### The Operational Bottleneck
Mid-sized engineering and IT organizations frequently lose critical response time during incident intake. When customer or internal support requests arrive through unstructured channels without deterministic triage, three failure modes compound:

1. **Triage Latency:** Tickets sit unassigned in a shared inbox before reaching the right domain team (Network Operations, Cloud & DevOps, Identity & Security, or Application Support).
2. **Silent SLA Breaches:** Without automated deadline tracking and pre-breach warnings, high-impact incidents miss response and resolution targets.
3. **Audit & Compliance Gaps:** Mutable status fields overwrite historical context, making post-incident root-cause analysis and compliance auditing unreliable.

### Project Objective
**SupportFlow** was engineered as a production-grade, multi-tenant support portal and event-driven automation service designed to eliminate manual triage bottlenecks while enforcing zero-trust access control and automated release verification.

---

## 2. System Architecture & Data Flow

SupportFlow separates interactive user workflows from asynchronous background automation across four distinct planes:

* **Presentation Edge (`React 19 + TypeScript + Vite` on Vercel):** Provides a customer self-service Help Center and a role-aware Agent Workspace with optimistic cache invalidation via TanStack React Query.
* **Identity & Persistence (`Supabase Auth + PostgreSQL`):** Enforces Row-Level Security (RLS) at the database layer and emits `AFTER INSERT` events via `pg_net` database triggers.
* **Application & Automation Engine (`FastAPI + APScheduler` on Render Docker):** Validates cryptographic JWTs, executes deterministic Impact $\times$ Urgency classification, enforces state-machine transitions, and runs background SLA escalation and dead-letter retry workers.
* **Delivery & Quality Gate (`GitHub Actions`):** Blocks all production deployments until 87 backend tests (including security penetration tests) and frontend TypeScript/Vitest suites pass.

---

## 3. Key Architectural & Engineering Trade-Offs

Every major architectural choice in SupportFlow involved deliberate trade-offs between operational complexity, security guarantees, and developer velocity.

### Trade-Off 1: Cross-Device Email Confirmation (`implicit` + Multi-Token Callback vs. Strict PKCE)

* **Context:** Supabase JS v2 defaults to the Proof Key for Code Exchange (`pkce`) flow, storing a `code_verifier` in the initiating browser's `localStorage`.
* **The Failure Mode:** In real-world usage, users frequently register on a desktop browser and tap the verification link inside a mobile email client (such as Gmail on iOS). Because the mobile in-app browser lacks the desktop `localStorage` verifier, Supabase throws `PKCE code verifier not found in storage`.
* **Options Considered:**
  1. *Migrate the frontend to an SSR meta-framework (Next.js)* to store the PKCE verifier in shared HTTP cookies.
  2. *Switch the client SPA to `flowType: 'implicit'` paired with a resilient `/auth/callback` handler* supporting `#access_token` hashes, `?token_hash` OTP verification, and `?code` OAuth exchanges.
* **Decision & Rationale:** Option 2 was selected. Rewriting a fast client-side Vite SPA into an SSR server solely for cookie storage would introduce unnecessary server compute overhead and cold starts, whereas supporting `implicit` + `token_hash` verification resolves cross-device onboarding cleanly while keeping API authorization secured via short-lived Bearer JWTs verified on FastAPI.

---

### Trade-Off 2: Quality-Gated Prebuilt Deployments vs. Vercel Git Auto-Deploy

* **Context:** Connecting Vercel directly to a GitHub repository triggers frontend builds immediately on every push—independently of whether backend tests or API schema changes pass.
* **The Failure Mode:** If a commit introduces a breaking API contract change or fails backend security checks, Vercel could deploy an incompatible frontend bundle to production before CI finishes.
* **Options Considered:**
  1. *Allow independent auto-deploys* on Vercel and Render.
  2. *Disable Vercel's Git auto-deploy* and orchestrate atomic deployments inside `.github/workflows/cd-production.yml` using `vercel build --prod` and `vercel deploy --prebuilt --prod` gated behind a unified `pre-deploy-verify` job.
* **Decision & Rationale:** Option 2 was implemented. Production rollouts occur **only** after all 87 backend `pytest` suites, `vitest` tests, and `tsc -b` typechecks succeed, guaranteeing frontend/backend contract consistency in production.

---

### Trade-Off 3: Defense-in-Depth RBAC (Application Guards + PostgreSQL RLS) vs. Backend-Only Filtering

* **Context:** Multi-tenant ticketing systems must strictly isolate standard requesters (`requester_id = auth.uid()`) from support agents and administrators (`team_id` queue scoping).
* **Options Considered:**
  1. *Rely solely on `WHERE` clauses* in FastAPI repository queries.
  2. *Enforce dual-layer isolation:* validate JWT claims and role permissions in FastAPI (`SupabaseJWTMiddleware` + `rbac.py`), **and** scope pooled PostgreSQL transactions using `SET LOCAL ROLE authenticated` with `set_config('request.jwt.claims', ..., true)` so PostgreSQL Row-Level Security (RLS) acts as an independent enforcement boundary.
* **Decision & Rationale:** Option 2 was chosen. Even if a future endpoint omits an application-layer filter, PostgreSQL RLS prevents unauthorized cross-tenant reads or mutations at the storage engine level.

---

### Trade-Off 4: In-Process `APScheduler` + PostgreSQL Dead-Letter Queue vs. External Message Brokers

* **Context:** SupportFlow requires periodic SLA breach scanning (every 60s) and exponential-backoff retries (`30s → 60s → 120s → 240s → 480s`) when downstream Slack or SMTP webhooks fail.
* **Options Considered:**
  1. *Introduce Redis + Celery/BullMQ* as separate infrastructure services.
  2. *Run `APScheduler` inside the FastAPI lifespan* backed by a durable PostgreSQL `webhook_dead_letters` table with row-level status transitions (`pending_retry` → `resolved` / `dead_lettered`).
* **Decision & Rationale:** Option 2 eliminated external broker infrastructure costs and operational surface area while preserving full durability across container restarts via PostgreSQL state persistence.

---

### Trade-Off 5: Append-Only Audit Ledger (`ticket_events`) vs. Mutable Status History

* **Context:** Compliance and post-incident reviews require verifiable proof of when a ticket was auto-routed, warned of an impending SLA breach, or escalated to `Urgent`.
* **Decision & Rationale:** Instead of overwriting columns on `public.tickets`, every automated and manual transition writes an immutable record to `public.ticket_events` protected by a PostgreSQL `BEFORE UPDATE OR DELETE` database trigger (`trg_ticket_events_immutable`) and deduplicated via `idempotency_key` constraints.

---

## 4. Verification, Testing Strategy & Results

To ensure high confidence across releases without slowing down local iteration, SupportFlow uses a **hermetic test architecture** (`backend/test/conftest.py`):

* **Deterministic Fast Isolation:** External PostgreSQL pools and Supabase auth calls are mocked by default so unit and integration tests execute offline in milliseconds.
* **Unmocked Security Penetration Suite (`test_security_pentest.py`):** Selectively bypasses auth mocks so real cryptographic JWT signature verification, expired token rejection (`401`), audience validation, RBAC privilege escalation blocks (`403`), and HMAC webhook secret checks are exercised on every CI run.

### Engineering & Operational Metrics

| Metric | Result | Verification Method |
| :--- | :--- | :--- |
| **Automated Backend Test Coverage** | **87 passing tests** (unit, integration, state-machine & security pentests) | `python -m pytest test -v` in CI/CD gate |
| **Frontend Static & Unit Verification** | **100% TypeScript strict build + Vitest suite** | `tsc -b`, `npx vitest run`, `vite build` |
| **SLA Detection Latency** | **$\le 60\text{ seconds}$** from deadline breach to `Urgent` escalation & alert | `APScheduler` SLA sweep worker (`60s` interval) |
| **Webhook Failure Recovery** | **5-stage exponential backoff** (`30s` to `480s`) with zero dropped events | `webhook_dead_letters` DLQ + retry worker |
| **Audit Immutability** | **100% tamper-evident event history** enforced at SQL engine layer | PostgreSQL `BEFORE UPDATE OR DELETE` trigger |
| **Production Release Gate** | **Zero unverified deployments** to Vercel or Render | Gated `cd-production.yml` workflow on `main` |

---

## 5. Future Roadmap

1. **Semantic Ticket Deduplication (`pgvector`):** Embed incoming ticket titles and descriptions to surface related past resolutions and auto-suggest Knowledge Base articles before ticket submission.
2. **Real-Time Agent Presence & Live Updates:** Subscribe the Agent Workspace to Supabase Realtime channels on `public.tickets` and `public.ticket_events` to eliminate polling during active triage.
3. **OpenTelemetry Distributed Tracing:** Export `X-Correlation-ID` spans across FastAPI, PostgreSQL, and outbound webhook workers for end-to-end latency flamegraphs.
```

```markdown:SupportFlow Full-Stack README:README.md
# SupportFlow — Full-Stack Customer Support & Ticketing Platform

[![Production CD](https://img.shields.io/badge/CI%2FCD-GitHub%20Actions-2088FF?style=for-the-badge&logo=githubactions&logoColor=white)](https://github.com/vmanjunath19/supportflow_fullstack_service/actions/workflows/cd-production.yml)
[![Frontend](https://img.shields.io/badge/Frontend-React%2019%20%7C%20TypeScript%20%7C%20Vite-61DAFB?style=for-the-badge&logo=react&logoColor=black)](https://supportflow-fullstack-service.vercel.app)
[![Backend](https://img.shields.io/badge/Backend-FastAPI%20%7C%20Python%203.13-009688?style=for-the-badge&logo=fastapi&logoColor=white)](https://supportflow-fullstack-service.vercel.app)
![Database & Auth](https://img.shields.io/badge/Database%20%26%20Auth-Supabase%20PostgreSQL-3ECF8E?style=for-the-badge&logo=supabase&logoColor=white)
[![Deployment](https://img.shields.io/badge/Hosted%20On-Vercel%20%26%20Render-000000?style=for-the-badge&logo=vercel&logoColor=white)](https://supportflow-fullstack-service.vercel.app)

**SupportFlow** is a production-grade full-stack customer support portal and ticketing service built with **React 19 + TypeScript**, **FastAPI (Python 3.13)**, and **Supabase (PostgreSQL & Auth)**. It features role-based ticket management, Help Center self-service workflows, webhook ingestion, cross-device authentication, and a gated CI/CD pipeline with 87 automated backend tests.

**Live Production App:** [https://supportflow-fullstack-service.vercel.app](https://supportflow-fullstack-service.vercel.app) · **Technical Case Study:** [`docs/case-study.md`](docs/case-study.md)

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

    subgraph Auto["Automation Layer (n8n & APScheduler)"]
        N8N["n8n Workflows & SLA Workers<br/>Triage · SLA Alerts · DLQ Retries"]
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
* **Containerized & Cloud-Ready**: Ships with multi-environment `Dockerfile`, `docker-compose.yml` for one-command local orchestration, `render.yml` Blueprints, and `vercel.json` SPA routing rules.

---

## Engineering Documentation (`docs/`)

| Document | Description |
| :--- | :--- |
| [`docs/case-study.md`](docs/case-study.md) | **Technical case study, business context, architectural trade-offs, and performance metrics** |
| [`docs/automation.md`](docs/automation.md) | System architecture, Mermaid sequence/state diagrams, and SLA/DLQ automation workflows |
| [`docs/api-contract.md`](docs/api-contract.md) | REST API endpoints, request/response payloads, and error codes |
| [`docs/openapi.json`](docs/openapi.json) | Machine-readable OpenAPI 3.1 specification |
| [`docs/schema.md`](docs/schema.md) | PostgreSQL table schemas, relationships, and Row-Level Security (RLS) policies |
| [`docs/security.md`](docs/security.md) | JWT verification, RBAC model, HMAC webhook signing, and threat mitigations |
| [`docs/environment_setup.md`](docs/environment_setup.md) | One-command Docker Compose and native local/cloud setup guide |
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
│   │   ├── services/        # Core domain, SLA escalation, and retry queue logic
│   │   ├── dependencies.py  # FastAPI dependency injection providers
│   │   └── main.py          # Application entrypoint & lifespan pool hooks
│   ├── migrations/          # SQL database schema migrations
│   ├── scripts/             # Seed & maintenance scripts
│   ├── test/                # 87 pytest unit, integration, and security pentests
│   ├── Dockerfile           # Production container image definition
│   └── pyproject.toml       # Python 3.13 dependencies & Ruff/Pytest config
├── docs/                    # Case study, architecture, API contracts & security specs
├── frontend/
│   ├── src/                 # React 19 components, pages, hooks, and Supabase client
│   ├── package.json         # Vite, Tailwind CSS v4, TanStack Query, Zod, Vitest
│   └── vercel.json          # Production SPA rewrite & header configuration
├── supabase/                # Supabase schema, seed data & RLS policies
├── docker-compose.yml       # Full-stack one-command local container orchestration
└── render.yml               # Render infrastructure-as-code specification
```

---

## Local Development Setup

### Prerequisites
* **Docker Desktop** (for one-command setup) or **Python 3.13+** and **Node.js 22+ & npm 10+**
* **Supabase Project** (or local Supabase CLI)

### 1. Clone & Configure Environment
```bash
git clone https://github.com/vmanjunath19/supportflow_fullstack_service.git
cd supportflow_fullstack_service

cp backend/.env.example backend/.env
cp frontend/.env.example frontend/.env.local
```

Populate `backend/.env` and `frontend/.env.local` with your Supabase project URL, anon/service keys, JWT secret, and webhook secret (see [`docs/environment_setup.md`](docs/environment_setup.md) for the full variable table).

### 2. One-Command Startup (`Docker Compose`)
```bash
docker compose up --build
```
* **Frontend Portal:** `http://localhost:5173`
* **Interactive Swagger UI:** `http://localhost:8000/docs`
* **ReDoc API Reference:** `http://localhost:8000/redoc`

### 3. Native Host Setup (Optional)
```bash
# Backend (FastAPI)
cd backend && python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]" && uvicorn app.main:app --reload --port 8000

# Frontend (React + Vite)
cd ../frontend && npm install && npm run dev
```

---

## Running the Test Suites

```bash
# Backend: 87 Pytest unit, integration & security pentests
cd backend && python -m pytest test -v

# Frontend: Vitest + TypeScript build verification
cd frontend && npx vitest run && npm run build
```

---

## Architectural & Technical Decisions

For a deep dive into the engineering trade-offs behind SupportFlow, see [`docs/case-study.md`](docs/case-study.md):

1. **Decoupled CI/CD Over Direct Git Auto-Deploys:** Vercel's automatic Git deployment hook was replaced by a GitHub Actions `pre-deploy-verify` gate (`vercel build --prebuilt --prod`) so frontend and backend updates ship only after all 87 backend tests and frontend typechecks pass.
2. **Cross-Device Email Confirmation (`implicit` + `token_hash` Fallback):** Resolves isolated `localStorage` PKCE verifier failures when users register on desktop and click confirmation links inside mobile email clients.
3. **Dual-Layer RBAC & PostgreSQL RLS:** Combines FastAPI JWT/role middleware with transaction-scoped `SET LOCAL ROLE authenticated` and `request.jwt.claims` inside PostgreSQL connection pools.