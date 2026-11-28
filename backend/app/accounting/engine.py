"""Deterministic double-entry posting and daily closing engine (PRD Sections 7 & 8)."""

from dataclasses import dataclass, field
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.accounting import books
from app.accounting.chart import (
    BANK_CODE,
    CAPITAL_CODE,
    CASH_BANK_VARIANCE_CODE,
    CASH_CODE,
    CUSTOMER_RECEIVABLE_CODE,
    DEFAULT_CHART_OF_ACCOUNTS,
    DRAWINGS_CODE,
    EXPENSE_CATEGORY_TO_CODE,
    EXPENSE_PAYABLE_CODE,
    FIXED_ASSETS_CODE,
    LOANS_CODE,
    NON_CASH_COUNTER_CODES,
    OTHER_EXPENSES_CODE,
    OTHER_INCOME_CODE,
    PURCHASES_CODE,
    SALES_CODE,
    SALES_REFUNDS_CODE,
    SUPPLIER_PAYABLE_CODE,
)
from app.accounting.types import (
    ClosingFlag,
    ClosingStatus,
    EntryType,
    ExpenseCategory,
    PartyType,
    PaymentMode,
    TxnStatus,
    TxnType,
)
from app.db import utcnow
from app.models.accounting import (
    Account,
    DailyClosing,
    JournalEntry,
    JournalLine,
    Party,
    ReversalLink,
    Transaction,
)
from app.models.business import Business


class AccountingError(ValueError):
    """Base domain error for accounting rules."""


class ClosedDayLockedError(AccountingError):
    """Raised when attempting to modify a closed or non-operating day."""


class PreviousDayPendingError(AccountingError):
    """Raised when trying to close a day while an earlier operating day is unclosed."""


class NegativeSalesNotAcknowledgedError(AccountingError):
    """Raised when net sales <= 0 or derived liquid sales < 0 without acknowledgement."""


@dataclass(frozen=True)
class PostTransactionCmd:
    txn_type: TxnType
    txn_date: date
    total_amount: int
    payment_mode: PaymentMode
    cash_paid_amount: int = 0
    bank_paid_amount: int = 0
    non_cash_amount: int = 0
    party_id: int | None = None
    expense_category: ExpenseCategory | None = None
    counter_account_code: str | None = None
    description: str = ""
    source: str = "web"
    idempotency_key: str = ""


@dataclass(frozen=True)
class ClosingPreview:
    closing_date: date
    opening_cash: int
    opening_bank: int
    opening_combined: int
    actual_cash: int
    actual_bank: int
    closing_combined: int
    total_payments: int
    non_sales_receipts: int
    derived_cash_sales: int
    derived_bank_sales: int
    derived_cash_and_bank_sales: int
    unpaid_credit_sales: int
    customer_refunds: int
    net_sales: int
    total_purchases: int
    total_expenses: int
    owner_sales_estimate: int | None
    unexplained_variance: int | None
    flags: list[ClosingFlag] = field(default_factory=list)
    master_formula: dict[str, int] = field(default_factory=dict)


_OUTFLOW_TYPES = frozenset(
    {
        TxnType.PURCHASE.value,
        TxnType.EXPENSE.value,
        TxnType.SUPPLIER_PAYMENT.value,
        TxnType.EXPENSE_PAYMENT.value,
        TxnType.CUSTOMER_REFUND.value,
        TxnType.DRAWINGS.value,
        TxnType.LOAN_REPAYMENT.value,
        TxnType.LOAN_INTEREST.value,
        TxnType.ASSET_PURCHASE.value,
        TxnType.OTHER_PAYMENT.value,
    }
)

_NON_SALES_RECEIPT_TYPES = frozenset(
    {
        TxnType.CUSTOMER_COLLECTION.value,
        TxnType.CAPITAL_INTRODUCED.value,
        TxnType.LOAN_RECEIVED.value,
        TxnType.ASSET_SALE.value,
        TxnType.OTHER_RECEIPT.value,
    }
)


