# SupportFlow Incident Automation API Contract

- **Base URL (Local):** `https://supportflow-fullstack-service.vercel.app`
- **OpenAPI 3.1 Specification:** [`docs/openapi.json`](./openapi.json)
- **Interactive Swagger UI:** `GET /docs`
- **ReDoc Reference:** `GET /redoc`

---

## Global Headers & Observability

| Header | Direction | Required | Description |
| :--- | :--- | :--- | :--- |
| `Content-Type` | Request | Yes (`POST` / `PATCH`) | Must be `application/json`. |
| `Authorization` | Request | Yes (Protected) | `Bearer <supabase_access_token>` validated by `SupabaseJWTMiddleware`. |
| `X-Correlation-ID` | Request / Response | Optional | Client-supplied trace ID (UUID or string). If omitted, the server generates a UUIDv4 and returns it in `X-Correlation-ID`. |
| `X-Webhook-Secret` | Request | Yes (Webhooks) | Shared HMAC/secret token matching `WEBHOOK_SECRET` for Supabase/n8n webhook endpoints. |
| `X-Webhook-Event-ID` | Request | Optional | Idempotency key for webhook deduplication (falls back to `payload.event_id`). |

---

## Domain Enums & SLA Matrix

### Valid Categories (`TicketCategory`)
`Hardware` | `Software` | `Network` | `Access & IAM` | `Database & Cloud` | `Other`

### Valid Priorities (`TicketPriority`) & SLA Targets
| Priority | Response SLA | Resolution SLA |
| :--- | :--- | :--- |
| `Urgent` | `15 minutes` | `1 hour` |
| `High` | `30 minutes` | `4 hours` |
| `Medium` | `2 hours` | `24 hours` |
| `Low` | `8 hours` | `72 hours` |

### Ticket Lifecycle States (`TicketStatus`)
`New` → `Triaged` → `In Progress` → `Resolved` → `Closed`  
*(Note: `Resolved` → `In Progress` reopen transitions are permitted; `Closed` is terminal.)*

---

## Endpoints

### 1. Health & Scheduler Status
`GET /health`

Verifies API availability and confirms the APScheduler background workers (SLA breach sweep and webhook dead-letter retry queue) are running.

#### `curl` Example
```bash
curl -i -X GET "[http://127.0.0.1:8000/health](http://127.0.0.1:8000/health)" \
  -H "X-Correlation-ID: health-check-001"
```

---

### 2. Authentication (`/api/auth`)

| Method | Endpoint | Auth | Description |
| :--- | :--- | :---: | :--- |
| `POST` | `/api/auth/signup` | Public | Registers a new user via Supabase Auth and returns session tokens (or `202 Accepted` if email confirmation is required). |
| `POST` | `/api/auth/login` | Public | Authenticates email/password credentials and returns `access_token`, `refresh_token`, and user metadata. |
| `POST` | `/api/auth/refresh` | Public | Exchanges a valid `refresh_token` for a fresh JWT session. |
| `GET` | `/api/auth/oauth/{provider}` | Public | Generates the Supabase OAuth authorization redirect URL for `google` or `github`. |
| `GET` | `/api/auth/me` | Bearer JWT | Returns the authenticated user's ID, email, and normalized RBAC role claims. |

---

### 3. Ticket Management (`/api/v1/tickets`)

| Method | Endpoint | Auth | Description |
| :--- | :--- | :---: | :--- |
| `GET` | `/api/v1/tickets` | Bearer JWT | Lists tickets scoped by caller role (requesters see own tickets; agents/admins see queue-scoped tickets). |
| `POST` | `/api/v1/tickets` | Bearer JWT | Creates a new support ticket, calculates initial SLA targets, and triggers asynchronous routing. |
| `GET` | `/api/v1/tickets/{ticket_id}` | Bearer JWT | Retrieves full ticket details, SLA deadlines, and team assignment. |
| `PATCH` | `/api/v1/tickets/{ticket_id}` | Bearer JWT | Updates ticket fields, priority, or status transitions subject to RBAC permissions. |

---

### 4. Priority & SLA Classification (`/api/v1/classify`)

| Method | Endpoint | Auth | Description |
| :--- | :--- | :---: | :--- |
| `POST` | `/api/v1/classify` | Bearer JWT | Evaluates a ticket against the Impact × Urgency matrix, domain rules, and heuristics to return priority, assigned team, SLA deadlines, and rationale. |

---

### 5. Webhooks & Audit Timeline (`/api/v1/webhooks`)

| Method | Endpoint | Auth | Description |
| :--- | :--- | :---: | :--- |
| `POST` | `/api/v1/webhooks/ticket-created` | `X-Webhook-Secret` | Ingests Supabase `pg_net` / n8n ticket-created events idempotently, routes to the target team, and dispatches alerts. |
| `POST` | `/api/v1/webhooks/tickets/{ticket_id}/transition` | `X-Webhook-Secret` | Validates and executes a state machine transition, recording an immutable audit event. |
| `GET` | `/api/v1/webhooks/tickets/{ticket_id}/audit-events` | Bearer JWT | Returns the chronological, append-only audit event history for a ticket. |
| `POST` | `/api/v1/webhooks/test-notification` | `X-Webhook-Secret` | Dispatches a test Slack/Email notification payload for integration verification. |

---

### 6. Background Workers & Dead-Letter Queue (`/api/v1/workers`)

| Method | Endpoint | Auth | Description |
| :--- | :--- | :---: | :--- |
| `POST` | `/api/v1/workers/sla-sweep` | Bearer JWT | Manually triggers an immediate SLA near-breach warning and overdue escalation sweep. |
| `POST` | `/api/v1/workers/retry-sweep` | Bearer JWT | Processes due exponential-backoff items in `webhook_dead_letters`. |
| `GET` | `/api/v1/workers/dead-letters` | Bearer JWT | Lists queued, recovered, and exhausted dead-letter dispatch records (supports `?status_filter=`). |

---

## Standard Error Responses

| HTTP Status | Meaning | Typical Cause |
| :--- | :--- | :--- |
| `401 Unauthorized` | Missing or invalid credentials | Expired/malformed Bearer JWT or missing `X-Webhook-Secret`. |
| `403 Forbidden` | Insufficient permissions | Requester attempting an agent/admin action or cross-queue access. |
| `404 Not Found` | Resource does not exist | Invalid `ticket_id` or row hidden by PostgreSQL Row-Level Security (RLS). |
| `422 Unprocessable Entity` | Schema validation failed | Invalid enum value, missing required field, or out-of-bounds string length. |