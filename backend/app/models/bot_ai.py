from datetime import datetime

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base, utcnow


class ConversationState(Base):
    __tablename__ = "conversation_state"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    business_id: Mapped[int | None] = mapped_column(
        ForeignKey("business.id"), index=True, nullable=True
    )
    chat_id: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    step: Mapped[str] = mapped_column(String(64), nullable=False, default="IDLE")
    flow_type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    collected_data: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )


class AIExtractionLog(Base):
    __tablename__ = "ai_extraction_log"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    business_id: Mapped[int] = mapped_column(ForeignKey("business.id"), index=True, nullable=False)
    chat_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    raw_input: Mapped[str] = mapped_column(Text, nullable=False)
    extracted_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    model_name: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    decision: Mapped[str] = mapped_column(String(30), nullable=False, default="PENDING")
    resulting_txn_id: Mapped[int | None] = mapped_column(
        ForeignKey("transaction.id"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
