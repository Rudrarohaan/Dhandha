# Business Saathi (Aurathon 26-27 Build)

AI-assisted double-entry bookkeeping for small Indian kirana stores, built to **PRD v1.1**.

## Architecture

- **Backend (`backend/`)**: Single Python + FastAPI service hosting:
  - Deterministic double-entry accounting & daily closing engine (`app/accounting/`)
  - REST API (`app/api/`)
  - `python-telegram-bot` (`app/bot/`) with `conversation_state` persistence & voice-note input
  - Gemini structured JSON extraction, audio transcription, & closing explanation (`app/ai/`)
  - SQLAlchemy 2.0 ORM + Alembic migrations (SQLite locally, PostgreSQL-compatible via `DATABASE_URL`)
- **Frontend (`frontend/`)**: Next.js 15 + TypeScript + Tailwind CSS dashboard covering Overview, Transactions, all Seven Books, Daily Closing, Reports, Onboarding Wizard, and Business Settings.

## Core Accounting Guarantees

- **Integer paise everywhere** (`BIGINT` in DB, `int` in Python) — zero floating-point money arithmetic.
- **Append-only journal**: edits create linked reversing entries + new entries (`reversal_link`).
- **Idempotency**: `UNIQUE(business_id, idempotency_key)` guarantees replays post once.
- **AI never posts**: Gemini extracts fields or explains already-computed figures; only explicit human confirmation calls `post_transaction`.
- **Partially paid credit sales**: Stored with `total_amount`, `cash_paid_amount`/`bank_paid_amount`, and `credit_amount`. Only `credit_amount` posts to `Customer Receivable / Sales` mid-day; the counter payment is captured in closing cash/bank reconciliation so it is never double-counted.
- **CA Master Formula Cross-Check**: Daily Closing computes Net Sales via per-account Cash & Bank/UPI reconciliation and cross-checks it identically against the CA Total-Debtors/Creditors/Liquid Master Formula (`Closing Cash & Bank + Total Purchases (excl. NON_CASH) + Drawings + Cash/Bank Expense Outflows + Fixed Assets Purchased + Loan Repaid & Interest + Closing Receivables + Opening Payables - Opening Cash & Bank - Capital Introduced - Loans Taken - Other Cash/UPI Inflows - Opening Receivables - Closing Payables`).

## Setup & Running Locally

### 1. Backend
```powershell
cd backend
copy .env.example .env   # add GEMINI_API_KEY and TELEGRAM_BOT_TOKEN if running live
.\.venv\Scripts\alembic.exe upgrade head
.\.venv\Scripts\python.exe -m app.seed
.\.venv\Scripts\uvicorn.exe app.main:app --reload --port 8000
```

### 2. Frontend
```powershell
cd frontend
copy .env.local.example .env.local
npm install
npm run dev
```
Open `http://localhost:3000` and click **Fill Demo Shop Credentials** (`demo@businesssaathi.in` / `demo1234`).

### 3. Automated Tests & Lint
```powershell
cd backend
.\.venv\Scripts\ruff.exe check app tests
.\.venv\Scripts\pytest.exe -v
```

## 5-Minute CA Judge Demo Checklist (PRD Section 1 Success Criteria)

1. **Hinglish -> Confirmation -> All Books Update**: Send `"Ramesh se 5000 ka maal liya, 2000 cash diya"` in Telegram (or the Web AI quick-extract bar), review the confirmation card, tap **Confirm**, and observe **Purchase Book**, **Cash & Bank Book**, and **Supplier Credit Book** update from that single entry.
2. **Partially Paid Credit Sale**: Open **Customer Credit Book** / **Transactions** for **Mohan Verma** (`₹5,000` sale, `₹2,000` counter + `₹3,000` receivable) and show that only `₹3,000` hits `Customer Receivable / Sales` mid-day while `₹2,000` reconciles via closing cash.
3. **Daily Closing Derivation**: Close today's open register with actual cash/UPI counts, confirm the unrecorded-outflow safeguard check, optionally enter an owner sales estimate, and verify derived cash/UPI sales + Net Sales.
4. **Telegram & Web Parity**: Check **Overview** in Telegram (`Sales Summary` / `View Books`) and Web side-by-side — both query the same API/DB and show identical paise-accurate numbers.
5. **Append-Only Auditability & Idempotency**: Edit or reverse an entry in **Transactions** (or reopen a closed day in **Reports**) to show `reversal_link` preservation instead of silent overwrites.
