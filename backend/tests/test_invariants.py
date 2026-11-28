"""Automated accounting invariants (PRD Section 15.1) — written first."""

from datetime import date

import pytest

from app.accounting import books
from app.accounting.engine import (
    ClosedDayLockedError,
    PostTransactionCmd,
    bootstrap_business,
    create_party,
    edit_transaction,
    finalize_daily_closing,
    post_transaction,
    reverse_transaction,
)
from app.accounting.types import (
    ExpenseCategory,
    PartyType,
    PaymentMode,
    TxnType,
)
from app.models.accounting import JournalEntry
from tests.conftest import rs


def test_every_journal_entry_balances_and_uses_integer_paise(db_session, default_start_date):
    biz = bootstrap_business(
        db_session,
        name="Invariant Kirana",
        owner_name="Owner",
        business_type="Kirana",
        mobile="9999999999",
        start_date=default_start_date,
        opening_cash=rs(5_000),
        opening_bank=rs(15_000),
        customer_openings=[("C1", rs(750))],
        supplier_openings=[("S1", rs(1_250))],
        opening_loans=rs(2_000),
    )
    sup = books.get_party_by_name(db_session, biz.id, "S1", PartyType.SUPPLIER)
    cust = books.get_party_by_name(db_session, biz.id, "C1", PartyType.CUSTOMER)

    # Split Cash + UPI + Credit purchase ("Both" mode)
    post_transaction(
        db_session,
        biz.id,
        PostTransactionCmd(
            txn_type=TxnType.PURCHASE,
            txn_date=default_start_date,
            total_amount=rs(4_000),
            payment_mode=PaymentMode.BOTH,
            cash_paid_amount=rs(1_000),
            bank_paid_amount=rs(1_500),
            party_id=sup.id,
            idempotency_key="inv-both-1",
        ),
    )
    # Unpaid expense -> Expense Payable, then settled via EXPENSE_PAYMENT
    post_transaction(
        db_session,
        biz.id,
        PostTransactionCmd(
            txn_type=TxnType.EXPENSE,
            txn_date=default_start_date,
            total_amount=rs(1_200),
            payment_mode=PaymentMode.CREDIT,
            expense_category=ExpenseCategory.RENT,
            idempotency_key="inv-exp-unpaid",
        ),
    )
    post_transaction(
        db_session,
        biz.id,
        PostTransactionCmd(
            txn_type=TxnType.EXPENSE_PAYMENT,
            txn_date=default_start_date,
            total_amount=rs(1_200),
            payment_mode=PaymentMode.UPI,
            bank_paid_amount=rs(1_200),
            idempotency_key="inv-exp-pay",
        ),
    )
    # Non-cash purchase paid directly from owner Capital
    post_transaction(
        db_session,
        biz.id,
        PostTransactionCmd(
            txn_type=TxnType.EXPENSE,
            txn_date=default_start_date,
            total_amount=rs(600),
            payment_mode=PaymentMode.NON_CASH,
            non_cash_amount=rs(600),
            expense_category=ExpenseCategory.REPAIRS_MAINTENANCE,
            counter_account_code="3001",  # Capital
            idempotency_key="inv-noncash-1",
        ),
    )
    post_transaction(
        db_session,
        biz.id,
        PostTransactionCmd(
            txn_type=TxnType.CREDIT_SALE,
            txn_date=default_start_date,
            total_amount=rs(2_000),
            payment_mode=PaymentMode.CASH,
            cash_paid_amount=rs(500),
            party_id=cust.id,
            idempotency_key="inv-sale-1",
        ),
    )

    entries = db_session.query(JournalEntry).filter_by(business_id=biz.id).all()
    assert len(entries) >= 6
    for entry in entries:
        total_dr = sum(line.debit for line in entry.lines)
        total_cr = sum(line.credit for line in entry.lines)
        assert total_dr == total_cr
        assert total_dr > 0
        for line in entry.lines:
            assert isinstance(line.debit, int)
            assert isinstance(line.credit, int)

    books.verify_invariants(db_session, biz.id)


