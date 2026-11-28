"""Worked Examples 1..9 (PRD v1.1 Section 8.7) — written before engine implementation.

All money values are integer paise via `rs(...)`. Zero floats are used anywhere.
"""

from datetime import date, timedelta

import pytest

from app.accounting import books
from app.accounting.engine import (
    NegativeSalesNotAcknowledgedError,
    PostTransactionCmd,
    bootstrap_business,
    create_party,
    finalize_daily_closing,
    post_transaction,
    preview_daily_closing,
    reopen_daily_closing,
    reverse_transaction,
)
from app.accounting.types import (
    ClosingStatus,
    ExpenseCategory,
    PartyType,
    PaymentMode,
    TxnType,
)
from tests.conftest import rs


def test_worked_example_1_prd_exact(db_session):
    """PRD Section 8.7 Worked Example 1 — exact match of every derived figure and book balance."""
    day1 = date(2026, 11, 15)
    biz = bootstrap_business(
        db_session,
        name="Sharma Kirana Store",
        owner_name="Sharma Ji",
        business_type="Kirana",
        mobile="9876543210",
        start_date=day1,
        opening_cash=rs(10_000),
        opening_bank=rs(20_000),
        customer_openings=[("Sita", rs(1_000))],
        supplier_openings=[("Gupta", rs(1_500))],
    )

    sita = books.get_party_by_name(db_session, biz.id, "Sita", PartyType.CUSTOMER)
    gupta = books.get_party_by_name(db_session, biz.id, "Gupta", PartyType.SUPPLIER)
    ramesh = create_party(db_session, biz.id, "Ramesh", PartyType.SUPPLIER)
    mohan = create_party(db_session, biz.id, "Mohan", PartyType.CUSTOMER)

    # 1. Purchase from Ramesh, 5,000: 2,000 paid in cash, 3,000 on credit
    post_transaction(
        db_session,
        biz.id,
        PostTransactionCmd(
            txn_type=TxnType.PURCHASE,
            txn_date=day1,
            total_amount=rs(5_000),
            payment_mode=PaymentMode.CASH,
            cash_paid_amount=rs(2_000),
            party_id=ramesh.id,
            description="Stock purchase from Ramesh",
            idempotency_key="we1-1",
        ),
    )

    # 2. Expense (electricity), 500 paid by UPI
    post_transaction(
        db_session,
        biz.id,
        PostTransactionCmd(
            txn_type=TxnType.EXPENSE,
            txn_date=day1,
            total_amount=rs(500),
            payment_mode=PaymentMode.UPI,
            bank_paid_amount=rs(500),
            expense_category=ExpenseCategory.ELECTRICITY,
            description="Electricity bill",
            idempotency_key="we1-2",
        ),
    )

    # 3. Supplier payment to Gupta, 1,500 by UPI
    post_transaction(
        db_session,
        biz.id,
        PostTransactionCmd(
            txn_type=TxnType.SUPPLIER_PAYMENT,
            txn_date=day1,
            total_amount=rs(1_500),
            payment_mode=PaymentMode.UPI,
            bank_paid_amount=rs(1_500),
            party_id=gupta.id,
            description="Paid Gupta old dues",
            idempotency_key="we1-3",
        ),
    )

    # 4. Collection from Sita, 1,000 in cash
    post_transaction(
        db_session,
        biz.id,
        PostTransactionCmd(
            txn_type=TxnType.CUSTOMER_COLLECTION,
            txn_date=day1,
            total_amount=rs(1_000),
            payment_mode=PaymentMode.CASH,
            cash_paid_amount=rs(1_000),
            party_id=sita.id,
            description="Sita settled balance",
            idempotency_key="we1-4",
        ),
    )

    # 5. Credit sale to Mohan: goods worth 5,000, 2,000 paid at counter, 3,000 credit sale
    mohan_txn = post_transaction(
        db_session,
        biz.id,
        PostTransactionCmd(
            txn_type=TxnType.CREDIT_SALE,
            txn_date=day1,
            total_amount=rs(5_000),
            payment_mode=PaymentMode.CASH,
            cash_paid_amount=rs(2_000),
            party_id=mohan.id,
            description="Goods sold to Mohan",
            idempotency_key="we1-5",
        ),
    )
    assert mohan_txn.total_amount == rs(5_000)
    assert mohan_txn.cash_paid_amount == rs(2_000)
    assert mohan_txn.credit_amount == rs(3_000)

    preview = preview_daily_closing(
        db_session, biz.id, day1, actual_cash=rs(17_000), actual_bank=rs(19_000)
    )
    assert preview.opening_combined == rs(30_000)
    assert preview.closing_combined == rs(36_000)
    assert preview.total_payments == rs(4_000)
    assert preview.non_sales_receipts == rs(1_000)
    assert preview.derived_cash_and_bank_sales == rs(9_000)
    assert preview.derived_cash_sales == rs(8_000)
    assert preview.derived_bank_sales == rs(1_000)
    assert preview.unpaid_credit_sales == rs(3_000)
    assert preview.customer_refunds == 0
    assert preview.net_sales == rs(12_000)

    closing = finalize_daily_closing(
        db_session, biz.id, day1, actual_cash=rs(17_000), actual_bank=rs(19_000)
    )
    assert closing.status == ClosingStatus.COMPLETED
    assert closing.net_sales == rs(12_000)

    # Expected books after closing
    assert books.get_account_balance(db_session, biz.id, "1001") == rs(17_000)  # Cash
    assert books.get_account_balance(db_session, biz.id, "1002") == rs(19_000)  # Bank/UPI
    assert books.get_party_balance(db_session, biz.id, ramesh.id) == rs(3_000)
    assert books.get_party_balance(db_session, biz.id, gupta.id) == 0
    assert books.get_party_balance(db_session, biz.id, sita.id) == 0
    assert books.get_party_balance(db_session, biz.id, mohan.id) == rs(3_000)
    assert books.get_account_balance(db_session, biz.id, "1100") == rs(3_000)  # Customer control
    assert books.get_account_balance(db_session, biz.id, "2001") == rs(3_000)  # Supplier control
    assert books.get_account_balance(db_session, biz.id, "4001") == rs(12_000)  # Sales ledger
    books.verify_invariants(db_session, biz.id)


