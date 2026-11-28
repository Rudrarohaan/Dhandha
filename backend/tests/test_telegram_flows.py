"""Telegram bot conversation state, linking, AI confirmation, and voice note tests."""

from datetime import date, timedelta
from types import SimpleNamespace

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.accounting import books
from app.accounting.engine import bootstrap_business, create_party
from app.accounting.types import PartyType
from app.ai.service import transcribe_voice_note
from app.api.auth_utils import hash_password
from app.bot import handlers
from app.db import Base, utcnow
from app.models.accounting import Transaction
from app.models.business import TelegramLink, User
from tests.conftest import rs


class _FakeMessage:
    def __init__(self, text: str = ""):
        self.text = text
        self.replies: list[str] = []

    async def reply_text(self, text: str, **_kwargs):
        self.replies.append(text)


class _FakeCallbackQuery:
    def __init__(self, qid: str, data: str):
        self.id = qid
        self.data = data
        self.edited: list[str] = []
        self.answered = False

    async def answer(self):
        self.answered = True

    async def edit_message_text(self, text: str, **_kwargs):
        self.edited.append(text)


async def test_telegram_link_ai_confirm_and_duplicate_tap(tmp_path, monkeypatch):
    db_file = tmp_path / "tg_bot.db"
    eng = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
    TestSession = sessionmaker(bind=eng, autoflush=False, autocommit=False)
    Base.metadata.create_all(bind=eng)
    monkeypatch.setattr(handlers, "SessionLocal", TestSession)

    with TestSession() as db:
        biz = bootstrap_business(
            db,
            name="TG Kirana",
            owner_name="Owner",
            business_type="Kirana",
            mobile="9800001111",
            start_date=date.today(),
            opening_cash=rs(10_000),
            opening_bank=rs(10_000),
        )
        user = User(
            business_id=biz.id,
            email="tg@example.com",
            password_hash=hash_password("pass1234"),
            role="owner",
        )
        db.add(user)
        db.flush()
        create_party(db, biz.id, "Ramesh", PartyType.SUPPLIER)
        db.add(
            TelegramLink(
                business_id=biz.id,
                user_id=user.id,
                link_code="654321",
                code_expires_at=utcnow() + timedelta(minutes=10),
            )
        )
        db.commit()
        biz_id = biz.id

    # 1. Link chat_id via /link 654321
    link_msg = _FakeMessage("/link 654321")
    link_upd = SimpleNamespace(effective_chat=SimpleNamespace(id=777001), message=link_msg)
    await handlers.cmd_link(link_upd, SimpleNamespace(args=["654321"]))
    assert any("TG Kirana" in r for r in link_msg.replies)

    # 2. Send Hinglish free text -> mocked Gemini extraction -> confirmation card
    def fake_extract(db, business_id, raw_text, chat_id=None, **_kwargs):
        from app.ai.service import extract_transaction

        return extract_transaction(
            db,
            business_id,
            raw_text,
            reference_date=date.today(),
            chat_id=chat_id,
            llm_caller=lambda _p: {
                "txn_type": "PURCHASE",
                "party_name": "Ramesh",
                "total_amount_rupees": "5000",
                "paid_amount_rupees": "2000",
                "payment_mode": "CASH",
                "description": raw_text,
                "confidence": 0.95,
                "missing_fields": [],
            },
        )

    monkeypatch.setattr(handlers, "extract_transaction", fake_extract)

    txt_msg = _FakeMessage("Ramesh se 5000 ka maal liya, 2000 diya")
    txt_upd = SimpleNamespace(effective_chat=SimpleNamespace(id=777001), message=txt_msg)
    await handlers.handle_message(txt_upd, SimpleNamespace())
    assert any("Confirm Entry" in r for r in txt_msg.replies)

    # 3. Tap Confirm twice with same callback query id -> posts ONCE (idempotency!)
    q1 = _FakeCallbackQuery("cb-99", "flow:CONFIRM")
    cb_upd = SimpleNamespace(effective_chat=SimpleNamespace(id=777001), callback_query=q1)
    await handlers.handle_callback(cb_upd, SimpleNamespace())
    await handlers.handle_callback(cb_upd, SimpleNamespace())

    with TestSession() as db:
        txns = db.query(Transaction).filter_by(business_id=biz_id).all()
        assert len(txns) == 1
        assert books.get_account_balance(db, biz_id, "1001") == rs(8_000)
        books.verify_invariants(db, biz_id)


def test_voice_transcription_helper():
    transcript = transcribe_voice_note(
        b"fake-ogg-bytes",
        audio_caller=lambda b, mime: "Bijli bill 500 UPI se diya" if b and mime == "audio/ogg" else "",
    )
    assert transcript == "Bijli bill 500 UPI se diya"
