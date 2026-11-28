"""Shared query functions for Overview and the Seven Books (used by both Web API and Telegram Bot)."""

from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.accounting import books
from app.accounting.chart import (
    BANK_CODE,
    CASH_CODE,
    CUSTOMER_RECEIVABLE_CODE,
    EXPENSE_PAYABLE_CODE,
    SUPPLIER_PAYABLE_CODE,
)
from app.accounting.types import ClosingStatus, PartyType, TxnStatus, TxnType
from app.models.accounting import DailyClosing, Party, Transaction
from app.models.business import Business

_CAPITAL_OTHER_TYPES = (
    TxnType.CAPITAL_INTRODUCED.value,
    TxnType.DRAWINGS.value,
    TxnType.LOAN_RECEIVED.value,
    TxnType.LOAN_REPAYMENT.value,
    TxnType.LOAN_INTEREST.value,
    TxnType.ASSET_PURCHASE.value,
    TxnType.ASSET_SALE.value,
    TxnType.OTHER_RECEIPT.value,
    TxnType.OTHER_PAYMENT.value,
)


def get_overview(
    db: Session, business_id: int, start_date: date, end_date: date
) -> dict:
    """Compute Overview KPIs for [start_date, end_date] and position balances at `end_date`."""
    biz = db.get(Business, business_id)
    if biz is None:
        raise ValueError(f"Business {business_id} not found")

    cash_bal = books.get_account_balance(db, business_id, CASH_CODE, as_of_date=end_date)
    bank_bal = books.get_account_balance(db, business_id, BANK_CODE, as_of_date=end_date)
    customer_outstanding = books.get_account_balance(
        db, business_id, CUSTOMER_RECEIVABLE_CODE, as_of_date=end_date
    )
    supplier_outstanding = books.get_account_balance(
        db, business_id, SUPPLIER_PAYABLE_CODE, as_of_date=end_date
    )
    expense_payable = books.get_account_balance(
        db, business_id, EXPENSE_PAYABLE_CODE, as_of_date=end_date
    )

    txns = db.scalars(
        select(Transaction).where(
            Transaction.business_id == business_id,
            Transaction.txn_date >= start_date,
            Transaction.txn_date <= end_date,
            Transaction.status == TxnStatus.POSTED.value,
        )
    ).all()

    purchases_total = sum(t.total_amount for t in txns if t.txn_type == TxnType.PURCHASE.value)
    expenses_total = sum(
        t.total_amount
        for t in txns
        if t.txn_type in (TxnType.EXPENSE.value, TxnType.LOAN_INTEREST.value, TxnType.OTHER_PAYMENT.value)
    )

    expense_by_category: dict[str, int] = {}
    for t in txns:
        if t.txn_type == TxnType.EXPENSE.value:
            cat = t.expense_category or "OTHER_EXPENSES"
            expense_by_category[cat] = expense_by_category.get(cat, 0) + t.total_amount
        elif t.txn_type in (TxnType.LOAN_INTEREST.value, TxnType.OTHER_PAYMENT.value):
            expense_by_category["OTHER_EXPENSES"] = (
                expense_by_category.get("OTHER_EXPENSES", 0) + t.total_amount
            )

    closings = db.scalars(
        select(DailyClosing)
        .where(
            DailyClosing.business_id == business_id,
            DailyClosing.closing_date >= start_date,
            DailyClosing.closing_date <= end_date,
        )
        .order_by(DailyClosing.closing_date.asc())
    ).all()

    completed_sales = sum(
        c.net_sales for c in closings if c.status == ClosingStatus.COMPLETED.value
    )
    # Include credit sales on unclosed days in the range so live credit sales reflect immediately
    closed_dates = {c.closing_date for c in closings if c.status == ClosingStatus.COMPLETED.value}
    open_day_credit_sales = sum(
        t.credit_amount
        for t in txns
        if t.txn_type == TxnType.CREDIT_SALE.value and t.txn_date not in closed_dates
    )

    # Pending closings from business.start_date up to end_date
    all_closings = {
        c.closing_date: c.status
        for c in db.scalars(
            select(DailyClosing).where(
                DailyClosing.business_id == business_id,
                DailyClosing.closing_date <= end_date,
            )
        ).all()
    }
    pending_dates: list[str] = []
    cursor = biz.start_date
    while cursor <= end_date:
        st = all_closings.get(cursor, ClosingStatus.PENDING.value)
        if st not in (ClosingStatus.COMPLETED.value, ClosingStatus.NON_OPERATING.value):
            pending_dates.append(cursor.isoformat())
        cursor += timedelta(days=1)

    end_closing_status = all_closings.get(end_date, ClosingStatus.PENDING.value)

    trend_30d_start = end_date - timedelta(days=29)
    closings_30d = {
        c.closing_date: c
        for c in db.scalars(
            select(DailyClosing).where(
                DailyClosing.business_id == business_id,
                DailyClosing.closing_date >= trend_30d_start,
                DailyClosing.closing_date <= end_date,
            )
        ).all()
    }
    txns_30d = db.scalars(
        select(Transaction).where(
            Transaction.business_id == business_id,
            Transaction.txn_date >= trend_30d_start,
            Transaction.txn_date <= end_date,
            Transaction.status == TxnStatus.POSTED.value,
            Transaction.txn_type == TxnType.CREDIT_SALE.value,
        )
    ).all()
    open_credit_by_day: dict[date, int] = {}
    for t in txns_30d:
        open_credit_by_day[t.txn_date] = open_credit_by_day.get(t.txn_date, 0) + t.credit_amount

    def _build_daily_series(s_date: date, e_date: date) -> list[dict]:
        pts: list[dict] = []
        d_cur = s_date
        while d_cur <= e_date:
            c = closings_30d.get(d_cur)
            if c is not None and c.status == ClosingStatus.COMPLETED.value:
                pts.append(
                    {
                        "date": d_cur.isoformat(),
                        "net_sales": c.net_sales,
                        "cash_sales": c.derived_cash_sales,
                        "bank_sales": c.derived_bank_sales,
                        "credit_sales": c.credit_sales,
                        "status": c.status,
                    }
                )
            else:
                cred = open_credit_by_day.get(d_cur, 0)
                pts.append(
                    {
                        "date": d_cur.isoformat(),
                        "net_sales": cred,
                        "cash_sales": 0,
                        "bank_sales": 0,
                        "credit_sales": cred,
                        "status": c.status if c else ClosingStatus.PENDING.value,
                    }
                )
            d_cur += timedelta(days=1)
        return pts

    daily_sales_30d = _build_daily_series(trend_30d_start, end_date)

    if start_date >= trend_30d_start and (end_date - start_date).days <= 62:
        sales_trend = _build_daily_series(start_date, end_date)
    else:
        sales_trend = [
            {
                "date": c.closing_date.isoformat(),
                "net_sales": c.net_sales,
                "cash_sales": c.derived_cash_sales,
                "bank_sales": c.derived_bank_sales,
                "credit_sales": c.credit_sales,
                "status": c.status,
            }
            for c in closings
        ]

    return {
        "start_date": start_date.isoformat(),
        "end_date": end_date.isoformat(),
        "sales_total": completed_sales + open_day_credit_sales,
        "purchases_total": purchases_total,
        "expenses_total": expenses_total,
        "cash_balance": cash_bal,
        "bank_balance": bank_bal,
        "combined_balance": cash_bal + bank_bal,
        "customer_outstanding": customer_outstanding,
        "supplier_outstanding": supplier_outstanding,
        "expense_payable": expense_payable,
        "closing_status": end_closing_status,
        "pending_closing_dates": pending_dates,
        "sales_trend": sales_trend,
        "daily_sales_30d": daily_sales_30d,
        "expense_category_summary": [
            {"category": k, "amount": v} for k, v in sorted(expense_by_category.items())
        ],
    }


