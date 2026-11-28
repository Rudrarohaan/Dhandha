"""Overview, Seven Books, Reports, and Daily Closing endpoints."""

from dataclasses import asdict
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.accounting import books_queries
from app.accounting.engine import (
    AccountingError,
    ClosedDayLockedError,
    NegativeSalesNotAcknowledgedError,
    PreviousDayPendingError,
    finalize_daily_closing,
    mark_non_operating_day,
    preview_daily_closing,
    reopen_daily_closing,
)
from app.accounting.types import ClosingStatus, PartyType, TxnType
from app.api.auth_utils import get_current_user
from app.db import get_db
from app.models.accounting import DailyClosing
from app.models.business import Business, User
from app.schemas.api import (
    ClosingFinalizeRequest,
    ClosingPreviewRequest,
    ClosingPreviewResponse,
    ClosingReopenRequest,
    DailyClosingOut,
    NonOperatingDayRequest,
)

router = APIRouter(prefix="/api", tags=["books-closing"])


def _closing_to_out(c: DailyClosing) -> DailyClosingOut:
    return DailyClosingOut(
        id=c.id,
        closing_date=c.closing_date,
        status=ClosingStatus(c.status),
        opening_cash=c.opening_cash,
        opening_bank=c.opening_bank,
        actual_cash=c.actual_cash,
        actual_bank=c.actual_bank,
        derived_cash_sales=c.derived_cash_sales,
        derived_bank_sales=c.derived_bank_sales,
        credit_sales=c.credit_sales,
        customer_refunds=c.customer_refunds,
        net_sales=c.net_sales,
        total_purchases=c.total_purchases,
        total_expenses=c.total_expenses,
        owner_sales_estimate=c.owner_sales_estimate,
        unexplained_variance=c.unexplained_variance,
        flags=c.flags or [],
        ai_explanation=c.ai_explanation,
        negative_acknowledged=c.negative_acknowledged,
        reopened_reason=c.reopened_reason,
    )


