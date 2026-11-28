"""Gemini AI extraction & closing explanation module (PRD Section 10).

Strictly read-only with respect to accounting: AI extracts fields or explains
already-computed numbers. Only human confirmation triggers posting.
"""

from collections.abc import Callable
from datetime import date
from decimal import Decimal, InvalidOperation
from difflib import SequenceMatcher
import json

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.accounting import books
from app.accounting.types import ClosingStatus, ExpenseCategory, PartyType, PaymentMode, TxnType
from app.config import settings
from app.models.accounting import Party
from app.models.bot_ai import AIExtractionLog
from app.models.business import Business
from app.schemas.api import AIExtractedPayload, AIExtractResult


class _GeminiExtractionSchema(BaseModel):
    txn_type: str | None = Field(
        default=None,
        description=(
            "One of: PURCHASE, EXPENSE, SUPPLIER_PAYMENT, EXPENSE_PAYMENT, CREDIT_SALE, "
            "CUSTOMER_COLLECTION, CASH_TO_BANK, BANK_TO_CASH, CUSTOMER_REFUND, "
            "CAPITAL_INTRODUCED, DRAWINGS, LOAN_RECEIVED, LOAN_REPAYMENT, LOAN_INTEREST, "
            "ASSET_PURCHASE, ASSET_SALE, OTHER_RECEIPT, OTHER_PAYMENT"
        ),
    )
    party_name: str | None = None
    total_amount_rupees: str | None = Field(
        default=None, description="Decimal string in rupees, e.g. '5000' or '250.50'"
    )
    paid_amount_rupees: str | None = Field(
        default=None, description="Amount paid/received immediately in rupees"
    )
    cash_paid_rupees: str | None = None
    bank_paid_rupees: str | None = None
    payment_mode: str | None = Field(
        default=None, description="One of: CASH, UPI, BOTH, CREDIT, NON_CASH"
    )
    expense_category: str | None = Field(
        default=None,
        description=(
            "Required when txn_type is EXPENSE. One of: RENT, ELECTRICITY, SALARY, "
            "TRANSPORTATION, TELEPHONE_INTERNET, REPAIRS_MAINTENANCE, PACKAGING, "
            "CLEANING, OTHER_EXPENSES"
        ),
    )
    txn_date: str | None = Field(default=None, description="ISO YYYY-MM-DD date if specified")
    description: str = ""
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    missing_fields: list[str] = Field(default_factory=list)


def _rupees_str_to_paise(val: str | None) -> int | None:
    if val is None or not str(val).strip():
        return None
    cleaned = str(val).strip().replace(",", "").replace("₹", "")
    try:
        dec = Decimal(cleaned)
    except InvalidOperation:
        return None
    if dec < 0:
        return None
    return int((dec * 100).to_integral_value())


def format_paise(paise: int) -> str:
    sign = "-" if paise < 0 else ""
    abs_p = abs(paise)
    rupees, rem = divmod(abs_p, 100)
    if rem == 0:
        return f"{sign}₹{rupees:,}"
    return f"{sign}₹{rupees:,}.{rem:02d}"


def _expected_party_type(txn_type: TxnType | None) -> PartyType | None:
    if txn_type in (TxnType.PURCHASE, TxnType.SUPPLIER_PAYMENT):
        return PartyType.SUPPLIER
    if txn_type in (TxnType.CREDIT_SALE, TxnType.CUSTOMER_COLLECTION):
        return PartyType.CUSTOMER
    return None


def fuzzy_match_party(
    db: Session, business_id: int, name: str, party_type: PartyType | None
) -> Party | None:
    stmt = select(Party).where(Party.business_id == business_id, Party.is_active.is_(True))
    if party_type is not None:
        stmt = stmt.where(Party.party_type == party_type.value)
    candidates = db.scalars(stmt).all()
    if not candidates:
        return None

    target = name.strip().lower()
    best_party: Party | None = None
    best_ratio = 0.0
    for p in candidates:
        cand = p.name.strip().lower()
        if cand == target:
            return p
        ratio = SequenceMatcher(None, target, cand).ratio()
        if target in cand or cand in target:
            ratio = max(ratio, 0.85)
        if ratio > best_ratio:
            best_ratio = ratio
            best_party = p

    return best_party if best_ratio >= 0.72 else None


