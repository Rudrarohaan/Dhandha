"""Seed a realistic 14-day demo kirana shop (PRD Section 13)."""

from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.accounting import books
from app.accounting.engine import (
    PostTransactionCmd,
    bootstrap_business,
    create_party,
    finalize_daily_closing,
    post_transaction,
)
from app.accounting.types import ExpenseCategory, PartyType, PaymentMode, TxnType
from app.api.auth_utils import hash_password
from app.db import Base, SessionLocal, engine
from app.models.business import Business, User


def _rs(rupees: int) -> int:
    return rupees * 100


def seed_demo_shop(db: Session, end_day: date | None = None) -> Business:
    existing = db.scalar(select(User).where(User.email == "demo@businesssaathi.in"))
    if existing is not None:
        biz = db.get(Business, existing.business_id)
        assert biz is not None
        return biz

    today = end_day or date.today()
    start_day = today - timedelta(days=13)

    biz = bootstrap_business(
        db,
        name="Laxmi Kirana & General Store",
        owner_name="Raghav Sharma",
        business_type="Kirana",
        mobile="9876543210",
        start_date=start_day,
        opening_cash=_rs(12_000),
        opening_bank=_rs(35_000),
        customer_openings=[("Sita Devi", _rs(1_500)), ("Mohan Verma", _rs(800))],
        supplier_openings=[("Gupta Wholesale", _rs(4_000)), ("Ramesh Traders", _rs(2_500))],
        opening_loans=_rs(20_000),
    )

    user = User(
        business_id=biz.id,
        email="demo@businesssaathi.in",
        password_hash=hash_password("demo1234"),
        role="owner",
    )
    db.add(user)
    db.commit()

    sita = books.get_party_by_name(db, biz.id, "Sita Devi", PartyType.CUSTOMER)
    mohan = books.get_party_by_name(db, biz.id, "Mohan Verma", PartyType.CUSTOMER)
    gupta = books.get_party_by_name(db, biz.id, "Gupta Wholesale", PartyType.SUPPLIER)
    ramesh = books.get_party_by_name(db, biz.id, "Ramesh Traders", PartyType.SUPPLIER)
    anita = create_party(db, biz.id, "Anita Sharma", PartyType.CUSTOMER)

    cash_bal = _rs(12_000)
    bank_bal = _rs(35_000)

    # Close Days 0..12 (leave Day 13 = `today` open for live demo!)
    for offset in range(13):
        d = start_day + timedelta(days=offset)
        cash_delta = 0
        bank_delta = 0

        # Regular purchase every even day
        if offset % 2 == 0:
            post_transaction(
                db,
                biz.id,
                PostTransactionCmd(
                    txn_type=TxnType.PURCHASE,
                    txn_date=d,
                    total_amount=_rs(6_000),
                    payment_mode=PaymentMode.CASH,
                    cash_paid_amount=_rs(3_500),
                    party_id=ramesh.id,
                    description="Grocery & pulses restock",
                    source="seed",
                    idempotency_key=f"seed-pur-{offset}",
                ),
            )
            cash_delta -= _rs(3_500)

        # Daily small packaging/cleaning expense
        post_transaction(
            db,
            biz.id,
            PostTransactionCmd(
                txn_type=TxnType.EXPENSE,
                txn_date=d,
                total_amount=_rs(250),
                payment_mode=PaymentMode.CASH,
                cash_paid_amount=_rs(250),
                expense_category=ExpenseCategory.PACKAGING,
                description="Carry bags & packing tape",
                source="seed",
                idempotency_key=f"seed-exp-{offset}",
            ),
        )
        cash_delta -= _rs(250)

        if offset == 1:
            post_transaction(
                db,
                biz.id,
                PostTransactionCmd(
                    txn_type=TxnType.CUSTOMER_COLLECTION,
                    txn_date=d,
                    total_amount=_rs(1_500),
                    payment_mode=PaymentMode.CASH,
                    cash_paid_amount=_rs(1_500),
                    party_id=sita.id,
                    description="Sita Devi cleared opening dues",
                    source="seed",
                    idempotency_key="seed-sita-col",
                ),
            )
            cash_delta += _rs(1_500)

        if offset == 3:
            post_transaction(
                db,
                biz.id,
                PostTransactionCmd(
                    txn_type=TxnType.SUPPLIER_PAYMENT,
                    txn_date=d,
                    total_amount=_rs(4_000),
                    payment_mode=PaymentMode.UPI,
                    bank_paid_amount=_rs(4_000),
                    party_id=gupta.id,
                    description="Paid Gupta Wholesale via UPI",
                    source="seed",
                    idempotency_key="seed-gupta-pay",
                ),
            )
            bank_delta -= _rs(4_000)

        if offset == 5:
            post_transaction(
                db,
                biz.id,
                PostTransactionCmd(
                    txn_type=TxnType.EXPENSE,
                    txn_date=d,
                    total_amount=_rs(1_800),
                    payment_mode=PaymentMode.UPI,
                    bank_paid_amount=_rs(1_800),
                    expense_category=ExpenseCategory.ELECTRICITY,
                    description="Monthly electricity bill",
                    source="seed",
                    idempotency_key="seed-elec",
                ),
            )
            bank_delta -= _rs(1_800)

        if offset == 7:
            post_transaction(
                db,
                biz.id,
                PostTransactionCmd(
                    txn_type=TxnType.CREDIT_SALE,
                    txn_date=d,
                    total_amount=_rs(5_000),
                    payment_mode=PaymentMode.CASH,
                    cash_paid_amount=_rs(2_000),
                    party_id=mohan.id,
                    description="Monthly ration (2,000 paid, 3,000 credit)",
                    source="seed",
                    idempotency_key="seed-mohan-partial",
                ),
            )

        if offset == 10:
            post_transaction(
                db,
                biz.id,
                PostTransactionCmd(
                    txn_type=TxnType.CREDIT_SALE,
                    txn_date=d,
                    total_amount=_rs(1_600),
                    payment_mode=PaymentMode.CREDIT,
                    party_id=anita.id,
                    description="Dry fruits & oil on credit",
                    source="seed",
                    idempotency_key="seed-anita-credit",
                ),
            )

        # Simulate realistic daily cash (~7k-9k) + UPI (~3k-4.5k) sales
        cash_sales = _rs(7_500 + (offset % 4) * 500)
        bank_sales = _rs(3_200 + (offset % 3) * 400)
        cash_bal = cash_bal + cash_delta + cash_sales
        bank_bal = bank_bal + bank_delta + bank_sales

        finalize_daily_closing(
            db,
            biz.id,
            d,
            actual_cash=cash_bal,
            actual_bank=bank_bal,
            ai_explanation=f"Closed cleanly on {d.isoformat()}.",
        )

    books.verify_invariants(db, biz.id)
    return biz


if __name__ == "__main__":
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as session:
        b = seed_demo_shop(session)
        print(f"Seeded demo shop '{b.name}' (id={b.id}) starting {b.start_date}")