@router.get("/overview")
def overview(
    start_date: date = Query(default_factory=date.today),
    end_date: date = Query(default_factory=date.today),
    auth: tuple[User, Business] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _, biz = auth
    return books_queries.get_overview(db, biz.id, start_date, end_date)


@router.get("/books/sales")
def sales_book(
    start_date: date = Query(default_factory=date.today),
    end_date: date = Query(default_factory=date.today),
    auth: tuple[User, Business] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _, biz = auth
    rows = books_queries.get_sales_book(db, biz.id, start_date, end_date)
    return {
        "rows": rows,
        "total_net_sales": sum(r["net_sales"] for r in rows),
        "total_cash_sales": sum(r["cash_sales"] for r in rows),
        "total_bank_sales": sum(r["bank_sales"] for r in rows),
        "total_credit_sales": sum(r["credit_sales"] for r in rows),
    }


@router.get("/books/purchases")
def purchase_book(
    start_date: date | None = None,
    end_date: date | None = None,
    auth: tuple[User, Business] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _, biz = auth
    rows = books_queries.get_transactions_filtered(
        db,
        biz.id,
        start_date=start_date,
        end_date=end_date,
        txn_types=(TxnType.PURCHASE.value,),
    )
    return {
        "rows": rows,
        "total_purchases": sum(r["total_amount"] for r in rows),
        "total_credit": sum(r["credit_amount"] for r in rows),
    }


@router.get("/books/expenses")
def expense_book(
    start_date: date | None = None,
    end_date: date | None = None,
    auth: tuple[User, Business] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _, biz = auth
    rows = books_queries.get_transactions_filtered(
        db,
        biz.id,
        start_date=start_date,
        end_date=end_date,
        txn_types=(TxnType.EXPENSE.value, TxnType.EXPENSE_PAYMENT.value),
    )
    return {
        "rows": rows,
        "total_expenses": sum(
            r["total_amount"] for r in rows if r["txn_type"] == TxnType.EXPENSE.value
        ),
        "total_unpaid": sum(
            r["credit_amount"] for r in rows if r["txn_type"] == TxnType.EXPENSE.value
        ),
    }


@router.get("/books/cash-bank")
def cash_bank_book(
    start_date: date = Query(default_factory=date.today),
    end_date: date = Query(default_factory=date.today),
    auth: tuple[User, Business] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _, biz = auth
    return books_queries.get_cash_bank_book(db, biz.id, start_date, end_date)


@router.get("/books/customer-credit")
def customer_credit_book(
    start_date: date = Query(default_factory=date.today),
    end_date: date = Query(default_factory=date.today),
    auth: tuple[User, Business] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _, biz = auth
    return books_queries.get_party_credit_book(
        db, biz.id, PartyType.CUSTOMER, start_date, end_date
    )


@router.get("/books/supplier-credit")
def supplier_credit_book(
    start_date: date = Query(default_factory=date.today),
    end_date: date = Query(default_factory=date.today),
    auth: tuple[User, Business] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _, biz = auth
    return books_queries.get_party_credit_book(
        db, biz.id, PartyType.SUPPLIER, start_date, end_date
    )


@router.get("/books/capital-other")
def capital_other_book(
    start_date: date = Query(default_factory=date.today),
    end_date: date = Query(default_factory=date.today),
    auth: tuple[User, Business] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _, biz = auth
    return books_queries.get_capital_other_book(db, biz.id, start_date, end_date)


@router.get("/closings", response_model=list[DailyClosingOut])
def list_closings(
    auth: tuple[User, Business] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _, biz = auth
    rows = db.scalars(
        select(DailyClosing)
        .where(DailyClosing.business_id == biz.id)
        .order_by(DailyClosing.closing_date.desc())
    ).all()
    return [_closing_to_out(c) for c in rows]


@router.post("/closings/preview", response_model=ClosingPreviewResponse)
def preview_closing_endpoint(
    req: ClosingPreviewRequest,
    auth: tuple[User, Business] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _, biz = auth
    try:
        preview = preview_daily_closing(
            db,
            biz.id,
            req.closing_date,
            actual_cash=req.actual_cash,
            actual_bank=req.actual_bank,
            owner_sales_estimate=req.owner_sales_estimate,
        )
    except AccountingError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return ClosingPreviewResponse(**asdict(preview))


@router.post("/closings/finalize", response_model=DailyClosingOut)
def finalize_closing_endpoint(
    req: ClosingFinalizeRequest,
    auth: tuple[User, Business] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _, biz = auth
    try:
        closing = finalize_daily_closing(
            db,
            biz.id,
            req.closing_date,
            actual_cash=req.actual_cash,
            actual_bank=req.actual_bank,
            owner_sales_estimate=req.owner_sales_estimate,
            negative_acknowledged=req.negative_acknowledged,
            ai_explanation=req.ai_explanation,
        )
    except PreviousDayPendingError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except NegativeSalesNotAcknowledgedError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except ClosedDayLockedError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except AccountingError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return _closing_to_out(closing)


@router.post("/closings/non-operating", response_model=DailyClosingOut)
def mark_non_operating_endpoint(
    req: NonOperatingDayRequest,
    auth: tuple[User, Business] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _, biz = auth
    try:
        closing = mark_non_operating_day(
            db, biz.id, req.closing_date, reason=req.reason
        )
    except PreviousDayPendingError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except AccountingError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return _closing_to_out(closing)


@router.post("/closings/{closing_date}/reopen", response_model=DailyClosingOut)
def reopen_closing_endpoint(
    closing_date: date,
    req: ClosingReopenRequest,
    auth: tuple[User, Business] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _, biz = auth
    try:
        closing = reopen_daily_closing(
            db, biz.id, closing_date, reason=req.reason
        )
    except AccountingError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return _closing_to_out(closing)
