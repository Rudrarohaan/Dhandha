"""Single FastAPI service hosting Accounting API and python-telegram-bot (PRD Section 5)."""

from contextlib import asynccontextmanager
import logging
import os

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import OperationalError, ProgrammingError
from telegram import Update

from app.api import ai_routes, auth, books_closing, transactions
from app.bot.handlers import build_telegram_application
from app.config import settings
from app.db import Base, engine, is_ephemeral_vercel_db, resolve_configured_database_url
import app.models  # noqa: F401

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.db_startup_error = None
    if is_ephemeral_vercel_db():
        app.state.db_startup_error = (
            "Persistent DATABASE_URL is not configured on Vercel; ephemeral SQLite cannot persist accounts across serverless requests."
        )
    else:
        try:
            if os.environ.get("VERCEL"):
                try:
                    with engine.connect() as conn:
                        conn.execute(text('SELECT 1 FROM "user" LIMIT 1'))
                except ProgrammingError:
                    Base.metadata.create_all(bind=engine)
            else:
                Base.metadata.create_all(bind=engine)
        except Exception as exc:
            logger.exception("Database startup check failed")
            app.state.db_startup_error = f"{type(exc).__name__}: {exc}"

    tg_app = build_telegram_application()
    app.state.telegram_app = tg_app

    if tg_app is not None:
        try:
            await tg_app.initialize()
            await tg_app.start()
            if settings.telegram_mode == "polling" and tg_app.updater is not None:
                if os.environ.get("VERCEL"):
                    logger.warning(
                        "Skipping Telegram polling on Vercel serverless; use TELEGRAM_MODE=webhook"
                    )
                else:
                    await tg_app.updater.start_polling(drop_pending_updates=True)
            elif settings.telegram_mode == "webhook" and settings.telegram_webhook_url:
                await tg_app.bot.set_webhook(url=settings.telegram_webhook_url)
            logger.info("Telegram bot started in %s mode", settings.telegram_mode)
        except Exception:
            logger.exception("Telegram startup initialization failed; continuing API startup")

    try:
        yield
    finally:
        if tg_app is not None:
            try:
                if tg_app.updater is not None and tg_app.updater.running:
                    await tg_app.updater.stop()
                await tg_app.stop()
                await tg_app.shutdown()
            except Exception:
                logger.exception("Telegram shutdown encountered an error")


app = FastAPI(title=settings.app_name, version="1.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def require_persistent_db_on_vercel(request: Request, call_next):
    if request.url.path.startswith("/api/") and is_ephemeral_vercel_db():
        return JSONResponse(
            status_code=503,
            content={
                "detail": (
                    "Persistent database is not configured on Vercel. Add DATABASE_URL "
                    "(PostgreSQL / Supabase Session or Transaction Pooler URI) in Vercel "
                    "Environment Variables and redeploy."
                )
            },
        )
    return await call_next(request)


app.include_router(auth.router)
app.include_router(transactions.router)
app.include_router(books_closing.router)
app.include_router(ai_routes.router)


@app.exception_handler(OperationalError)
async def handle_db_operational_error(_request: Request, exc: OperationalError):
    logger.exception("Database OperationalError")
    msg = str(exc.orig) if getattr(exc, "orig", None) else str(exc)
    hint = (
        " If running on Vercel, use an IPv4-compatible PostgreSQL URL (e.g. Supabase Session/Transaction Pooler host on port 5432/6543, not direct db.*.supabase.co)."
        if os.environ.get("VERCEL")
        else ""
    )
    return JSONResponse(
        status_code=503,
        content={"detail": f"Database connection error: {msg}{hint}"},
    )


@app.exception_handler(Exception)
async def handle_unexpected_error(_request: Request, exc: Exception):
    logger.exception("Unhandled server exception")
    return JSONResponse(
        status_code=500,
        content={"detail": f"Server error ({type(exc).__name__}): {exc}"},
    )


@app.get("/health")
def health(request: Request):
    db_err = getattr(request.app.state, "db_startup_error", None)
    resolved = resolve_configured_database_url()
    db_backend = (
        "unconfigured_vercel_sqlite"
        if is_ephemeral_vercel_db()
        else ("sqlite" if resolved.startswith("sqlite") else "postgresql")
    )
    return {
        "status": "degraded" if db_err else "ok",
        "app": settings.app_name,
        "database_backend": db_backend,
        "db_startup_error": db_err,
    }


@app.post("/telegram/webhook")
async def telegram_webhook(request: Request):
    tg_app = getattr(request.app.state, "telegram_app", None)
    if tg_app is None:
        return {"status": "disabled"}
    data = await request.json()
    update = Update.de_json(data, tg_app.bot)
    await tg_app.process_update(update)
    return {"status": "ok"}