def test_worked_example_2_pure_cash_day(db_session):
    """Example 2: Pure cash day with no credit and no bank movement."""
    day1 = date(2026, 11, 15)
    biz = bootstrap_business(
        db_session,
        name="Pure Cash Kirana",
        owner_name="Asha",
        business_type="Kirana",
        mobile="9800000001",
        start_date=day1,
        opening_cash=rs(5_000),
        opening_bank=rs(12_000),
    )
    supplier = create_party(db_session, biz.id, "Local Wholesaler", PartyType.SUPPLIER)

    post_transaction(
        db_session,
        biz.id,
        PostTransactionCmd(
            txn_type=TxnType.PURCHASE,
            txn_date=day1,
            total_amount=rs(1_500),
            payment_mode=PaymentMode.CASH,
            cash_paid_amount=rs(1_500),
            party_id=supplier.id,
            idempotency_key="we2-1",
        ),
    )
    post_transaction(
        db_session,
        biz.id,
        PostTransactionCmd(
            txn_type=TxnType.EXPENSE,
            txn_date=day1,
            total_amount=rs(200),
            payment_mode=PaymentMode.CASH,
            cash_paid_amount=rs(200),
            expense_category=ExpenseCategory.CLEANING,
            idempotency_key="we2-2",
        ),
    )

    # Suppose cash sales = 4,000 => closing cash = 5,000 - 1,700 + 4,000 = 7,300; bank unchanged 12,000
    closing = finalize_daily_closing(
        db_session, biz.id, day1, actual_cash=rs(7_300), actual_bank=rs(12_000)
    )
    assert closing.derived_cash_sales == rs(4_000)
    assert closing.derived_bank_sales == 0
    assert closing.net_sales == rs(4_000)
    assert books.get_party_balance(db_session, biz.id, supplier.id) == 0
    books.verify_invariants(db_session, biz.id)


def test_worked_example_3_customer_refund_day(db_session):
    """Example 3: Refund day — cash refund is a payment AND contra-sale so Net Sales isn't overstated."""
    day1 = date(2026, 11, 15)
    biz = bootstrap_business(
        db_session,
        name="Refund Demo",
        owner_name="Ravi",
        business_type="Kirana",
        mobile="9800000002",
        start_date=day1,
        opening_cash=rs(10_000),
        opening_bank=rs(5_000),
    )

    post_transaction(
        db_session,
        biz.id,
        PostTransactionCmd(
            txn_type=TxnType.CUSTOMER_REFUND,
            txn_date=day1,
            total_amount=rs(400),
            payment_mode=PaymentMode.CASH,
            cash_paid_amount=rs(400),
            description="Spoiled milk refund",
            idempotency_key="we3-1",
        ),
    )

    # Gross cash sales = 3,000; cash = 10,000 - 400 + 3,000 = 12,600; UPI sales = 1,000 => bank = 6,000
    closing = finalize_daily_closing(
        db_session, biz.id, day1, actual_cash=rs(12_600), actual_bank=rs(6_000)
    )
    assert closing.derived_cash_sales == rs(3_000)
    assert closing.derived_bank_sales == rs(1_000)
    assert closing.customer_refunds == rs(400)
    # Net Sales = 4,000 - 400 = 3,600
    assert closing.net_sales == rs(3_600)
    assert books.get_account_balance(db_session, biz.id, "4100") == rs(400)
    books.verify_invariants(db_session, biz.id)


def test_worked_example_4_capital_introduced(db_session):
    """Example 4: Capital introduced into cash till must be excluded from derived sales."""
    day1 = date(2026, 11, 15)
    biz = bootstrap_business(
        db_session,
        name="Capital Demo",
        owner_name="Neha",
        business_type="Retail",
        mobile="9800000003",
        start_date=day1,
        opening_cash=rs(2_000),
        opening_bank=rs(5_000),
    )

    post_transaction(
        db_session,
        biz.id,
        PostTransactionCmd(
            txn_type=TxnType.CAPITAL_INTRODUCED,
            txn_date=day1,
            total_amount=rs(10_000),
            payment_mode=PaymentMode.CASH,
            cash_paid_amount=rs(10_000),
            description="Owner put extra cash in till",
            idempotency_key="we4-1",
        ),
    )

    # Cash sales = 1,500 => closing cash = 2,000 + 10,000 + 1,500 = 13,500
    closing = finalize_daily_closing(
        db_session, biz.id, day1, actual_cash=rs(13_500), actual_bank=rs(5_000)
    )
    assert closing.derived_cash_sales == rs(1_500)
    assert closing.net_sales == rs(1_500)
    assert books.get_account_balance(db_session, biz.id, "3001") == rs(17_000)  # 7k opening + 10k
    books.verify_invariants(db_session, biz.id)


def test_worked_example_5_loan_received_and_repayment(db_session):
    """Example 5: Loan received (non-sales receipt) + principal repayment & interest payment."""
    day1 = date(2026, 11, 15)
    day2 = day1 + timedelta(days=1)
    biz = bootstrap_business(
        db_session,
        name="Loan Demo",
        owner_name="Vikram",
        business_type="Kirana",
        mobile="9800000004",
        start_date=day1,
        opening_cash=rs(3_000),
        opening_bank=rs(10_000),
    )

    # Day 1: Receive 50,000 loan into Bank; 2,000 cash sales
    post_transaction(
        db_session,
        biz.id,
        PostTransactionCmd(
            txn_type=TxnType.LOAN_RECEIVED,
            txn_date=day1,
            total_amount=rs(50_000),
            payment_mode=PaymentMode.UPI,
            bank_paid_amount=rs(50_000),
            description="Working capital loan",
            idempotency_key="we5-1",
        ),
    )
    c1 = finalize_daily_closing(
        db_session, biz.id, day1, actual_cash=rs(5_000), actual_bank=rs(60_000)
    )
    assert c1.derived_bank_sales == 0
    assert c1.derived_cash_sales == rs(2_000)
    assert c1.net_sales == rs(2_000)
    assert books.get_account_balance(db_session, biz.id, "2100") == rs(50_000)

    # Day 2: Repay 5,000 principal + 500 interest via UPI; bank sales = 1,000
    post_transaction(
        db_session,
        biz.id,
        PostTransactionCmd(
            txn_type=TxnType.LOAN_REPAYMENT,
            txn_date=day2,
            total_amount=rs(5_000),
            payment_mode=PaymentMode.UPI,
            bank_paid_amount=rs(5_000),
            description="Loan principal installment",
            idempotency_key="we5-2",
        ),
    )
    post_transaction(
        db_session,
        biz.id,
        PostTransactionCmd(
            txn_type=TxnType.LOAN_INTEREST,
            txn_date=day2,
            total_amount=rs(500),
            payment_mode=PaymentMode.UPI,
            bank_paid_amount=rs(500),
            description="Loan interest",
            idempotency_key="we5-3",
        ),
    )
    c2 = finalize_daily_closing(
        db_session, biz.id, day2, actual_cash=rs(5_000), actual_bank=rs(55_500)
    )
    assert c2.derived_bank_sales == rs(1_000)
    assert c2.net_sales == rs(1_000)
    assert books.get_account_balance(db_session, biz.id, "2100") == rs(45_000)
    assert books.get_account_balance(db_session, biz.id, "5199") == rs(500)
    books.verify_invariants(db_session, biz.id)