def get_sales_book(
    db: Session, business_id: int, start_date: date, end_date: date
) -> list[dict]:
    closings = db.scalars(
        select(DailyClosing)
        .where(
            DailyClosing.business_id == business_id,
            DailyClosing.closing_date >= start_date,
            DailyClosing.closing_date <= end_date,
        )
        .order_by(DailyClosing.closing_date.desc())
    ).all()
    return [
        {
            "date": c.closing_date.isoformat(),
            "status": c.status,
            "cash_sales": c.derived_cash_sales,
            "bank_sales": c.derived_bank_sales,
            "credit_sales": c.credit_sales,
            "customer_refunds": c.customer_refunds,
            "net_sales": c.net_sales,
            "flags": c.flags,
        }
        for c in closings
    ]


def get_transactions_filtered(
    db: Session,
    business_id: int,
    *,
    start_date: date | None = None,
    end_date: date | None = None,
    txn_types: tuple[str, ...] | None = None,
    include_reversed: bool = False,
) -> list[dict]:
    stmt = (
        select(Transaction, Party.name)
        .outerjoin(Party, Transaction.party_id == Party.id)
        .where(Transaction.business_id == business_id)
    )
    if start_date is not None:
        stmt = stmt.where(Transaction.txn_date >= start_date)
    if end_date is not None:
        stmt = stmt.where(Transaction.txn_date <= end_date)
    if txn_types is not None:
        stmt = stmt.where(Transaction.txn_type.in_(txn_types))
    if not include_reversed:
        stmt = stmt.where(Transaction.status == TxnStatus.POSTED.value)
    stmt = stmt.order_by(Transaction.txn_date.desc(), Transaction.id.desc())

    rows = db.execute(stmt).all()
    return [
        {
            "id": t.id,
            "txn_type": t.txn_type,
            "txn_date": t.txn_date.isoformat(),
            "party_id": t.party_id,
            "party_name": party_name,
            "expense_category": t.expense_category,
            "total_amount": t.total_amount,
            "cash_paid_amount": t.cash_paid_amount,
            "bank_paid_amount": t.bank_paid_amount,
            "non_cash_amount": t.non_cash_amount,
            "credit_amount": t.credit_amount,
            "payment_mode": t.payment_mode,
            "description": t.description,
            "status": t.status,
            "source": t.source,
            "reverses_txn_id": t.reverses_txn_id,
            "created_at": t.created_at.isoformat(),
        }
        for t, party_name in rows
    ]


