from datetime import date, datetime

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base, utcnow


class Account(Base):
    __tablename__ = "account"
    __table_args__ = (UniqueConstraint("business_id", "code", name="uq_account_business_code"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    business_id: Mapped[int] = mapped_column(ForeignKey("business.id"), index=True, nullable=False)
    code: Mapped[str] = mapped_column(String(20), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    account_type: Mapped[str] = mapped_column(String(30), nullable=False)
    is_control: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_system: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Party(Base):
    __tablename__ = "party"
    __table_args__ = (
        UniqueConstraint("business_id", "name", "party_type", name="uq_party_biz_name_type"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    business_id: Mapped[int] = mapped_column(ForeignKey("business.id"), index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    party_type: Mapped[str] = mapped_column(String(20), nullable=False)
    phone: Mapped[str | None] = mapped_column(String(30), nullable=True)
    opening_balance: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Transaction(Base):
    __tablename__ = "transaction"
    __table_args__ = (
        UniqueConstraint("business_id", "idempotency_key", name="uq_txn_business_idempotency"),
        CheckConstraint("total_amount >= 0", name="ck_txn_total_non_negative"),
        CheckConstraint("cash_paid_amount >= 0", name="ck_txn_cash_non_negative"),
        CheckConstraint("bank_paid_amount >= 0", name="ck_txn_bank_non_negative"),
        CheckConstraint("non_cash_amount >= 0", name="ck_txn_noncash_non_negative"),
        CheckConstraint("credit_amount >= 0", name="ck_txn_credit_non_negative"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    business_id: Mapped[int] = mapped_column(ForeignKey("business.id"), index=True, nullable=False)
    txn_type: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    txn_date: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    party_id: Mapped[int | None] = mapped_column(ForeignKey("party.id"), index=True, nullable=True)
    expense_category: Mapped[str | None] = mapped_column(String(40), nullable=True)

    total_amount: Mapped[int] = mapped_column(BigInteger, nullable=False)
    cash_paid_amount: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    bank_paid_amount: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    non_cash_amount: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    credit_amount: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)

    payment_mode: Mapped[str] = mapped_column(String(20), nullable=False)
    counter_account_id: Mapped[int | None] = mapped_column(ForeignKey("account.id"), nullable=True)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="POSTED")
    source: Mapped[str] = mapped_column(String(20), nullable=False, default="web")
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    reverses_txn_id: Mapped[int | None] = mapped_column(
        ForeignKey("transaction.id"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class JournalEntry(Base):
    __tablename__ = "journal_entry"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    business_id: Mapped[int] = mapped_column(ForeignKey("business.id"), index=True, nullable=False)
    transaction_id: Mapped[int | None] = mapped_column(
        ForeignKey("transaction.id"), index=True, nullable=True
    )
    daily_closing_id: Mapped[int | None] = mapped_column(
        ForeignKey("daily_closing.id"), index=True, nullable=True
    )
    entry_date: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    entry_type: Mapped[str] = mapped_column(String(30), nullable=False)
    memo: Mapped[str] = mapped_column(Text, nullable=False, default="")
    is_reversed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    lines: Mapped[list["JournalLine"]] = relationship(
        back_populates="entry", cascade="all, delete-orphan"
    )


class JournalLine(Base):
    __tablename__ = "journal_line"
    __table_args__ = (
        CheckConstraint("debit >= 0", name="ck_jline_debit_non_negative"),
        CheckConstraint("credit >= 0", name="ck_jline_credit_non_negative"),
        CheckConstraint(
            "(debit > 0 AND credit = 0) OR (credit > 0 AND debit = 0)",
            name="ck_jline_one_sided",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    business_id: Mapped[int] = mapped_column(ForeignKey("business.id"), index=True, nullable=False)
    journal_entry_id: Mapped[int] = mapped_column(
        ForeignKey("journal_entry.id"), index=True, nullable=False
    )
    account_id: Mapped[int] = mapped_column(ForeignKey("account.id"), index=True, nullable=False)
    party_id: Mapped[int | None] = mapped_column(ForeignKey("party.id"), index=True, nullable=True)
    debit: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    credit: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)

    entry: Mapped[JournalEntry] = relationship(back_populates="lines")


class ReversalLink(Base):
    __tablename__ = "reversal_link"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    business_id: Mapped[int] = mapped_column(ForeignKey("business.id"), index=True, nullable=False)
    original_entry_id: Mapped[int] = mapped_column(
        ForeignKey("journal_entry.id"), unique=True, nullable=False
    )
    reversing_entry_id: Mapped[int] = mapped_column(
        ForeignKey("journal_entry.id"), unique=True, nullable=False
    )
    reason: Mapped[str] = mapped_column(Text, nullable=False, default="")
    reopened_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class DailyClosing(Base):
    __tablename__ = "daily_closing"
    __table_args__ = (
        UniqueConstraint("business_id", "closing_date", name="uq_closing_business_date"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    business_id: Mapped[int] = mapped_column(ForeignKey("business.id"), index=True, nullable=False)
    closing_date: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="PENDING")

    opening_cash: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    opening_bank: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    actual_cash: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    actual_bank: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)

    derived_cash_sales: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    derived_bank_sales: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    credit_sales: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    customer_refunds: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    net_sales: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    total_purchases: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    total_expenses: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)

    owner_sales_estimate: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    unexplained_variance: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    flags: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    ai_explanation: Mapped[str | None] = mapped_column(Text, nullable=True)
    negative_acknowledged: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    reopened_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )
