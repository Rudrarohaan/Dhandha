"""AI extraction, decision logging, and closing explanation endpoints."""

from dataclasses import asdict

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.accounting.engine import AccountingError, preview_daily_closing
from app.ai.service import explain_closing, extract_transaction, update_extraction_decision
from app.api.auth_utils import get_current_user
from app.db import get_db
from app.models.business import Business, User
from app.schemas.api import AIExtractRequest, AIExtractResult, ClosingPreviewRequest

router = APIRouter(prefix="/api/ai", tags=["ai"])


@router.post("/extract", response_model=AIExtractResult)
def ai_extract_endpoint(
    req: AIExtractRequest,
    auth: tuple[User, Business] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _, biz = auth
    return extract_transaction(
        db,
        biz.id,
        req.text,
        reference_date=req.reference_date,
        chat_id=req.chat_id,
    )


@router.post("/extractions/{log_id}/decision")
def ai_decision_endpoint(
    log_id: int,
    decision: str,
    resulting_txn_id: int | None = None,
    auth: tuple[User, Business] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _, biz = auth
    if decision not in ("CONFIRMED", "EDITED", "CANCELLED"):
        raise HTTPException(status_code=400, detail="Invalid decision")
    update_extraction_decision(db, biz.id, log_id, decision, resulting_txn_id)
    return {"status": "ok"}


@router.post("/explain-closing")
def ai_explain_closing_endpoint(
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
    note = explain_closing(asdict(preview))
    return {"explanation": note}
