"""Deterministic ledger queries, subsidiary reconciliation, and invariant verification."""

from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.accounting.chart import (
    BANK_CODE,
    CASH_CODE,
    CUSTOMER_RECEIVABLE_CODE,
    SUPPLIER_PAYABLE_CODE,
)
from app.accounting.types import AccountType, EntryType, PartyType
from app.models.accounting import Account, DailyClosing, JournalEntry, JournalLine, Party

DEBIT_NORMAL_TYPES = frozenset(
    {AccountType.ASSET.value, AccountType.EXPENSE.value, AccountType.CONTRA_INCOME.value}
)


class InvariantViolationError(AssertionError):
    """Raised when a double-entry or subsidiary reconciliation invariant fails."""


def get_account_by_code(db: Session, business_id: int, code: str) -> Account:
    account = db.scalar(
        select(Account).where(Account.business_id == business_id, Account.code == code)
    )
    if account is None:
        raise ValueError(f"Account code {code} not found for business {business_id}")
    return account


def get_party_by_name(
    db: Session, business_id: int, name: str, party_type: PartyType | None = None
) -> Party:
    stmt = select(Party).where(
        Party.business_id == business_id,
        func.lower(Party.name) == name.strip().lower(),
    )
    if party_type is not None:
        stmt = stmt.where(Party.party_type == party_type.value)
    party = db.scalar(stmt)
    if party is None:
        raise ValueError(f"Party '{name}' ({party_type}) not found for business {business_id}")
    return party


def get_account_balance(
    db: Session,
    business_id: int,
    code: str,
    as_of_date: date | None = None,
    *,
    before_date: date | None = None,
) -> int:
    """Return natural-sign balance (paise) for an account.

    If `before_date` is provided, includes OPENING entries (even if dated on `before_date`)
    and all other entries strictly prior to `before_date`.
    """
    account = get_account_by_code(db, business_id, code)
    stmt = (
        select(
            func.coalesce(func.sum(JournalLine.debit), 0),
            func.coalesce(func.sum(JournalLine.credit), 0),
        )
        .join(JournalEntry, JournalLine.journal_entry_id == JournalEntry.id)
        .where(
            JournalLine.business_id == business_id,
            JournalLine.account_id == account.id,
        )
    )
    if as_of_date is not None:
        stmt = stmt.where(JournalEntry.entry_date <= as_of_date)
    if before_date is not None:
        stmt = stmt.where(
            (JournalEntry.entry_date < before_date)
            | (JournalEntry.entry_type == EntryType.OPENING.value)
        )

    total_dr, total_cr = db.execute(stmt).one()
    total_dr = int(total_dr or 0)
    total_cr = int(total_cr or 0)
    if account.account_type in DEBIT_NORMAL_TYPES:
        return total_dr - total_cr
    return total_cr - total_dr


def get_party_balance(
    db: Session, business_id: int, party_id: int, as_of_date: date | None = None
) -> int:
    """Return receivable/payable balance (paise) for a specific customer or supplier."""
    party = db.get(Party, party_id)
    if party is None or party.business_id != business_id:
        raise ValueError(f"Party {party_id} not found for business {business_id}")

    control_code = (
        CUSTOMER_RECEIVABLE_CODE
        if party.party_type == PartyType.CUSTOMER.value
        else SUPPLIER_PAYABLE_CODE
    )
    control_account = get_account_by_code(db, business_id, control_code)

    stmt = (
        select(
            func.coalesce(func.sum(JournalLine.debit), 0),
            func.coalesce(func.sum(JournalLine.credit), 0),
        )
        .join(JournalEntry, JournalLine.journal_entry_id == JournalEntry.id)
        .where(
            JournalLine.business_id == business_id,
            JournalLine.account_id == control_account.id,
            JournalLine.party_id == party_id,
        )
    )
    if as_of_date is not None:
        stmt = stmt.where(JournalEntry.entry_date <= as_of_date)

    total_dr, total_cr = db.execute(stmt).one()
    total_dr = int(total_dr or 0)
    total_cr = int(total_cr or 0)
    if party.party_type == PartyType.CUSTOMER.value:
        return total_dr - total_cr
    return total_cr - total_dr


