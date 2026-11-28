# Business Saathi (Aurathon 26-27 Build)

AI-assisted double-entry bookkeeping for small Indian kirana stores, built to **PRD v1.1**.

## Architecture

- **Backend (`backend/`)**: Single Python + FastAPI service hosting:
  - Deterministic double-entry accounting & daily closing engine (`app/accounting/`)
  - REST API (`app/api/`)
  - `python-telegram-bot` (`app/bot/`) with `conversation_state` persistence
  - Gemini structured JSON extraction & closing explanation (`app/ai/`)
  - SQLAlchemy 2.0 ORM + Alembic (SQLite locally, PostgreSQL-compatible via `DATABASE_URL`)
- **Frontend (`frontend/`)**: Next.js + TypeScript + Tailwind dashboard (P1).

## Core Accounting Guarantees

- **Integer paise everywhere** (`BIGINT` in DB, `int` in Python) — zero floating-point money arithmetic.
- **Append-only journal**: edits create linked reversing entries + new entries (`reversal_link`).
- **Idempotency**: `UNIQUE(business_id, idempotency_key)` guarantees replays post once.
- **AI never posts**: Gemini extracts fields or explains already-computed figures; only explicit human confirmation calls `post_transaction`.
- **Partially paid credit sales**: Stored with `total_amount`, `cash_paid_amount`/`bank_paid_amount`, and `credit_amount`. Only `credit_amount` posts to `Customer Receivable / Sales` mid-day; the counter payment is captured in closing cash/bank reconciliation so it is never double-counted.

## Setup & Running Tests

1. Install Python 3.11+ (or `uv`):
   ```powershell
   cd backend
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -e ".[dev]"
   ```
2. Run the P0 test suite (Worked Examples 1–9, Invariants, Closing Workflow, AI Extraction, API):
   ```powershell
   pytest -v
   ```
3. Seed the 14-day demo shop (`demo@businesssaathi.in` / `demo1234`) and start the FastAPI + Telegram server:
   ```powershell
   copy .env.example .env
   python -m app.seed
   uvicorn app.main:app --reload
   ```
