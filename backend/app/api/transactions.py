"""Parties and Transaction CRUD (append-only posting, reversal, and edit)."""

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.accounting import books, books_queries
from app.accounting.engine import (
    AccountingError,
    ClosedDayLockedError,
    PostTransactionCmd,
    create_party,
    edit_transaction,
    post_transaction,
    reverse_transaction,
)
from app.accounting.types import PartyType
from app.api.auth_utils import get_current_user
from app.db import get_db
from app.models.accounting import JournalLine, Party, Transaction
from app.models.business import Business, User
from app.schemas.api import (
    PartyCreate,
    PartyOut,
    PartyUpdate,
    TransactionCreate,
    TransactionEditRequest,
    TransactionOut,
    TransactionReverseRequest,
)

router = APIRouter(prefix="/api", tags=["parties-transactions"])


def _txn_to_out(db: Session, t) -> TransactionOut:
    party_name = None
    if t.party_id is not None:
        party = db.get(Party, t.party_id)
        party_name = party.name if party else None
    return TransactionOut(
        id=t.id,
        txn_type=t.txn_type,
        txn_date=t.txn_date.isoformat(),
        party_id=t.party_id,
        party_name=party_name,
        expense_category=t.expense_category,
        total_amount=t.total_amount,
        cash_paid_amount=t.cash_paid_amount,
        bank_paid_amount=t.bank_paid_amount,
        non_cash_amount=t.non_cash_amount,
        credit_amount=t.credit_amount,
        payment_mode=t.payment_mode,
        description=t.description,
        status=t.status,
        source=t.source,
        reverses_txn_id=t.reverses_txn_id,
        created_at=t.created_at.isoformat(),
    )


def _cmd_from_req(req: TransactionCreate) -> PostTransactionCmd:
    return PostTransactionCmd(
        txn_type=req.txn_type,
        txn_date=req.txn_date,
        total_amount=req.total_amount,
        payment_mode=req.payment_mode,
        cash_paid_amount=req.cash_paid_amount,
        bank_paid_amount=req.bank_paid_amount,
        non_cash_amount=req.non_cash_amount,
        party_id=req.party_id,
        expense_category=req.expense_category,
        counter_account_code=req.counter_account_code,
        description=req.description,
        source=req.source,
        idempotency_key=req.idempotency_key,
    )


