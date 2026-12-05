"""Single FastAPI service hosting Accounting API and python-telegram-bot (PRD Section 5)."""

from contextlib import asynccontextmanager
import logging
import os

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from telegram import Update

from app.api import ai_routes, auth, books_closing, transactions
from app.bot.handlers import build_telegram_application
from app.config import settings
from app.db import Base, engine
import app.models  # noqa: F401

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    tg_app = build_telegram_application()
    app.state.telegram_app = tg_app

    if tg_app is not None:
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

    try:
        yield
    finally:
        if tg_app is not None:
            if tg_app.updater is not None and tg_app.updater.running:
                await tg_app.updater.stop()
            await tg_app.stop()
            await tg_app.shutdown()


app = FastAPI(title=settings.app_name, version="1.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(transactions.router)
app.include_router(books_closing.router)
app.include_router(ai_routes.router)


@app.get("/health")
def health():
    return {"status": "ok", "app": settings.app_name}


@app.post("/telegram/webhook")
async def telegram_webhook(request: Request):
    tg_app = getattr(request.app.state, "telegram_app", None)
    if tg_app is None:
        return {"status": "disabled"}
    data = await request.json()
    update = Update.de_json(data, tg_app.bot)
    await tg_app.process_update(update)
    return {"status": "ok"}
