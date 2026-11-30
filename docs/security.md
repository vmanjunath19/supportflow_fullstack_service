# SupportFlow Security Architecture & Threat Model

**Document Version:** 1.0  
**Last Updated:** November 30, 2026  
**System Scope:** React Self-Service Portal & Agent Workspace (`frontend/`), FastAPI Automation & API Service (`backend/`), Supabase Auth, and Supabase PostgreSQL (`public` schema).

---

## 1. Executive Summary & Defense-in-Depth Architecture

SupportFlow is a multi-tenant IT incident and service request platform enforcing **zero-trust, defense-in-depth access control** across three independent security layers:

1. **Presentation & Transport Layer (`frontend/src/lib/apiClient.ts`, `src/lib/rbac.ts`, `src/hooks/useAuthSession.ts`):** Manages short-lived Supabase Auth sessions, attaches `Authorization: Bearer <jwt>` headers to all API calls, handles single-flight `401` token refresh, and enforces UI capability guards (`src/lib/rbac.ts`).
2. **Application & Middleware Layer (`backend/app/middleware/jwt_auth.py`, `app/core/auth.py`, `app/core/rbac.py`, `app/repositories/postgres.py`):** Validates cryptographic JWT signatures, enforces audience (`aud`) and expiration (`exp`) claims, normalizes role/queue claims from `app_metadata`, and executes repository-level RBAC assertions before and after database queries.
3. **Database Enforcement Layer (`migrations/20261126_enable_rls_policies.sql`, `migrations/20261130_rbac_queue_isolation.sql`, `app/core/database.py`):** Scopes every pooled PostgreSQL transaction via `SET LOCAL ROLE authenticated` and transaction-local `set_config('request.jwt.claims', ..., true)` so **PostgreSQL Row-Level Security (RLS)** enforces tenant and queue isolation even if application-layer filters are bypassed.

```text
┌───────────────────────────┐
│   React SPA (Vite/TS)     │
│  - supabase.auth session  │
│  - apiClient Bearer JWT   │
└─────────────┬─────────────┘
              │ HTTPS + Authorization: Bearer <JWT>
              ▼
┌───────────────────────────┐
│   FastAPI API Gateway     │
│  1. RequestLoggingMW      │  ──► Redacts Authorization/secrets, injects X-Correlation-ID
│  2. SupabaseJWTMiddleware │  ──► Verifies signature (HS256/ES256), exp, aud="authenticated"
│  3. Pydantic Schemas      │  ──► Strict type, enum, UUID, and length validation
│  4. RBAC Guards (rbac.py) │  ──► Role & queue assertions (403 Forbidden on violation)
└─────────────┬─────────────┘
              │ psycopg AsyncConnectionPool (Parameterized SQL)
              ▼
┌───────────────────────────┐
│  PostgreSQL + Supavisor   │
│  - SET LOCAL ROLE         │
│  - request.jwt.claims     │
│  - RLS Policies (tickets, │  ──► Enforces requester_id = auth.uid() & team_id queue scope
│    ticket_events)         │
└───────────────────────────┘