def test_idempotency_replaying_posts_exactly_once(db_session, default_start_date):
    biz = bootstrap_business(
        db_session,
        name="Idem Kirana",
        owner_name="Owner",
        business_type="Kirana",
        mobile="9999999991",
        start_date=default_start_date,
        opening_cash=rs(5_000),
        opening_bank=rs(5_000),
    )
    cmd = PostTransactionCmd(
        txn_type=TxnType.EXPENSE,
        txn_date=default_start_date,
        total_amount=rs(300),
        payment_mode=PaymentMode.CASH,
        cash_paid_amount=rs(300),
        expense_category=ExpenseCategory.PACKAGING,
        idempotency_key="tg-upd-42-confirm",
    )
    first = post_transaction(db_session, biz.id, cmd)
    second = post_transaction(db_session, biz.id, cmd)

    assert first.id == second.id
    assert books.get_account_balance(db_session, biz.id, "1001") == rs(4_700)
    assert books.get_account_balance(db_session, biz.id, "5107") == rs(300)
    books.verify_invariants(db_session, biz.id)


def test_reversal_and_edit_preserve_append_only_journal(db_session, default_start_date):
    biz = bootstrap_business(
        db_session,
        name="Reversal Kirana",
        owner_name="Owner",
        business_type="Kirana",
        mobile="9999999992",
        start_date=default_start_date,
        opening_cash=rs(10_000),
        opening_bank=rs(10_000),
    )
    sup = create_party(db_session, biz.id, "Mahesh", PartyType.SUPPLIER)
    orig = post_transaction(
        db_session,
        biz.id,
        PostTransactionCmd(
            txn_type=TxnType.PURCHASE,
            txn_date=default_start_date,
            total_amount=rs(2_000),
            payment_mode=PaymentMode.CASH,
            cash_paid_amount=rs(1_000),
            party_id=sup.id,
            idempotency_key="rev-orig",
        ),
    )
    assert books.get_party_balance(db_session, biz.id, sup.id) == rs(1_000)

    rev = reverse_transaction(
        db_session, biz.id, orig.id, idempotency_key="rev-cancel", reason="Entered twice"
    )
    assert rev.reverses_txn_id == orig.id
    assert books.get_account_balance(db_session, biz.id, "1001") == rs(10_000)
    assert books.get_party_balance(db_session, biz.id, sup.id) == 0
    assert books.get_account_balance(db_session, biz.id, "5001") == 0

    # Edit via append-only reversal + replacement
    tx2 = post_transaction(
        db_session,
        biz.id,
        PostTransactionCmd(
            txn_type=TxnType.EXPENSE,
            txn_date=default_start_date,
            total_amount=rs(400),
            payment_mode=PaymentMode.UPI,
            bank_paid_amount=rs(400),
            expense_category=ExpenseCategory.SALARY,
            idempotency_key="edit-orig",
        ),
    )
    reversed_tx, replacement_tx = edit_transaction(
        db_session,
        biz.id,
        tx2.id,
        PostTransactionCmd(
            txn_type=TxnType.EXPENSE,
            txn_date=default_start_date,
            total_amount=rs(700),
            payment_mode=PaymentMode.UPI,
            bank_paid_amount=rs(700),
            expense_category=ExpenseCategory.SALARY,
            idempotency_key="edit-new",
        ),
        reason="Updated salary amount",
    )
    assert reversed_tx.reverses_txn_id == tx2.id
    assert replacement_tx.total_amount == rs(700)
    assert books.get_account_balance(db_session, biz.id, "1002") == rs(9_300)
    assert books.get_account_balance(db_session, biz.id, "5103") == rs(700)
    books.verify_invariants(db_session, biz.id)


def test_closed_day_blocks_new_transactions_until_reopened(db_session, default_start_date):
    biz = bootstrap_business(
        db_session,
        name="Lock Demo",
        owner_name="Owner",
        business_type="Kirana",
        mobile="9999999993",
        start_date=default_start_date,
        opening_cash=rs(5_000),
        opening_bank=rs(5_000),
    )
    finalize_daily_closing(
        db_session, biz.id, default_start_date, actual_cash=rs(6_000), actual_bank=rs(5_000)
    )

    with pytest.raises(ClosedDayLockedError):
        post_transaction(
            db_session,
            biz.id,
            PostTransactionCmd(
                txn_type=TxnType.EXPENSE,
                txn_date=default_start_date,
                total_amount=rs(100),
                payment_mode=PaymentMode.CASH,
                cash_paid_amount=rs(100),
                expense_category=ExpenseCategory.OTHER_EXPENSES,
                idempotency_key="locked-post",
            ),
        )
