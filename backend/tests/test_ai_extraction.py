"""AI extraction & validation tests (mocked Gemini JSON output, real DB validation)."""

from datetime import date

from app.accounting.engine import bootstrap_business, create_party, finalize_daily_closing
from app.accounting.types import PartyType, PaymentMode, TxnType
from app.ai.service import explain_closing, extract_transaction, update_extraction_decision
from app.models.bot_ai import AIExtractionLog
from tests.conftest import rs


def test_hinglish_purchase_extraction_and_fuzzy_party_match(db_session):
    day1 = date(2026, 11, 15)
    biz = bootstrap_business(
        db_session,
        name="AI Test Kirana",
        owner_name="Owner",
        business_type="Kirana",
        mobile="9876500001",
        start_date=day1,
        opening_cash=rs(10_000),
        opening_bank=rs(10_000),
    )
    ramesh = create_party(db_session, biz.id, "Ramesh Traders", PartyType.SUPPLIER)

    def mock_gemini(_prompt: str) -> dict:
        return {
            "txn_type": "PURCHASE",
            "party_name": "Ramesh",
            "total_amount_rupees": "5000",
            "paid_amount_rupees": "2000",
            "payment_mode": "CASH",
            "description": "Ramesh se maal liya",
            "confidence": 0.94,
            "missing_fields": [],
        }

    result = extract_transaction(
        db_session,
        biz.id,
        "Ramesh se 5000 ka maal liya, 2000 diya",
        reference_date=day1,
        llm_caller=mock_gemini,
    )
    assert result.available is True
    assert result.extracted.type == TxnType.PURCHASE
    assert result.extracted.total_amount_paise == rs(5_000)
    assert result.extracted.paid_amount_paise == rs(2_000)
    assert result.extracted.payment_mode == PaymentMode.CASH
    assert result.matched_party_id == ramesh.id
    assert result.unknown_party_name is None
    assert result.validation_errors == []

    # Extraction does NOT post any transaction or journal entry; only logs the extraction
    update_extraction_decision(db_session, biz.id, result.log_id, "CONFIRMED")
    log = db_session.get(AIExtractionLog, result.log_id)
    assert log is not None and log.decision == "CONFIRMED"


def test_unknown_party_and_closed_date_flagged_by_validator(db_session):
    day1 = date(2026, 11, 15)
    biz = bootstrap_business(
        db_session,
        name="AI Guard Kirana",
        owner_name="Owner",
        business_type="Kirana",
        mobile="9876500002",
        start_date=day1,
        opening_cash=rs(5_000),
        opening_bank=rs(5_000),
    )
    finalize_daily_closing(db_session, biz.id, day1, actual_cash=rs(6_000), actual_bank=rs(5_000))

    def mock_gemini(_prompt: str) -> dict:
        return {
            "txn_type": "CREDIT_SALE",
            "party_name": "Suresh",
            "total_amount_rupees": "1200",
            "paid_amount_rupees": "0",
            "payment_mode": "CREDIT",
            "txn_date": day1.isoformat(),
            "confidence": 0.9,
            "missing_fields": [],
        }

    result = extract_transaction(
        db_session,
        biz.id,
        "Suresh ko 1200 udhar diya",
        reference_date=day1,
        llm_caller=mock_gemini,
    )
    assert result.matched_party_id is None
    assert result.unknown_party_name == "Suresh"
    assert result.expected_party_type == PartyType.CUSTOMER
    assert any("already closed" in err for err in result.validation_errors)


def test_explain_closing_fallback_works_without_api_key(monkeypatch):
    monkeypatch.setattr("app.config.settings.gemini_api_key", "")
    note = explain_closing(
        {
            "closing_date": date(2026, 11, 15),
            "net_sales": rs(12_000),
            "derived_cash_sales": rs(8_000),
            "derived_bank_sales": rs(1_000),
            "unpaid_credit_sales": rs(3_000),
            "customer_refunds": 0,
            "total_purchases": rs(5_000),
            "total_expenses": rs(500),
            "flags": ["ANOMALY_LOW"],
        }
    )
    assert "₹12,000" in note
    assert "ANOMALY_LOW" in note
