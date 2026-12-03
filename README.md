<div align="center">

# SupportFlow

**A Full-Stack Multi-Tenant Customer Support & Ticket Operations Platform**

[![Production CD](https://github.com/<your-github-username>/supportflow_fullstack_service/actions/workflows/cd-production.yml/badge.svg)](https://github.com/<your-github-username>/supportflow_fullstack_service/actions/workflows/cd-production.yml)
[![Python 3.13](https://img.shields.io/badge/Python-3.13-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![React 19](https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=black)](https://react.dev/)
[![TypeScript / Vite](https://img.shields.io/badge/Vite-6-646CFF?logo=vite&logoColor=white)](https://vitejs.dev/)
[![PostgreSQL / Supabase](https://img.shields.io/badge/Supabase-PostgreSQL-3ECF8E?logo=supabase&logoColor=white)](https://supabase.com/)
[![Docker](https://img.shields.io/badge/Docker-Containerized-2496ED?logo=docker&logoColor=white)](https://www.docker.com/)

[**Live Demo**](https://<your-vercel-app>.vercel.app) · [**API Health & Docs**](https://<your-render-api>.onrender.com/docs) · [**Architecture**](#system-architecture) · [**Local Setup**](#local-development-setup) · [**Engineering Decisions**](#key-technical-decisions)

</div>

---

## Overview

**SupportFlow** is a production-ready customer support ticketing and SLA operations platform engineered to bridge the gap between frontend user workflows, asynchronous background processing, and secure relational persistence.

Built from the ground up with **FastAPI**, **React (Vite)**, **Supabase (PostgreSQL + Auth)**, and **Docker**, the system enforces strict JWT-based authentication, webhook signature verification, automated background scheduling, and a zero-trust GitHub Actions CI/CD pipeline that gates every production release behind **87 automated backend tests** and frontend build checks.

### Core Capabilities
* **End-to-End Ticket Lifecycle Management:** Create, triage, assign, filter, and resolve support tickets with structured priority tiers, status transitions, and audit-ready state updates.
* **JWT & Role-Based Access Control:** Stateless authentication powered by Supabase Auth and verified at the FastAPI boundary via `PyJWT`, isolating user sessions and protected administrative endpoints.
* **Background SLA & Task Scheduling:** Non-blocking asynchronous job execution using `APScheduler` (`AsyncIOScheduler`) integrated directly into FastAPI's lifespan context for automated follow-ups and periodic maintenance.
* **Inbound Webhook Ingestion:** Cryptographically validated webhook endpoints (`WEBHOOK_SECRET`) for ingesting external events without exposing internal database credentials.
* **Automated Quality-Gated CI/CD:** Merging into `main` triggers GitHub Actions to run all 87 `pytest` tests and `Vitest` + `Vite` production builds before deploying containers to **Render** and static edge assets to **Vercel**.

---

## System Architecture

```mermaid
flowchart LR
    subgraph Client["Client & Edge Layer (Vercel)"]
        UI["React + Vite SPA<br/>(SPA Rewrites & Security Headers)"]
    end

    subgraph Cloud["Backend Container Host (Render)"]
        API["FastAPI Application<br/>(Uvicorn + Python 3.13)"]
        SCHED["APScheduler<br/>(Async Background Jobs)"]
        AUTH["JWT & Webhook<br/>Verification Middleware"]
        API --- SCHED
        API --- AUTH
    end

    subgraph Data["Managed Data & Auth Layer (Supabase)"]
        SB_AUTH["Supabase Auth<br/>(JWT Issuer)"]
        PG[("PostgreSQL Database<br/>(Pooled via psycopg3)")]
    end

    subgraph CICD["Automated CI/CD (GitHub Actions)"]
        TEST["Pre-Deploy Gate<br/>(87 Pytest + Vitest + Build)"]
        HOOK["Encrypted Secrets &<br/>Deploy Hooks"]
        TEST --> HOOK
    end

    UI -- "HTTPS REST API + Bearer JWT" --> API
    UI -- "Auth Session" --> SB_AUTH
    API -- "Async Connection Pool" --> PG
    AUTH -. "Verify Token" .-> SB_AUTH
    HOOK -. "Trigger Container Build" .-> Cloud
    HOOK -. "Deploy Prebuilt Bundle" .-> Client