def _generate_with_fallback(contents, config=None):
    from google import genai
    from google.genai import types

    client = genai.Client(
        api_key=settings.gemini_api_key,
        http_options=types.HttpOptions(
            timeout=12_000,
            retry_options=types.HttpRetryOptions(attempts=1),
        ),
    )
    candidates: list[str] = []
    for m in (
        settings.gemini_model,
        "gemini-3.5-flash-lite",
        "gemini-3.1-flash-lite",
        "gemini-3.8-flash",
    ):
        if m and m not in candidates:
            candidates.append(m)

    last_exc: Exception | None = None
    for model_name in candidates:
        try:
            return client.models.generate_content(
                model=model_name,
                contents=contents,
                config=config,
            )
        except Exception as exc:
            last_exc = exc
            continue
    assert last_exc is not None
    raise last_exc


def _default_gemini_caller(prompt: str) -> dict:
    from google.genai import types

    response = _generate_with_fallback(
        prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=_GeminiExtractionSchema,
            temperature=0.1,
        ),
    )
    return json.loads(response.text)


def _default_gemini_text_caller(prompt: str) -> str:
    response = _generate_with_fallback(prompt)
    return (response.text or "").strip()


def _parse_enum(enum_cls, val: str | None):
    if not val:
        return None
    try:
        return enum_cls(val.strip().upper())
    except ValueError:
        return None


def _build_confirmation_summary(
    payload: AIExtractedPayload, matched_party_name: str | None
) -> str:
    lines = ["*Extracted Entry Preview*"]
    lines.append(f"Type: {payload.type.value if payload.type else 'Unknown'}")
    if matched_party_name or payload.party_name:
        lines.append(f"Party: {matched_party_name or payload.party_name}")
    if payload.category:
        lines.append(f"Category: {payload.category.value}")
    if payload.total_amount_paise is not None:
        lines.append(f"Total: {format_paise(payload.total_amount_paise)}")
    if payload.paid_amount_paise is not None:
        lines.append(f"Paid/Received: {format_paise(payload.paid_amount_paise)}")
    if payload.payment_mode:
        lines.append(f"Mode: {payload.payment_mode.value}")
    if payload.txn_date:
        lines.append(f"Date: {payload.txn_date.isoformat()}")
    if payload.description:
        lines.append(f"Note: {payload.description}")
    return "\n".join(lines)


def extract_transaction(
    db: Session,
    business_id: int,
    raw_text: str,
    *,
    reference_date: date | None = None,
    chat_id: str | None = None,
    llm_caller: Callable[[str], dict] | None = None,
) -> AIExtractResult:
    """Extract structured transaction fields from English/Hinglish text and validate against DB."""
    biz = db.get(Business, business_id)
    if biz is None:
        raise ValueError(f"Business {business_id} not found")

    ref_date = reference_date or date.today()
    caller = llm_caller
    if caller is None:
        if not settings.gemini_api_key:
            log = AIExtractionLog(
                business_id=business_id,
                chat_id=chat_id,
                raw_input=raw_text,
                extracted_json={},
                model_name=settings.gemini_model,
                decision="FAILED",
            )
            db.add(log)
            db.commit()
            db.refresh(log)
            return AIExtractResult(
                log_id=log.id,
                extracted=AIExtractedPayload(),
                available=False,
                validation_errors=["Gemini API key is not configured"],
            )
        caller = _default_gemini_caller

    prompt = (
        "You are a bookkeeping assistant for an Indian kirana store. "
        "Extract transaction fields from the shopkeeper's English or Hinglish message.\n"
        f"Reference date (today): {ref_date.isoformat()}.\n"
        "Rules:\n"
        "- Never guess missing amounts or parties; put missing items in missing_fields and lower confidence.\n"
        "- Hinglish clues: 'maal liya'/'kharida' = PURCHASE, 'udhar becha'/'credit sale' = CREDIT_SALE, "
        "'diya' to supplier = SUPPLIER_PAYMENT or paid portion on PURCHASE, 'mila'/'vasooli' from customer = CUSTOMER_COLLECTION, "
        "'bijli'/'kiraya'/'chai'/'petrol' = EXPENSE, 'bank mein jama' = CASH_TO_BANK.\n"
        "- Output decimal rupee strings (e.g. '5000'), not paise.\n"
        f"Message: {raw_text}"
    )

    try:
        raw_dict = caller(prompt)
        parsed = _GeminiExtractionSchema.model_validate(raw_dict)
    except Exception as exc:
        log = AIExtractionLog(
            business_id=business_id,
            chat_id=chat_id,
            raw_input=raw_text,
            extracted_json={"error": str(exc)},
            model_name=settings.gemini_model,
            decision="FAILED",
        )
        db.add(log)
        db.commit()
        db.refresh(log)
        return AIExtractResult(
            log_id=log.id,
            extracted=AIExtractedPayload(),
            available=False,
            validation_errors=[f"AI extraction failed: {exc}"],
        )

    txn_type = _parse_enum(TxnType, parsed.txn_type)
    payment_mode = _parse_enum(PaymentMode, parsed.payment_mode)
    category = _parse_enum(ExpenseCategory, parsed.expense_category)
    total_paise = _rupees_str_to_paise(parsed.total_amount_rupees)
    paid_paise = _rupees_str_to_paise(parsed.paid_amount_rupees)
    cash_paise = _rupees_str_to_paise(parsed.cash_paid_rupees)
    bank_paise = _rupees_str_to_paise(parsed.bank_paid_rupees)

    txn_date = ref_date
    validation_errors: list[str] = []
    if parsed.txn_date:
        try:
            txn_date = date.fromisoformat(parsed.txn_date)
        except ValueError:
            validation_errors.append(f"Invalid extracted date: {parsed.txn_date}")

    if txn_date < biz.start_date:
        validation_errors.append(
            f"Date {txn_date.isoformat()} is before start date {biz.start_date.isoformat()}"
        )
    closing = books.get_daily_closing(db, business_id, txn_date)
    if closing and closing.status in (
        ClosingStatus.COMPLETED.value,
        ClosingStatus.NON_OPERATING.value,
    ):
        validation_errors.append(f"Date {txn_date.isoformat()} is already closed")

    missing = list(parsed.missing_fields)
    if txn_type is None and "type" not in missing:
        missing.append("type")
    if total_paise is None or total_paise <= 0:
        if "total_amount" not in missing:
            missing.append("total_amount")
    if txn_type == TxnType.EXPENSE and category is None and "category" not in missing:
        missing.append("category")

    expected_ptype = _expected_party_type(txn_type)
    matched_party_id: int | None = None
    matched_party_name: str | None = None
    unknown_party_name: str | None = None

    if parsed.party_name and parsed.party_name.strip():
        party = fuzzy_match_party(db, business_id, parsed.party_name, expected_ptype)
        if party is not None:
            matched_party_id = party.id
            matched_party_name = party.name
        else:
            unknown_party_name = parsed.party_name.strip()
    elif expected_ptype is not None and "party_name" not in missing:
        missing.append("party_name")

    if paid_paise is None and (cash_paise is not None or bank_paise is not None):
        paid_paise = (cash_paise or 0) + (bank_paise or 0)

    payload = AIExtractedPayload(
        type=txn_type,
        party_name=parsed.party_name,
        total_amount_paise=total_paise,
        paid_amount_paise=paid_paise,
        cash_paid_paise=cash_paise,
        bank_paid_paise=bank_paise,
        payment_mode=payment_mode,
        category=category,
        txn_date=txn_date,
        description=parsed.description,
        confidence=parsed.confidence,
        missing_fields=missing,
    )

    log = AIExtractionLog(
        business_id=business_id,
        chat_id=chat_id,
        raw_input=raw_text,
        extracted_json=payload.model_dump(mode="json"),
        model_name=settings.gemini_model,
        decision="PENDING",
    )
    db.add(log)
    db.commit()
    db.refresh(log)

    return AIExtractResult(
        log_id=log.id,
        extracted=payload,
        matched_party_id=matched_party_id,
        matched_party_name=matched_party_name,
        unknown_party_name=unknown_party_name,
        expected_party_type=expected_ptype,
        validation_errors=validation_errors,
        available=True,
        summary_text=_build_confirmation_summary(payload, matched_party_name),
    )


def update_extraction_decision(
    db: Session,
    business_id: int,
    log_id: int,
    decision: str,
    resulting_txn_id: int | None = None,
) -> None:
    log = db.get(AIExtractionLog, log_id)
    if log is not None and log.business_id == business_id:
        log.decision = decision
        if resulting_txn_id is not None:
            log.resulting_txn_id = resulting_txn_id
        db.commit()


def explain_closing(
    preview_data: dict,
    *,
    llm_caller: Callable[[str], str] | None = None,
) -> str:
    """Generate a short plain-English note from already-computed closing numbers."""
    fallback = (
        f"Net Sales for {preview_data['closing_date']}: {format_paise(preview_data['net_sales'])} "
        f"(Cash {format_paise(preview_data['derived_cash_sales'])}, "
        f"UPI/Bank {format_paise(preview_data['derived_bank_sales'])}, "
        f"Credit {format_paise(preview_data['unpaid_credit_sales'])})."
    )
    if preview_data.get("flags"):
        fallback += f" Flags: {', '.join(str(f) for f in preview_data['flags'])}."

    caller = llm_caller
    if caller is None:
        if not settings.gemini_api_key:
            return fallback
        caller = _default_gemini_text_caller

    safe_payload = {
        "closing_date": str(preview_data["closing_date"]),
        "net_sales": format_paise(preview_data["net_sales"]),
        "derived_cash_sales": format_paise(preview_data["derived_cash_sales"]),
        "derived_bank_sales": format_paise(preview_data["derived_bank_sales"]),
        "unpaid_credit_sales": format_paise(preview_data["unpaid_credit_sales"]),
        "customer_refunds": format_paise(preview_data["customer_refunds"]),
        "total_purchases": format_paise(preview_data["total_purchases"]),
        "total_expenses": format_paise(preview_data["total_expenses"]),
        "flags": [str(f) for f in preview_data.get("flags", [])],
    }
    prompt = (
        "Explain this daily shop closing summary to an Indian kirana owner in 2-3 short plain-English sentences. "
        "STRICT RULE: Use ONLY the exact numbers provided below. Do NOT invent or calculate any new numbers.\n"
        f"Data: {json.dumps(safe_payload)}"
    )
    try:
        note = caller(prompt)
        return note or fallback
    except Exception:
        return fallback


def _default_gemini_audio_caller(audio_bytes: bytes, mime_type: str) -> str:
    from google.genai import types

    response = _generate_with_fallback(
        [
            "Transcribe this kirana shopkeeper voice note verbatim in English or Hinglish text only.",
            types.Part.from_bytes(data=audio_bytes, mime_type=mime_type),
        ],
    )
    return (response.text or "").strip()


def transcribe_voice_note(
    audio_bytes: bytes,
    *,
    mime_type: str = "audio/ogg",
    audio_caller: Callable[[bytes, str], str] | None = None,
) -> str | None:
    """Transcribe a voice note to text for downstream AI extraction (PRD Section 10.1 stretch)."""
    caller = audio_caller
    if caller is None:
        if not settings.gemini_api_key:
            return None
        caller = _default_gemini_audio_caller
    try:
        transcript = caller(audio_bytes, mime_type)
        return transcript.strip() or None
    except Exception:
        return None