def get_cash_bank_book(
    db: Session, business_id: int, start_date: date, end_date: date
) -> dict:
    opening_cash = books.get_account_balance(db, business_id, CASH_CODE, before_date=start_date)
    opening_bank = books.get_account_balance(db, business_id, BANK_CODE, before_date=start_date)
    closing_cash = books.get_account_balance(db, business_id, CASH_CODE, as_of_date=end_date)
    closing_bank = books.get_account_balance(db, business_id, BANK_CODE, as_of_date=end_date)
    movements = get_transactions_filtered(
        db, business_id, start_date=start_date, end_date=end_date
    )
    liquid_movements = [
        m
        for m in movements
        if m["cash_paid_amount"] > 0
        or m["bank_paid_amount"] > 0
        or m["txn_type"] in (TxnType.CASH_TO_BANK.value, TxnType.BANK_TO_CASH.value)
    ]
    return {
        "opening_cash": opening_cash,
        "opening_bank": opening_bank,
        "closing_cash": closing_cash,
        "closing_bank": closing_bank,
        "combined_balance": closing_cash + closing_bank,
        "movements": liquid_movements,
    }


def get_party_credit_book(
    db: Session,
    business_id: int,
    party_type: PartyType,
    start_date: date,
    end_date: date,
) -> dict:
    parties = books.get_all_party_balances(db, business_id, party_type, as_of_date=end_date)
    txn_types = (
        (TxnType.CREDIT_SALE.value, TxnType.CUSTOMER_COLLECTION.value, TxnType.CUSTOMER_REFUND.value)
        if party_type == PartyType.CUSTOMER
        else (TxnType.PURCHASE.value, TxnType.SUPPLIER_PAYMENT.value)
    )
    txns = get_transactions_filtered(
        db, business_id, start_date=start_date, end_date=end_date, txn_types=txn_types
    )
    return {
        "total_outstanding": sum(p["balance"] for p in parties),
        "parties": parties,
        "transactions": txns,
    }


def get_capital_other_book(
    db: Session, business_id: int, start_date: date, end_date: date
) -> dict:
    txns = get_transactions_filtered(
        db,
        business_id,
        start_date=start_date,
        end_date=end_date,
        txn_types=_CAPITAL_OTHER_TYPES,
    )
    return {
        "capital_balance": books.get_account_balance(db, business_id, "3001", as_of_date=end_date),
        "drawings_balance": books.get_account_balance(db, business_id, "3002", as_of_date=end_date),
        "loans_balance": books.get_account_balance(db, business_id, "2100", as_of_date=end_date),
        "fixed_assets_balance": books.get_account_balance(
            db, business_id, "1200", as_of_date=end_date
        ),
        "transactions": txns,
    }
