"""Daily closing workflow, reopen propagation, missed days, and safeguards (PRD Section 8)."""

from datetime import date, timedelta

import pytest

from app.accounting import books
from app.accounting.engine import (
    NegativeSalesNotAcknowledgedError,
    PreviousDayPendingError,
    PostTransactionCmd,
    bootstrap_business,
    finalize_daily_closing,
    mark_non_operating_day,
    post_transaction,
    preview_daily_closing,
    reopen_daily_closing,
)
from app.accounting.types import ClosingFlag, ClosingStatus, ExpenseCategory, PaymentMode, TxnType
from tests.conftest import rs


def test_missed_closing_blocks_next_day_until_completed_or_non_operating(db_session):
    day1 = date(2026, 11, 15)
    day2 = day1 + timedelta(days=1)
    day3 = day2 + timedelta(days=1)

    biz = bootstrap_business(
        db_session,
        name="Catchup Kirana",
        owner_name="Owner",
        business_type="Kirana",
        mobile="9999999994",
        start_date=day1,
        opening_cash=rs(5_000),
        opening_bank=rs(5_000),
    )

    # Next day's transactions CAN still be entered even when Day 1 isn't closed yet
    post_transaction(
        db_session,
        biz.id,
        PostTransactionCmd(
            txn_type=TxnType.EXPENSE,
            txn_date=day2,
            total_amount=rs(200),
            payment_mode=PaymentMode.CASH,
            cash_paid_amount=rs(200),
            expense_category=ExpenseCategory.OTHER_EXPENSES,
            idempotency_key="missed-d2",
        ),
    )

    # Finalizing Day 2 is blocked while Day 1 is pending
    with pytest.raises(PreviousDayPendingError):
        finalize_daily_closing(
            db_session, biz.id, day2, actual_cash=rs(5_800), actual_bank=rs(5_000)
        )

    # Mark Day 1 as non-operating (shop closed)
    c1 = mark_non_operating_day(db_session, biz.id, day1, reason="Sunday holiday")
    assert c1.status == ClosingStatus.NON_OPERATING

    # Now Day 2 can finalize! Opening cash 5,000 - 200 expense + 1,000 sales = 5,800
    c2 = finalize_daily_closing(
        db_session, biz.id, day2, actual_cash=rs(5_800), actual_bank=rs(5_000)
    )
    assert c2.net_sales == rs(1_000)
    assert c2.status == ClosingStatus.COMPLETED

    # Day 3 inherits Day 2 closing balances (5,800 / 5,000)
    c3 = finalize_daily_closing(
        db_session, biz.id, day3, actual_cash=rs(6_800), actual_bank=rs(5_000)
    )
    assert c3.opening_cash == rs(5_800)
    assert c3.net_sales == rs(1_000)
    books.verify_invariants(db_session, biz.id)


def test_reopen_day1_marks_later_closings_for_reconfirmation(db_session):
    day1 = date(2026, 11, 15)
    day2 = day1 + timedelta(days=1)

    biz = bootstrap_business(
        db_session,
        name="Cascade Reopen Kirana",
        owner_name="Owner",
        business_type="Kirana",
        mobile="9999999995",
        start_date=day1,
        opening_cash=rs(10_000),
        opening_bank=rs(0),
    )
    finalize_daily_closing(db_session, biz.id, day1, actual_cash=rs(12_000), actual_bank=0)
    finalize_daily_closing(db_session, biz.id, day2, actual_cash=rs(15_000), actual_bank=0)

    reopen_daily_closing(db_session, biz.id, day1, reason="Forgot to record 500 expense on Day 1")
    d1 = books.get_daily_closing(db_session, biz.id, day1)
    d2 = books.get_daily_closing(db_session, biz.id, day2)
    assert d1.status == ClosingStatus.REOPENED
    assert d2.status == ClosingStatus.NEEDS_RECONFIRMATION

    # Record forgotten 500 cash expense on Day 1 and re-close Day 1 (same physical cash 12,000 => sales 2,500)
    post_transaction(
        db_session,
        biz.id,
        PostTransactionCmd(
            txn_type=TxnType.EXPENSE,
            txn_date=day1,
            total_amount=rs(500),
            payment_mode=PaymentMode.CASH,
            cash_paid_amount=rs(500),
            expense_category=ExpenseCategory.CLEANING,
            idempotency_key="reopen-d1-exp",
        ),
    )
    c1 = finalize_daily_closing(db_session, biz.id, day1, actual_cash=rs(12_000), actual_bank=0)
    assert c1.net_sales == rs(2_500)

    # Re-confirm Day 2 (actual cash 15,000 => sales 3,000)
    c2 = finalize_daily_closing(db_session, biz.id, day2, actual_cash=rs(15_000), actual_bank=0)
    assert c2.status == ClosingStatus.COMPLETED
    assert c2.net_sales == rs(3_000)
    books.verify_invariants(db_session, biz.id)


def test_owner_estimate_variance_and_anomaly_flags(db_session):
    start = date(2026, 11, 1)
    biz = bootstrap_business(
        db_session,
        name="Anomaly Kirana",
        owner_name="Owner",
        business_type="Kirana",
        mobile="9999999996",
        start_date=start,
        opening_cash=rs(10_000),
        opening_bank=rs(0),
    )

    # Close 4 days with ~10,000 sales/day
    cash = rs(10_000)
    for i in range(4):
        d = start + timedelta(days=i)
        cash += rs(10_000)
        finalize_daily_closing(db_session, biz.id, d, actual_cash=cash, actual_bank=0)

    # Day 5 has only 2,000 sales (-80% vs 10,000 avg -> ANOMALY_LOW), owner estimated 3,500
    day5 = start + timedelta(days=4)
    preview = preview_daily_closing(
        db_session,
        biz.id,
        day5,
        actual_cash=cash + rs(2_000),
        actual_bank=0,
        owner_sales_estimate=rs(3_500),
    )
    assert preview.net_sales == rs(2_000)
    assert preview.unexplained_variance == rs(-1_500)  # derived - estimate
    assert ClosingFlag.ANOMALY_LOW in preview.flags

    # Negative derived sales day blocks without acknowledgement
    day6 = start + timedelta(days=5)
    # First close day 5
    finalize_daily_closing(
        db_session,
        biz.id,
        day5,
        actual_cash=cash + rs(2_000),
        actual_bank=0,
        owner_sales_estimate=rs(3_500),
    )
    with pytest.raises(NegativeSalesNotAcknowledgedError):
        finalize_daily_closing(
            db_session,
            biz.id,
            day6,
            actual_cash=cash + rs(1_500),  # 500 less than Day 5 closing!
            actual_bank=0,
            negative_acknowledged=False,
        )
    c6 = finalize_daily_closing(
        db_session,
        biz.id,
        day6,
        actual_cash=cash + rs(1_500),
        actual_bank=0,
        negative_acknowledged=True,
    )
    assert c6.net_sales == rs(-500)
    assert books.get_account_balance(db_session, biz.id, "1001") == cash + rs(1_500)
    books.verify_invariants(db_session, biz.id)