@router.get("/parties", response_model=list[PartyOut])
def list_parties(
    party_type: PartyType | None = None,
    as_of: date | None = None,
    auth: tuple[User, Business] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _, biz = auth
    results: list[PartyOut] = []
    types_to_fetch = [party_type] if party_type else [PartyType.CUSTOMER, PartyType.SUPPLIER]
    for pt in types_to_fetch:
        for item in books.get_all_party_balances(db, biz.id, pt, as_of_date=as_of):
            results.append(PartyOut(**item))
    return results


@router.post("/parties", response_model=PartyOut, status_code=status.HTTP_201_CREATED)
def add_party(
    req: PartyCreate,
    auth: tuple[User, Business] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _, biz = auth
    existing = db.scalar(
        select(Party).where(
            Party.business_id == biz.id,
            Party.name == req.name.strip(),
            Party.party_type == req.party_type.value,
        )
    )
    if existing is not None:
        if existing.is_active:
            raise HTTPException(status_code=409, detail="Party with this name and type already exists")
        if req.opening_balance > 0:
            raise HTTPException(
                status_code=409,
                detail="Archived party exists; reactivate with 0 opening balance",
            )
        existing.is_active = True
        if req.phone is not None:
            existing.phone = req.phone
        db.commit()
        db.refresh(existing)
        return PartyOut(
            party_id=existing.id,
            name=existing.name,
            party_type=existing.party_type,
            phone=existing.phone,
            opening_balance=existing.opening_balance,
            balance=books.get_party_balance(db, biz.id, existing.id),
        )
    try:
        party = create_party(
            db,
            biz.id,
            req.name,
            req.party_type,
            opening_balance=req.opening_balance,
            phone=req.phone,
        )
    except AccountingError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return PartyOut(
        party_id=party.id,
        name=party.name,
        party_type=party.party_type,
        phone=party.phone,
        opening_balance=party.opening_balance,
        balance=books.get_party_balance(db, biz.id, party.id),
    )


@router.patch("/parties/{party_id}", response_model=PartyOut)
def update_party(
    party_id: int,
    req: PartyUpdate,
    auth: tuple[User, Business] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _, biz = auth
    party = db.get(Party, party_id)
    if party is None or party.business_id != biz.id or not party.is_active:
        raise HTTPException(status_code=404, detail="Party not found")

    if req.name is not None:
        new_name = req.name.strip()
        conflict = db.scalar(
            select(Party).where(
                Party.business_id == biz.id,
                Party.name == new_name,
                Party.party_type == party.party_type,
                Party.id != party.id,
            )
        )
        if conflict is not None:
            raise HTTPException(status_code=409, detail="Another party with this name already exists")
        party.name = new_name

    if req.phone is not None:
        party.phone = req.phone.strip() or None

    db.commit()
    db.refresh(party)
    return PartyOut(
        party_id=party.id,
        name=party.name,
        party_type=party.party_type,
        phone=party.phone,
        opening_balance=party.opening_balance,
        balance=books.get_party_balance(db, biz.id, party.id),
    )


@router.delete("/parties/{party_id}")
def delete_party(
    party_id: int,
    auth: tuple[User, Business] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _, biz = auth
    party = db.get(Party, party_id)
    if party is None or party.business_id != biz.id or not party.is_active:
        raise HTTPException(status_code=404, detail="Party not found")

    balance = books.get_party_balance(db, biz.id, party.id)
    if balance != 0:
        raise HTTPException(
            status_code=409,
            detail="Cannot delete party while dues are pending. Clear all dues to ₹0 first.",
        )

    has_txns = db.scalar(
        select(Transaction.id).where(
            Transaction.business_id == biz.id, Transaction.party_id == party.id
        )
    )
    has_lines = db.scalar(
        select(JournalLine.id).where(
            JournalLine.business_id == biz.id, JournalLine.party_id == party.id
        )
    )
    if has_txns is None and has_lines is None:
        db.delete(party)
    else:
        # Preserve historical ledger integrity while removing from active list
        party.is_active = False

    db.commit()
    return {"status": "deleted", "party_id": party_id}


@router.get("/transactions", response_model=list[TransactionOut])
def list_transactions(
    start_date: date | None = None,
    end_date: date | None = None,
    txn_type: str | None = None,
    include_reversed: bool = Query(default=False),
    auth: tuple[User, Business] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _, biz = auth
    txn_types = (txn_type,) if txn_type else None
    rows = books_queries.get_transactions_filtered(
        db,
        biz.id,
        start_date=start_date,
        end_date=end_date,
        txn_types=txn_types,
        include_reversed=include_reversed,
    )
    return [TransactionOut(**r) for r in rows]


@router.post("/transactions", response_model=TransactionOut, status_code=status.HTTP_201_CREATED)
def create_transaction(
    req: TransactionCreate,
    auth: tuple[User, Business] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _, biz = auth
    try:
        txn = post_transaction(db, biz.id, _cmd_from_req(req))
    except ClosedDayLockedError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except AccountingError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return _txn_to_out(db, txn)


@router.post("/transactions/{txn_id}/reverse", response_model=TransactionOut)
def reverse_txn_endpoint(
    txn_id: int,
    req: TransactionReverseRequest,
    auth: tuple[User, Business] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _, biz = auth
    try:
        rev = reverse_transaction(
            db,
            biz.id,
            txn_id,
            idempotency_key=req.idempotency_key,
            reason=req.reason,
            source="web",
        )
    except ClosedDayLockedError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except AccountingError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return _txn_to_out(db, rev)


@router.post("/transactions/{txn_id}/edit", response_model=TransactionOut)
def edit_txn_endpoint(
    txn_id: int,
    req: TransactionEditRequest,
    auth: tuple[User, Business] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _, biz = auth
    try:
        _, new_txn = edit_transaction(
            db,
            biz.id,
            txn_id,
            _cmd_from_req(req.new_transaction),
            reason=req.reason,
        )
    except ClosedDayLockedError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except AccountingError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return _txn_to_out(db, new_txn)