def get_all_party_balances(
    db: Session,
    business_id: int,
    party_type: PartyType,
    as_of_date: date | None = None,
    *,
    include_inactive: bool = False,
) -> list[dict]:
    stmt = select(Party).where(
        Party.business_id == business_id,
        Party.party_type == party_type.value,
    )
    if not include_inactive:
        stmt = stmt.where(Party.is_active.is_(True))
    parties = db.scalars(stmt.order_by(Party.name)).all()
    return [
        {
            "party_id": p.id,
            "name": p.name,
            "party_type": p.party_type,
            "phone": p.phone,
            "opening_balance": p.opening_balance,
            "balance": get_party_balance(db, business_id, p.id, as_of_date=as_of_date),
        }
        for p in parties
    ]


def get_daily_closing(
    db: Session, business_id: int, closing_date: date
) -> DailyClosing | None:
    return db.scalar(
        select(DailyClosing).where(
            DailyClosing.business_id == business_id,
            DailyClosing.closing_date == closing_date,
        )
    )


def get_control_totals(
    db: Session, business_id: int, as_of_date: date | None = None
) -> dict[str, int]:
    cust_control = get_account_balance(db, business_id, CUSTOMER_RECEIVABLE_CODE, as_of_date)
    sup_control = get_account_balance(db, business_id, SUPPLIER_PAYABLE_CODE, as_of_date)
    cust_sub = sum(
        p["balance"]
        for p in get_all_party_balances(
            db, business_id, PartyType.CUSTOMER, as_of_date, include_inactive=True
        )
    )
    sup_sub = sum(
        p["balance"]
        for p in get_all_party_balances(
            db, business_id, PartyType.SUPPLIER, as_of_date, include_inactive=True
        )
    )
    return {
        "customer_control": cust_control,
        "customer_subsidiary": cust_sub,
        "supplier_control": sup_control,
        "supplier_subsidiary": sup_sub,
    }


def verify_invariants(db: Session, business_id: int) -> None:
    """Assert PRD Section 15.1 invariants across the entire ledger for `business_id`."""
    entries = db.scalars(
        select(JournalEntry).where(JournalEntry.business_id == business_id)
    ).all()

    for entry in entries:
        total_dr = sum(line.debit for line in entry.lines)
        total_cr = sum(line.credit for line in entry.lines)
        if total_dr != total_cr:
            raise InvariantViolationError(
                f"JournalEntry {entry.id} unbalanced: dr={total_dr} cr={total_cr}"
            )
        if total_dr <= 0:
            raise InvariantViolationError(f"JournalEntry {entry.id} has non-positive total")

    totals = get_control_totals(db, business_id)
    if totals["customer_control"] != totals["customer_subsidiary"]:
        raise InvariantViolationError(
            f"Customer control ({totals['customer_control']}) != subsidiary ({totals['customer_subsidiary']})"
        )
    if totals["supplier_control"] != totals["supplier_subsidiary"]:
        raise InvariantViolationError(
            f"Supplier control ({totals['supplier_control']}) != subsidiary ({totals['supplier_subsidiary']})"
        )

    # Cash & Bank balances must equal opening + all posted movements
    for code in (CASH_CODE, BANK_CODE):
        acct = get_account_by_code(db, business_id, code)
        opening_row = db.execute(
            select(
                func.coalesce(func.sum(JournalLine.debit), 0),
                func.coalesce(func.sum(JournalLine.credit), 0),
            )
            .join(JournalEntry, JournalLine.journal_entry_id == JournalEntry.id)
            .where(
                JournalLine.business_id == business_id,
                JournalLine.account_id == acct.id,
                JournalEntry.entry_type == EntryType.OPENING.value,
            )
        ).one()
        movement_row = db.execute(
            select(
                func.coalesce(func.sum(JournalLine.debit), 0),
                func.coalesce(func.sum(JournalLine.credit), 0),
            )
            .join(JournalEntry, JournalLine.journal_entry_id == JournalEntry.id)
            .where(
                JournalLine.business_id == business_id,
                JournalLine.account_id == acct.id,
                JournalEntry.entry_type != EntryType.OPENING.value,
            )
        ).one()
        expected = (int(opening_row[0]) - int(opening_row[1])) + (
            int(movement_row[0]) - int(movement_row[1])
        )
        actual = get_account_balance(db, business_id, code)
        if expected != actual:
            raise InvariantViolationError(
                f"Account {code} mismatch: expected={expected}, actual={actual}"
            )