def test_worked_example_6_cash_to_bank_transfer(db_session):
    """Example 6: Cash-to-bank deposit must not distort combined sales OR cash/bank sales split."""
    day1 = date(2026, 11, 15)
    biz = bootstrap_business(
        db_session,
        name="Transfer Demo",
        owner_name="Meera",
        business_type="Kirana",
        mobile="9800000005",
        start_date=day1,
        opening_cash=rs(12_000),
        opening_bank=rs(8_000),
    )

    post_transaction(
        db_session,
        biz.id,
        PostTransactionCmd(
            txn_type=TxnType.CASH_TO_BANK,
            txn_date=day1,
            total_amount=rs(5_000),
            payment_mode=PaymentMode.CASH,
            cash_paid_amount=rs(5_000),
            description="Deposited cash into bank",
            idempotency_key="we6-1",
        ),
    )

    # Suppose cash sales = 3,000 and UPI sales = 1,000
    # Actual cash = 12,000 - 5,000 + 3,000 = 10,000
    # Actual bank = 8,000 + 5,000 + 1,000 = 14,000
    closing = finalize_daily_closing(
        db_session, biz.id, day1, actual_cash=rs(10_000), actual_bank=rs(14_000)
    )
    assert closing.derived_cash_sales == rs(3_000)
    assert closing.derived_bank_sales == rs(1_000)
    assert closing.net_sales == rs(4_000)
    books.verify_invariants(db_session, biz.id)


def test_worked_example_7_asset_purchase_and_sale(db_session):
    """Example 7: Fixed asset purchase (payment) and asset sale (non-sales receipt)."""
    day1 = date(2026, 11, 15)
    biz = bootstrap_business(
        db_session,
        name="Asset Demo",
        owner_name="Karan",
        business_type="Kirana",
        mobile="9800000006",
        start_date=day1,
        opening_cash=rs(5_000),
        opening_bank=rs(30_000),
    )

    # Buy fridge 15,000 via UPI
    post_transaction(
        db_session,
        biz.id,
        PostTransactionCmd(
            txn_type=TxnType.ASSET_PURCHASE,
            txn_date=day1,
            total_amount=rs(15_000),
            payment_mode=PaymentMode.UPI,
            bank_paid_amount=rs(15_000),
            description="Display refrigerator",
            idempotency_key="we7-1",
        ),
    )
    # Sell old weighing scale for 1,000 cash (non-sales receipt)
    post_transaction(
        db_session,
        biz.id,
        PostTransactionCmd(
            txn_type=TxnType.ASSET_SALE,
            txn_date=day1,
            total_amount=rs(1_000),
            payment_mode=PaymentMode.CASH,
            cash_paid_amount=rs(1_000),
            description="Sold old scale",
            idempotency_key="we7-2",
        ),
    )

    # Cash sales = 2,000 => cash = 5,000 + 1,000 + 2,000 = 8,000
    # Bank sales = 500 => bank = 30,000 - 15,000 + 500 = 15,500
    closing = finalize_daily_closing(
        db_session, biz.id, day1, actual_cash=rs(8_000), actual_bank=rs(15_500)
    )
    assert closing.derived_cash_sales == rs(2_000)
    assert closing.derived_bank_sales == rs(500)
    assert closing.net_sales == rs(2_500)
    assert books.get_account_balance(db_session, biz.id, "1200") == rs(14_000)  # Fixed Assets net
    books.verify_invariants(db_session, biz.id)