def _require_int_paise(value: int, field_name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise AccountingError(f"{field_name} must be integer paise (got {type(value).__name__})")
    if value < 0:
        raise AccountingError(f"{field_name} cannot be negative")
    return value


def _add_line(
    db: Session,
    business_id: int,
    entry: JournalEntry,
    account_code: str,
    debit: int = 0,
    credit: int = 0,
    party_id: int | None = None,
) -> None:
    if debit == 0 and credit == 0:
        return
    acct = books.get_account_by_code(db, business_id, account_code)
    entry.lines.append(
        JournalLine(
            business_id=business_id,
            account_id=acct.id,
            party_id=party_id,
            debit=debit,
            credit=credit,
        )
    )


def _validate_balanced(entry: JournalEntry) -> None:
    dr = sum(line.debit for line in entry.lines)
    cr = sum(line.credit for line in entry.lines)
    if dr != cr or dr <= 0:
        raise AccountingError(f"Unbalanced journal entry: dr={dr}, cr={cr}")


def bootstrap_business(
    db: Session,
    *,
    name: str,
    owner_name: str,
    business_type: str,
    mobile: str,
    start_date: date,
    opening_cash: int,
    opening_bank: int,
    customer_openings: list[tuple[str, int]] | None = None,
    supplier_openings: list[tuple[str, int]] | None = None,
    opening_loans: int = 0,
    anomaly_threshold_pct: int = 40,
) -> Business:
    """Create a business, chart of accounts, opening parties, and balanced opening journal entry."""
    _require_int_paise(opening_cash, "opening_cash")
    _require_int_paise(opening_bank, "opening_bank")
    _require_int_paise(opening_loans, "opening_loans")

    biz = Business(
        name=name.strip(),
        owner_name=owner_name.strip(),
        business_type=business_type.strip() or "Kirana",
        mobile=mobile.strip(),
        language="en",
        start_date=start_date,
        anomaly_threshold_pct=anomaly_threshold_pct,
    )
    db.add(biz)
    db.flush()

    for spec in DEFAULT_CHART_OF_ACCOUNTS:
        db.add(
            Account(
                business_id=biz.id,
                code=spec.code,
                name=spec.name,
                account_type=spec.account_type.value,
                is_control=spec.is_control,
                is_system=True,
            )
        )
    db.flush()

    cust_total = 0
    sup_total = 0
    cust_parties: list[tuple[Party, int]] = []
    sup_parties: list[tuple[Party, int]] = []

    for p_name, bal in customer_openings or []:
        _require_int_paise(bal, f"customer opening ({p_name})")
        party = create_party(
            db, biz.id, p_name, PartyType.CUSTOMER, opening_balance=bal, _post_opening=False
        )
        cust_total += bal
        if bal > 0:
            cust_parties.append((party, bal))

    for p_name, bal in supplier_openings or []:
        _require_int_paise(bal, f"supplier opening ({p_name})")
        party = create_party(
            db, biz.id, p_name, PartyType.SUPPLIER, opening_balance=bal, _post_opening=False
        )
        sup_total += bal
        if bal > 0:
            sup_parties.append((party, bal))

    opening_capital = opening_cash + opening_bank + cust_total - sup_total - opening_loans
    has_any_nonzero = (
        opening_cash > 0
        or opening_bank > 0
        or cust_total > 0
        or sup_total > 0
        or opening_loans > 0
    )

    if has_any_nonzero:
        entry = JournalEntry(
            business_id=biz.id,
            entry_date=start_date,
            entry_type=EntryType.OPENING.value,
            memo="Opening balances",
        )
        _add_line(db, biz.id, entry, CASH_CODE, debit=opening_cash)
        _add_line(db, biz.id, entry, BANK_CODE, debit=opening_bank)
        for party, bal in cust_parties:
            _add_line(db, biz.id, entry, CUSTOMER_RECEIVABLE_CODE, debit=bal, party_id=party.id)
        for party, bal in sup_parties:
            _add_line(db, biz.id, entry, SUPPLIER_PAYABLE_CODE, credit=bal, party_id=party.id)
        _add_line(db, biz.id, entry, LOANS_CODE, credit=opening_loans)
        if opening_capital > 0:
            _add_line(db, biz.id, entry, CAPITAL_CODE, credit=opening_capital)
        elif opening_capital < 0:
            _add_line(db, biz.id, entry, CAPITAL_CODE, debit=abs(opening_capital))
        _validate_balanced(entry)
        db.add(entry)

    db.commit()
    db.refresh(biz)
    return biz


def create_party(
    db: Session,
    business_id: int,
    name: str,
    party_type: PartyType,
    opening_balance: int = 0,
    phone: str | None = None,
    *,
    _post_opening: bool = True,
) -> Party:
    _require_int_paise(opening_balance, "opening_balance")
    party = Party(
        business_id=business_id,
        name=name.strip(),
        party_type=party_type.value,
        phone=phone,
        opening_balance=opening_balance,
    )
    db.add(party)
    db.flush()

    if _post_opening and opening_balance > 0:
        biz = db.get(Business, business_id)
        if biz is None:
            raise AccountingError(f"Business {business_id} not found")
        entry = JournalEntry(
            business_id=business_id,
            entry_date=biz.start_date,
            entry_type=EntryType.OPENING.value,
            memo=f"Opening balance for {party.name}",
        )
        if party_type == PartyType.CUSTOMER:
            _add_line(
                db,
                business_id,
                entry,
                CUSTOMER_RECEIVABLE_CODE,
                debit=opening_balance,
                party_id=party.id,
            )
            _add_line(db, business_id, entry, CAPITAL_CODE, credit=opening_balance)
        else:
            _add_line(db, business_id, entry, CAPITAL_CODE, debit=opening_balance)
            _add_line(
                db,
                business_id,
                entry,
                SUPPLIER_PAYABLE_CODE,
                credit=opening_balance,
                party_id=party.id,
            )
        _validate_balanced(entry)
        db.add(entry)

    db.commit()
    db.refresh(party)
    return party


def _ensure_day_editable(db: Session, business_id: int, txn_date: date) -> None:
    biz = db.get(Business, business_id)
    if biz is None:
        raise AccountingError(f"Business {business_id} not found")
    if txn_date < biz.start_date:
        raise AccountingError(
            f"Transaction date {txn_date} is before bookkeeping start date {biz.start_date}"
        )
    closing = books.get_daily_closing(db, business_id, txn_date)
    if closing and closing.status in (
        ClosingStatus.COMPLETED.value,
        ClosingStatus.NON_OPERATING.value,
    ):
        raise ClosedDayLockedError(
            f"Date {txn_date} is {closing.status}. Reopen the day explicitly before editing."
        )


def _validate_and_normalize_cmd(
    db: Session, business_id: int, cmd: PostTransactionCmd
) -> tuple[int, int, int, int, int | None]:
    if not cmd.idempotency_key or not cmd.idempotency_key.strip():
        raise AccountingError("idempotency_key is required")

    total = _require_int_paise(cmd.total_amount, "total_amount")
    if total <= 0:
        raise AccountingError("total_amount must be > 0")
    cash = _require_int_paise(cmd.cash_paid_amount, "cash_paid_amount")
    bank = _require_int_paise(cmd.bank_paid_amount, "bank_paid_amount")
    non_cash = _require_int_paise(cmd.non_cash_amount, "non_cash_amount")

    # Normalize convenience for single-mode commands where caller leaves cash/bank=0?
    # Require explicit cash/bank/non_cash except for transfers where CASH_TO_BANK/BANK_TO_CASH can default.
    if cmd.txn_type in (TxnType.CASH_TO_BANK, TxnType.BANK_TO_CASH) and cash == 0 and bank == 0:
        if cmd.txn_type == TxnType.CASH_TO_BANK:
            cash = total
        else:
            bank = total

    paid_sum = cash + bank + non_cash
    if paid_sum > total:
        raise AccountingError(
            f"Paid amounts ({paid_sum}) exceed total_amount ({total})"
        )
    credit = total - paid_sum

    if cmd.payment_mode == PaymentMode.NON_CASH:
        if non_cash != total or cash != 0 or bank != 0:
            raise AccountingError("NON_CASH payment mode requires non_cash_amount == total_amount")
        if cmd.counter_account_code not in NON_CASH_COUNTER_CODES:
            raise AccountingError(
                f"NON_CASH requires counter_account_code in {sorted(NON_CASH_COUNTER_CODES)}"
            )
    elif non_cash > 0:
        raise AccountingError("non_cash_amount > 0 is only valid with PaymentMode.NON_CASH")

    counter_account_id: int | None = None
    if cmd.counter_account_code:
        counter_account_id = books.get_account_by_code(
            db, business_id, cmd.counter_account_code
        ).id

    # Validate party role when provided or required
    if cmd.txn_type in (TxnType.SUPPLIER_PAYMENT, TxnType.CREDIT_SALE, TxnType.CUSTOMER_COLLECTION):
        if cmd.party_id is None:
            raise AccountingError(f"{cmd.txn_type.value} requires party_id")
    if cmd.txn_type == TxnType.PURCHASE and credit > 0 and cmd.party_id is None:
        raise AccountingError("Credit purchase requires supplier party_id")

    if cmd.party_id is not None:
        party = db.get(Party, cmd.party_id)
        if party is None or party.business_id != business_id:
            raise AccountingError(f"Party {cmd.party_id} not found")
        if cmd.txn_type in (TxnType.PURCHASE, TxnType.SUPPLIER_PAYMENT):
            if party.party_type != PartyType.SUPPLIER.value:
                raise AccountingError("Expected a SUPPLIER party")
        elif cmd.txn_type in (TxnType.CREDIT_SALE, TxnType.CUSTOMER_COLLECTION):
            if party.party_type != PartyType.CUSTOMER.value:
                raise AccountingError("Expected a CUSTOMER party")

    if cmd.txn_type == TxnType.EXPENSE and cmd.expense_category is None:
        raise AccountingError("EXPENSE requires expense_category")

    if cmd.txn_type == TxnType.CREDIT_SALE and credit <= 0:
        raise AccountingError(
            "CREDIT_SALE must have unpaid credit_amount > 0 (full cash/UPI sales are derived at closing)"
        )

    if cmd.txn_type not in (
        TxnType.PURCHASE,
        TxnType.EXPENSE,
        TxnType.CREDIT_SALE,
    ) and credit != 0:
        raise AccountingError(f"{cmd.txn_type.value} cannot have an unpaid credit_amount")

    return total, cash, bank, credit, counter_account_id


def _build_lines_for_txn(
    db: Session,
    business_id: int,
    entry: JournalEntry,
    cmd: PostTransactionCmd,
    total: int,
    cash: int,
    bank: int,
    non_cash: int,
    credit: int,
) -> None:
    t = cmd.txn_type
    if t == TxnType.PURCHASE:
        _add_line(db, business_id, entry, PURCHASES_CODE, debit=total)
        _add_line(db, business_id, entry, CASH_CODE, credit=cash)
        _add_line(db, business_id, entry, BANK_CODE, credit=bank)
        if non_cash > 0 and cmd.counter_account_code:
            _add_line(db, business_id, entry, cmd.counter_account_code, credit=non_cash)
        _add_line(db, business_id, entry, SUPPLIER_PAYABLE_CODE, credit=credit, party_id=cmd.party_id)

    elif t == TxnType.EXPENSE:
        assert cmd.expense_category is not None
        exp_code = EXPENSE_CATEGORY_TO_CODE[cmd.expense_category]
        _add_line(db, business_id, entry, exp_code, debit=total)
        _add_line(db, business_id, entry, CASH_CODE, credit=cash)
        _add_line(db, business_id, entry, BANK_CODE, credit=bank)
        if non_cash > 0 and cmd.counter_account_code:
            _add_line(db, business_id, entry, cmd.counter_account_code, credit=non_cash)
        _add_line(db, business_id, entry, EXPENSE_PAYABLE_CODE, credit=credit)

    elif t == TxnType.SUPPLIER_PAYMENT:
        _add_line(db, business_id, entry, SUPPLIER_PAYABLE_CODE, debit=total, party_id=cmd.party_id)
        _add_line(db, business_id, entry, CASH_CODE, credit=cash)
        _add_line(db, business_id, entry, BANK_CODE, credit=bank)

    elif t == TxnType.EXPENSE_PAYMENT:
        _add_line(db, business_id, entry, EXPENSE_PAYABLE_CODE, debit=total)
        _add_line(db, business_id, entry, CASH_CODE, credit=cash)
        _add_line(db, business_id, entry, BANK_CODE, credit=bank)

    elif t == TxnType.CREDIT_SALE:
        # Only the unpaid credit portion posts immediately; any counter payment is captured at closing.
        _add_line(
            db, business_id, entry, CUSTOMER_RECEIVABLE_CODE, debit=credit, party_id=cmd.party_id
        )
        _add_line(db, business_id, entry, SALES_CODE, credit=credit)

    elif t == TxnType.CUSTOMER_COLLECTION:
        _add_line(db, business_id, entry, CASH_CODE, debit=cash)
        _add_line(db, business_id, entry, BANK_CODE, debit=bank)
        _add_line(
            db, business_id, entry, CUSTOMER_RECEIVABLE_CODE, credit=total, party_id=cmd.party_id
        )

    elif t == TxnType.CASH_TO_BANK:
        _add_line(db, business_id, entry, BANK_CODE, debit=total)
        _add_line(db, business_id, entry, CASH_CODE, credit=total)

    elif t == TxnType.BANK_TO_CASH:
        _add_line(db, business_id, entry, CASH_CODE, debit=total)
        _add_line(db, business_id, entry, BANK_CODE, credit=total)

    elif t == TxnType.CUSTOMER_REFUND:
        _add_line(db, business_id, entry, SALES_REFUNDS_CODE, debit=total)
        _add_line(db, business_id, entry, CASH_CODE, credit=cash)
        _add_line(db, business_id, entry, BANK_CODE, credit=bank)

    elif t == TxnType.CAPITAL_INTRODUCED:
        _add_line(db, business_id, entry, CASH_CODE, debit=cash)
        _add_line(db, business_id, entry, BANK_CODE, debit=bank)
        _add_line(db, business_id, entry, CAPITAL_CODE, credit=total)

    elif t == TxnType.DRAWINGS:
        _add_line(db, business_id, entry, DRAWINGS_CODE, debit=total)
        _add_line(db, business_id, entry, CASH_CODE, credit=cash)
        _add_line(db, business_id, entry, BANK_CODE, credit=bank)

    elif t == TxnType.LOAN_RECEIVED:
        _add_line(db, business_id, entry, CASH_CODE, debit=cash)
        _add_line(db, business_id, entry, BANK_CODE, debit=bank)
        _add_line(db, business_id, entry, LOANS_CODE, credit=total)

    elif t == TxnType.LOAN_REPAYMENT:
        _add_line(db, business_id, entry, LOANS_CODE, debit=total)
        _add_line(db, business_id, entry, CASH_CODE, credit=cash)
        _add_line(db, business_id, entry, BANK_CODE, credit=bank)

    elif t == TxnType.LOAN_INTEREST:
        _add_line(db, business_id, entry, OTHER_EXPENSES_CODE, debit=total)
        _add_line(db, business_id, entry, CASH_CODE, credit=cash)
        _add_line(db, business_id, entry, BANK_CODE, credit=bank)

    elif t == TxnType.ASSET_PURCHASE:
        _add_line(db, business_id, entry, FIXED_ASSETS_CODE, debit=total)
        _add_line(db, business_id, entry, CASH_CODE, credit=cash)
        _add_line(db, business_id, entry, BANK_CODE, credit=bank)
        if non_cash > 0 and cmd.counter_account_code:
            _add_line(db, business_id, entry, cmd.counter_account_code, credit=non_cash)

    elif t == TxnType.ASSET_SALE:
        _add_line(db, business_id, entry, CASH_CODE, debit=cash)
        _add_line(db, business_id, entry, BANK_CODE, debit=bank)
        _add_line(db, business_id, entry, FIXED_ASSETS_CODE, credit=total)

    elif t == TxnType.OTHER_RECEIPT:
        _add_line(db, business_id, entry, CASH_CODE, debit=cash)
        _add_line(db, business_id, entry, BANK_CODE, debit=bank)
        _add_line(db, business_id, entry, OTHER_INCOME_CODE, credit=total)

    elif t == TxnType.OTHER_PAYMENT:
        _add_line(db, business_id, entry, OTHER_EXPENSES_CODE, debit=total)
        _add_line(db, business_id, entry, CASH_CODE, credit=cash)
        _add_line(db, business_id, entry, BANK_CODE, credit=bank)

    else:
        raise AccountingError(f"Unsupported txn_type: {t}")


def post_transaction(db: Session, business_id: int, cmd: PostTransactionCmd) -> Transaction:
    """Validate, enforce idempotency, and post a transaction + balanced double-entry journal."""
    existing = db.scalar(
        select(Transaction).where(
            Transaction.business_id == business_id,
            Transaction.idempotency_key == cmd.idempotency_key,
        )
    )
    if existing is not None:
        return existing

    _ensure_day_editable(db, business_id, cmd.txn_date)
    total, cash, bank, credit, counter_account_id = _validate_and_normalize_cmd(
        db, business_id, cmd
    )
    non_cash = cmd.non_cash_amount

    txn = Transaction(
        business_id=business_id,
        txn_type=cmd.txn_type.value,
        txn_date=cmd.txn_date,
        party_id=cmd.party_id,
        expense_category=cmd.expense_category.value if cmd.expense_category else None,
        total_amount=total,
        cash_paid_amount=cash,
        bank_paid_amount=bank,
        non_cash_amount=non_cash,
        credit_amount=credit,
        payment_mode=cmd.payment_mode.value,
        counter_account_id=counter_account_id,
        description=cmd.description.strip(),
        status=TxnStatus.POSTED.value,
        source=cmd.source,
        idempotency_key=cmd.idempotency_key.strip(),
    )
    db.add(txn)
    db.flush()

    entry = JournalEntry(
        business_id=business_id,
        transaction_id=txn.id,
        entry_date=cmd.txn_date,
        entry_type=EntryType.TRANSACTION.value,
        memo=cmd.description.strip() or cmd.txn_type.value,
    )
    _build_lines_for_txn(db, business_id, entry, cmd, total, cash, bank, non_cash, credit)
    _validate_balanced(entry)
    db.add(entry)
    db.commit()
    db.refresh(txn)
    return txn


def _reverse_journal_entry(
    db: Session,
    business_id: int,
    original_entry: JournalEntry,
    reason: str,
    *,
    reopened_date: date | None = None,
) -> JournalEntry:
    if original_entry.is_reversed:
        raise AccountingError(f"JournalEntry {original_entry.id} is already reversed")

    reversing = JournalEntry(
        business_id=business_id,
        transaction_id=original_entry.transaction_id,
        daily_closing_id=original_entry.daily_closing_id,
        entry_date=original_entry.entry_date,
        entry_type=EntryType.REVERSAL.value,
        memo=f"Reversal: {reason}",
    )
    for line in original_entry.lines:
        reversing.lines.append(
            JournalLine(
                business_id=business_id,
                account_id=line.account_id,
                party_id=line.party_id,
                debit=line.credit,
                credit=line.debit,
            )
        )
    _validate_balanced(reversing)
    original_entry.is_reversed = True
    db.add(reversing)
    db.flush()

    db.add(
        ReversalLink(
            business_id=business_id,
            original_entry_id=original_entry.id,
            reversing_entry_id=reversing.id,
            reason=reason,
            reopened_date=reopened_date,
        )
    )
    return reversing


def reverse_transaction(
    db: Session,
    business_id: int,
    txn_id: int,
    *,
    idempotency_key: str,
    reason: str = "User reversal",
    source: str = "web",
) -> Transaction:
    """Append-only reversal of an existing transaction (must be on an open/reopened day)."""
    existing_rev = db.scalar(
        select(Transaction).where(
            Transaction.business_id == business_id,
            Transaction.idempotency_key == idempotency_key,
        )
    )
    if existing_rev is not None:
        return existing_rev

    orig = db.get(Transaction, txn_id)
    if orig is None or orig.business_id != business_id:
        raise AccountingError(f"Transaction {txn_id} not found")
    if orig.status == TxnStatus.REVERSED.value:
        raise AccountingError(f"Transaction {txn_id} is already reversed")

    _ensure_day_editable(db, business_id, orig.txn_date)

    orig_entry = db.scalar(
        select(JournalEntry).where(
            JournalEntry.business_id == business_id,
            JournalEntry.transaction_id == orig.id,
            JournalEntry.entry_type == EntryType.TRANSACTION.value,
        )
    )
    if orig_entry is None:
        raise AccountingError(f"Original journal entry missing for transaction {orig.id}")

    rev_txn = Transaction(
        business_id=business_id,
        txn_type=orig.txn_type,
        txn_date=orig.txn_date,
        party_id=orig.party_id,
        expense_category=orig.expense_category,
        total_amount=orig.total_amount,
        cash_paid_amount=orig.cash_paid_amount,
        bank_paid_amount=orig.bank_paid_amount,
        non_cash_amount=orig.non_cash_amount,
        credit_amount=orig.credit_amount,
        payment_mode=orig.payment_mode,
        counter_account_id=orig.counter_account_id,
        description=f"REVERSAL: {reason}",
        status=TxnStatus.REVERSED.value,
        source=source,
        idempotency_key=idempotency_key,
        reverses_txn_id=orig.id,
    )
    orig.status = TxnStatus.REVERSED.value
    db.add(rev_txn)
    db.flush()

    _reverse_journal_entry(db, business_id, orig_entry, reason=reason)
    db.commit()
    db.refresh(rev_txn)
    return rev_txn


def edit_transaction(
    db: Session,
    business_id: int,
    txn_id: int,
    new_cmd: PostTransactionCmd,
    *,
    reason: str = "Correction",
) -> tuple[Transaction, Transaction]:
    """Edit an existing transaction via append-only reversal + new transaction."""
    rev_txn = reverse_transaction(
        db,
        business_id,
        txn_id,
        idempotency_key=f"{new_cmd.idempotency_key}::rev",
        reason=reason,
        source=new_cmd.source,
    )
    new_txn = post_transaction(db, business_id, new_cmd)
    return rev_txn, new_txn


def _compute_anomaly_flag(
    db: Session, business_id: int, closing_date: date, net_sales: int, threshold_pct: int
) -> list[ClosingFlag]:
    completed = db.scalars(
        select(DailyClosing)
        .where(
            DailyClosing.business_id == business_id,
            DailyClosing.closing_date < closing_date,
            DailyClosing.status == ClosingStatus.COMPLETED.value,
        )
        .order_by(DailyClosing.closing_date.desc())
    ).all()

    same_weekday = [c.net_sales for c in completed if c.closing_date.weekday() == closing_date.weekday()]
    baseline_samples: list[int] = []
    if len(same_weekday) >= 2:
        baseline_samples = same_weekday[:7]
    elif len(completed) >= 3:
        baseline_samples = [c.net_sales for c in completed[:7]]

    if not baseline_samples:
        return []

    avg_sales = sum(baseline_samples) // len(baseline_samples)
    if avg_sales <= 0:
        return []

    diff = net_sales - avg_sales
    if abs(diff) * 100 > avg_sales * threshold_pct:
        return [ClosingFlag.ANOMALY_HIGH if diff > 0 else ClosingFlag.ANOMALY_LOW]
    return []


def preview_daily_closing(
    db: Session,
    business_id: int,
    closing_date: date,
    *,
    actual_cash: int,
    actual_bank: int,
    owner_sales_estimate: int | None = None,
) -> ClosingPreview:
    """Compute derived sales and reconciliation safeguards without modifying state."""
    _require_int_paise(actual_cash, "actual_cash")
    _require_int_paise(actual_bank, "actual_bank")
    if owner_sales_estimate is not None:
        _require_int_paise(owner_sales_estimate, "owner_sales_estimate")

    biz = db.get(Business, business_id)
    if biz is None:
        raise AccountingError(f"Business {business_id} not found")
    if closing_date < biz.start_date:
        raise AccountingError("closing_date is before bookkeeping start date")

    opening_cash = books.get_account_balance(db, business_id, CASH_CODE, before_date=closing_date)
    opening_bank = books.get_account_balance(db, business_id, BANK_CODE, before_date=closing_date)
    opening_combined = opening_cash + opening_bank
    closing_combined = actual_cash + actual_bank

    opening_receivables = books.get_account_balance(
        db, business_id, CUSTOMER_RECEIVABLE_CODE, before_date=closing_date
    )
    closing_receivables = books.get_account_balance(
        db, business_id, CUSTOMER_RECEIVABLE_CODE, as_of_date=closing_date
    )
    opening_payables = books.get_account_balance(
        db, business_id, SUPPLIER_PAYABLE_CODE, before_date=closing_date
    )
    closing_payables = books.get_account_balance(
        db, business_id, SUPPLIER_PAYABLE_CODE, as_of_date=closing_date
    )

    day_txns = db.scalars(
        select(Transaction).where(
            Transaction.business_id == business_id,
            Transaction.txn_date == closing_date,
            Transaction.status == TxnStatus.POSTED.value,
        )
    ).all()

    cash_outflows = 0
    bank_outflows = 0
    non_sales_cash_inflows = 0
    non_sales_bank_inflows = 0
    cash_to_bank = 0
    bank_to_cash = 0
    unpaid_credit_sales = 0
    customer_refunds = 0
    total_purchases = 0
    total_expenses = 0

    # CA Master Formula components (adjusted to Business Saathi's chart of accounts)
    purchases_excl_non_cash = 0
    drawings_cash_bank = 0
    cash_bank_expense_outflows = 0
    fixed_assets_purchased = 0
    loan_repaid_and_interest = 0
    capital_introduced = 0
    loans_taken = 0
    other_cash_inflows = 0

    for txn in day_txns:
        liquid_amt = txn.cash_paid_amount + txn.bank_paid_amount
        if txn.txn_type in _OUTFLOW_TYPES:
            cash_outflows += txn.cash_paid_amount
            bank_outflows += txn.bank_paid_amount
        elif txn.txn_type in _NON_SALES_RECEIPT_TYPES:
            non_sales_cash_inflows += txn.cash_paid_amount
            non_sales_bank_inflows += txn.bank_paid_amount
        elif txn.txn_type == TxnType.CASH_TO_BANK.value:
            cash_to_bank += txn.total_amount
        elif txn.txn_type == TxnType.BANK_TO_CASH.value:
            bank_to_cash += txn.total_amount
        elif txn.txn_type == TxnType.CREDIT_SALE.value:
            unpaid_credit_sales += txn.credit_amount

        if txn.txn_type == TxnType.CUSTOMER_REFUND.value:
            customer_refunds += txn.total_amount
        if txn.txn_type == TxnType.PURCHASE.value:
            total_purchases += txn.total_amount
            if txn.payment_mode != PaymentMode.NON_CASH.value:
                purchases_excl_non_cash += txn.total_amount
        if txn.txn_type in (
            TxnType.EXPENSE.value,
            TxnType.LOAN_INTEREST.value,
            TxnType.OTHER_PAYMENT.value,
        ):
            total_expenses += txn.total_amount

        if txn.txn_type == TxnType.DRAWINGS.value:
            drawings_cash_bank += liquid_amt
        elif txn.txn_type in (
            TxnType.EXPENSE.value,
            TxnType.EXPENSE_PAYMENT.value,
            TxnType.OTHER_PAYMENT.value,
        ):
            cash_bank_expense_outflows += liquid_amt
        elif txn.txn_type == TxnType.ASSET_PURCHASE.value:
            fixed_assets_purchased += liquid_amt
        elif txn.txn_type in (TxnType.LOAN_REPAYMENT.value, TxnType.LOAN_INTEREST.value):
            loan_repaid_and_interest += liquid_amt
        elif txn.txn_type == TxnType.CAPITAL_INTRODUCED.value:
            capital_introduced += liquid_amt
        elif txn.txn_type == TxnType.LOAN_RECEIVED.value:
            loans_taken += liquid_amt
        elif txn.txn_type in (TxnType.ASSET_SALE.value, TxnType.OTHER_RECEIPT.value):
            other_cash_inflows += liquid_amt

    total_payments = cash_outflows + bank_outflows
    non_sales_receipts = non_sales_cash_inflows + non_sales_bank_inflows

    derived_cash_sales = (
        (actual_cash - opening_cash)
        + cash_outflows
        - non_sales_cash_inflows
        + cash_to_bank
        - bank_to_cash
    )
    derived_bank_sales = (
        (actual_bank - opening_bank)
        + bank_outflows
        - non_sales_bank_inflows
        + bank_to_cash
        - cash_to_bank
    )
    derived_cash_and_bank_sales = derived_cash_sales + derived_bank_sales
    net_sales = derived_cash_and_bank_sales + unpaid_credit_sales - customer_refunds

    master_net_sales = (
        closing_combined
        + purchases_excl_non_cash
        + drawings_cash_bank
        + cash_bank_expense_outflows
        + fixed_assets_purchased
        + loan_repaid_and_interest
        + closing_receivables
        + opening_payables
        - opening_combined
        - capital_introduced
        - loans_taken
        - other_cash_inflows
        - opening_receivables
        - closing_payables
    )
    master_formula = {
        "closing_combined": closing_combined,
        "purchases_excl_non_cash": purchases_excl_non_cash,
        "drawings_cash_bank": drawings_cash_bank,
        "cash_bank_expense_outflows": cash_bank_expense_outflows,
        "fixed_assets_purchased": fixed_assets_purchased,
        "loan_repaid_and_interest": loan_repaid_and_interest,
        "closing_receivables": closing_receivables,
        "opening_payables": opening_payables,
        "opening_combined": opening_combined,
        "capital_introduced": capital_introduced,
        "loans_taken": loans_taken,
        "other_cash_inflows": other_cash_inflows,
        "opening_receivables": opening_receivables,
        "closing_payables": closing_payables,
        "net_sales": master_net_sales,
    }

    flags: list[ClosingFlag] = []
    if net_sales <= 0 or derived_cash_and_bank_sales < 0:
        flags.append(ClosingFlag.NEGATIVE_OR_ZERO_SALES)
    if derived_cash_sales < 0:
        flags.append(ClosingFlag.NEGATIVE_CASH_SPLIT)
    if derived_bank_sales < 0:
        flags.append(ClosingFlag.NEGATIVE_BANK_SPLIT)
    flags.extend(
        _compute_anomaly_flag(db, business_id, closing_date, net_sales, biz.anomaly_threshold_pct)
    )

    unexplained_variance: int | None = None
    if owner_sales_estimate is not None:
        unexplained_variance = net_sales - owner_sales_estimate
        if unexplained_variance != 0:
            flags.append(ClosingFlag.UNEXPLAINED_ESTIMATE_GAP)

    return ClosingPreview(
        closing_date=closing_date,
        opening_cash=opening_cash,
        opening_bank=opening_bank,
        opening_combined=opening_combined,
        actual_cash=actual_cash,
        actual_bank=actual_bank,
        closing_combined=closing_combined,
        total_payments=total_payments,
        non_sales_receipts=non_sales_receipts,
        derived_cash_sales=derived_cash_sales,
        derived_bank_sales=derived_bank_sales,
        derived_cash_and_bank_sales=derived_cash_and_bank_sales,
        unpaid_credit_sales=unpaid_credit_sales,
        customer_refunds=customer_refunds,
        net_sales=net_sales,
        total_purchases=total_purchases,
        total_expenses=total_expenses,
        owner_sales_estimate=owner_sales_estimate,
        unexplained_variance=unexplained_variance,
        flags=flags,
        master_formula=master_formula,
    )


def _ensure_previous_days_closed(db: Session, business_id: int, closing_date: date) -> None:
    biz = db.get(Business, business_id)
    if biz is None:
        raise AccountingError(f"Business {business_id} not found")

    existing_map = {
        c.closing_date: c.status
        for c in db.scalars(
            select(DailyClosing).where(
                DailyClosing.business_id == business_id,
                DailyClosing.closing_date < closing_date,
            )
        ).all()
    }

    cursor = biz.start_date
    while cursor < closing_date:
        status = existing_map.get(cursor)
        if status not in (ClosingStatus.COMPLETED.value, ClosingStatus.NON_OPERATING.value):
            raise PreviousDayPendingError(
                f"Cannot close {closing_date}: previous operating day {cursor} is {status or 'PENDING'}"
            )
        cursor += timedelta(days=1)


def finalize_daily_closing(
    db: Session,
    business_id: int,
    closing_date: date,
    *,
    actual_cash: int,
    actual_bank: int,
    owner_sales_estimate: int | None = None,
    negative_acknowledged: bool = False,
    ai_explanation: str | None = None,
) -> DailyClosing:
    """Validate safeguards, post derived-sales journal entry, and lock `closing_date`."""
    _ensure_previous_days_closed(db, business_id, closing_date)

    existing = books.get_daily_closing(db, business_id, closing_date)
    if existing and existing.status == ClosingStatus.COMPLETED.value:
        raise ClosedDayLockedError(f"Day {closing_date} is already completed")

    preview = preview_daily_closing(
        db,
        business_id,
        closing_date,
        actual_cash=actual_cash,
        actual_bank=actual_bank,
        owner_sales_estimate=owner_sales_estimate,
    )

    if (preview.net_sales <= 0 or preview.derived_cash_and_bank_sales < 0) and not negative_acknowledged:
        raise NegativeSalesNotAcknowledgedError(
            "Derived sales are zero or negative; explicit owner acknowledgement required"
        )

    if existing is None:
        closing = DailyClosing(business_id=business_id, closing_date=closing_date)
        db.add(closing)
    else:
        closing = existing

    closing.status = ClosingStatus.COMPLETED.value
    closing.opening_cash = preview.opening_cash
    closing.opening_bank = preview.opening_bank
    closing.actual_cash = preview.actual_cash
    closing.actual_bank = preview.actual_bank
    closing.derived_cash_sales = preview.derived_cash_sales
    closing.derived_bank_sales = preview.derived_bank_sales
    closing.credit_sales = preview.unpaid_credit_sales
    closing.customer_refunds = preview.customer_refunds
    closing.net_sales = preview.net_sales
    closing.total_purchases = preview.total_purchases
    closing.total_expenses = preview.total_expenses
    closing.owner_sales_estimate = preview.owner_sales_estimate
    closing.unexplained_variance = preview.unexplained_variance
    closing.flags = [f.value for f in preview.flags]
    closing.ai_explanation = ai_explanation
    closing.negative_acknowledged = negative_acknowledged
    closing.completed_at = utcnow()
    db.flush()

    if preview.derived_cash_sales != 0 or preview.derived_bank_sales != 0:
        entry = JournalEntry(
            business_id=business_id,
            daily_closing_id=closing.id,
            entry_date=closing_date,
            entry_type=EntryType.CLOSING_SALES.value,
            memo=f"Derived daily sales for {closing_date}",
        )
        if preview.derived_cash_sales > 0:
            _add_line(db, business_id, entry, CASH_CODE, debit=preview.derived_cash_sales)
        elif preview.derived_cash_sales < 0:
            _add_line(db, business_id, entry, CASH_CODE, credit=abs(preview.derived_cash_sales))

        if preview.derived_bank_sales > 0:
            _add_line(db, business_id, entry, BANK_CODE, debit=preview.derived_bank_sales)
        elif preview.derived_bank_sales < 0:
            _add_line(db, business_id, entry, BANK_CODE, credit=abs(preview.derived_bank_sales))

        if preview.derived_cash_and_bank_sales > 0:
            _add_line(
                db, business_id, entry, SALES_CODE, credit=preview.derived_cash_and_bank_sales
            )
        elif preview.derived_cash_and_bank_sales < 0:
            _add_line(
                db,
                business_id,
                entry,
                CASH_BANK_VARIANCE_CODE,
                debit=abs(preview.derived_cash_and_bank_sales),
            )
        _validate_balanced(entry)
        db.add(entry)

    db.commit()
    db.refresh(closing)
    return closing


def mark_non_operating_day(
    db: Session,
    business_id: int,
    closing_date: date,
    *,
    reason: str = "Non-operating day",
) -> DailyClosing:
    """Mark a day with no posted transactions as NON_OPERATING and carry balances forward."""
    _ensure_previous_days_closed(db, business_id, closing_date)
    existing_txns = db.scalar(
        select(Transaction.id).where(
            Transaction.business_id == business_id,
            Transaction.txn_date == closing_date,
            Transaction.status == TxnStatus.POSTED.value,
        )
    )
    if existing_txns is not None:
        raise AccountingError(f"Cannot mark {closing_date} non-operating when transactions exist")

    opening_cash = books.get_account_balance(db, business_id, CASH_CODE, before_date=closing_date)
    opening_bank = books.get_account_balance(db, business_id, BANK_CODE, before_date=closing_date)

    closing = books.get_daily_closing(db, business_id, closing_date)
    if closing is None:
        closing = DailyClosing(business_id=business_id, closing_date=closing_date)
        db.add(closing)

    closing.status = ClosingStatus.NON_OPERATING.value
    closing.opening_cash = opening_cash
    closing.opening_bank = opening_bank
    closing.actual_cash = opening_cash
    closing.actual_bank = opening_bank
    closing.derived_cash_sales = 0
    closing.derived_bank_sales = 0
    closing.credit_sales = 0
    closing.customer_refunds = 0
    closing.net_sales = 0
    closing.total_purchases = 0
    closing.total_expenses = 0
    closing.flags = []
    closing.ai_explanation = reason
    closing.completed_at = utcnow()
    db.commit()
    db.refresh(closing)
    return closing


def reopen_daily_closing(
    db: Session,
    business_id: int,
    closing_date: date,
    *,
    reason: str,
) -> DailyClosing:
    """Reopen a closed day, reverse its derived-sales entry, and mark later days for reconfirmation."""
    closing = books.get_daily_closing(db, business_id, closing_date)
    if closing is None or closing.status != ClosingStatus.COMPLETED.value:
        raise AccountingError(f"Closing for {closing_date} is not COMPLETED")

    closing.status = ClosingStatus.REOPENED.value
    closing.reopened_reason = reason

    target_entries = db.scalars(
        select(JournalEntry).where(
            JournalEntry.business_id == business_id,
            JournalEntry.daily_closing_id == closing.id,
            JournalEntry.entry_type == EntryType.CLOSING_SALES.value,
            JournalEntry.is_reversed.is_(False),
        )
    ).all()
    for entry in target_entries:
        _reverse_journal_entry(
            db, business_id, entry, reason=f"Reopen {closing_date}: {reason}", reopened_date=closing_date
        )

    # Mark all subsequent COMPLETED closings as NEEDS_RECONFIRMATION and reverse their closing entries
    later_closings = db.scalars(
        select(DailyClosing)
        .where(
            DailyClosing.business_id == business_id,
            DailyClosing.closing_date > closing_date,
            DailyClosing.status == ClosingStatus.COMPLETED.value,
        )
        .order_by(DailyClosing.closing_date.asc())
    ).all()

    for lc in later_closings:
        lc.status = ClosingStatus.NEEDS_RECONFIRMATION.value
        lc_entries = db.scalars(
            select(JournalEntry).where(
                JournalEntry.business_id == business_id,
                JournalEntry.daily_closing_id == lc.id,
                JournalEntry.entry_type == EntryType.CLOSING_SALES.value,
                JournalEntry.is_reversed.is_(False),
            )
        ).all()
        for entry in lc_entries:
            _reverse_journal_entry(
                db,
                business_id,
                entry,
                reason=f"Cascade reconfirmation from {closing_date}: {reason}",
                reopened_date=closing_date,
            )

    db.commit()
    db.refresh(closing)
    return closing