def test_worked_example_8_zero_sales_day_requires_ack(db_session):
    """Example 8: Zero-sales day blocks confirmation until acknowledged, then locks cleanly."""
    day1 = date(2026, 11, 15)
    biz = bootstrap_business(
        db_session,
        name="Zero Sales Demo",
        owner_name="Pooja",
        business_type="Kirana",
        mobile="9800000007",
        start_date=day1,
        opening_cash=rs(4_000),
        opening_bank=rs(6_000),
    )

    with pytest.raises(NegativeSalesNotAcknowledgedError):
        finalize_daily_closing(
            db_session,
            biz.id,
            day1,
            actual_cash=rs(4_000),
            actual_bank=rs(6_000),
            negative_acknowledged=False,
        )

    closing = finalize_daily_closing(
        db_session,
        biz.id,
        day1,
        actual_cash=rs(4_000),
        actual_bank=rs(6_000),
        negative_acknowledged=True,
    )
    assert closing.status == ClosingStatus.COMPLETED
    assert closing.net_sales == 0
    assert books.get_account_balance(db_session, biz.id, "4001") == 0
    books.verify_invariants(db_session, biz.id)


def test_worked_example_9_edit_closed_day(db_session):
    """Example 9: Reopen closed Day 1, reverse an unrecorded-typo expense and enter correct one, re-close."""
    day1 = date(2026, 11, 15)
    biz = bootstrap_business(
        db_session,
        name="Reopen Demo",
        owner_name="Amit",
        business_type="Kirana",
        mobile="9800000008",
        start_date=day1,
        opening_cash=rs(10_000),
        opening_bank=rs(10_000),
    )

    exp = post_transaction(
        db_session,
        biz.id,
        PostTransactionCmd(
            txn_type=TxnType.EXPENSE,
            txn_date=day1,
            total_amount=rs(500),
            payment_mode=PaymentMode.CASH,
            cash_paid_amount=rs(500),
            expense_category=ExpenseCategory.TRANSPORTATION,
            description="Auto fare typo 500 instead of 800",
            idempotency_key="we9-exp1",
        ),
    )
    # Actual cash 12,000 => derived cash sales originally 12,000 - (10,000 - 500) = 2,500
    c1 = finalize_daily_closing(
        db_session, biz.id, day1, actual_cash=rs(12_000), actual_bank=rs(10_000)
    )
    assert c1.net_sales == rs(2_500)

    # Reopen Day 1, reverse wrong expense (500) and post corrected expense (800)
    reopen_daily_closing(db_session, biz.id, day1, reason="Transport expense was 800 not 500")
    reverse_transaction(
        db_session, biz.id, exp.id, idempotency_key="we9-rev1", reason="Wrong amount"
    )
    post_transaction(
        db_session,
        biz.id,
        PostTransactionCmd(
            txn_type=TxnType.EXPENSE,
            txn_date=day1,
            total_amount=rs(800),
            payment_mode=PaymentMode.CASH,
            cash_paid_amount=rs(800),
            expense_category=ExpenseCategory.TRANSPORTATION,
            description="Corrected auto fare 800",
            idempotency_key="we9-exp2",
        ),
    )

    # Re-close with same physical cash 12,000 => derived cash sales is now 2,800
    c1_reclosed = finalize_daily_closing(
        db_session, biz.id, day1, actual_cash=rs(12_000), actual_bank=rs(10_000)
    )
    assert c1_reclosed.net_sales == rs(2_800)
    assert books.get_account_balance(db_session, biz.id, "4001") == rs(2_800)
    assert books.get_account_balance(db_session, biz.id, "5104") == rs(800)
    books.verify_invariants(db_session, biz.id)
