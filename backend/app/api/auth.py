"""Authentication, onboarding, business settings, and Telegram link code endpoints."""

import secrets
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.accounting import books
from app.accounting.chart import LOANS_CODE
from app.accounting.engine import AccountingError, bootstrap_business
from app.api.auth_utils import (
    create_access_token,
    get_current_user,
    get_user_by_email,
    hash_password,
    verify_password,
)
from app.db import get_db, utcnow
from app.models.business import Business, TelegramLink, User
from app.schemas.api import (
    BusinessUpdate,
    LoginRequest,
    OnboardingRequest,
    TelegramLinkCodeResponse,
    TokenResponse,
)

router = APIRouter(prefix="/api", tags=["auth-business"])


@router.post("/onboarding", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def onboard_business(req: OnboardingRequest, db: Session = Depends(get_db)):
    if get_user_by_email(db, req.email) is not None:
        raise HTTPException(status_code=409, detail="Email is already registered")

    try:
        biz = bootstrap_business(
            db,
            name=req.business_name,
            owner_name=req.owner_name,
            business_type=req.business_type,
            mobile=req.mobile,
            start_date=req.start_date,
            opening_cash=req.opening_cash,
            opening_bank=req.opening_bank,
            customer_openings=[(c.name, c.opening_balance) for c in req.customer_openings],
            supplier_openings=[(s.name, s.opening_balance) for s in req.supplier_openings],
            opening_loans=req.opening_loans,
        )
    except AccountingError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    user = User(
        business_id=biz.id,
        email=req.email.strip().lower(),
        password_hash=hash_password(req.password),
        role="owner",
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    token = create_access_token(user.id, biz.id)
    return TokenResponse(
        access_token=token,
        business_id=biz.id,
        business_name=biz.name,
        owner_name=biz.owner_name,
    )


@router.post("/auth/login", response_model=TokenResponse)
def login(req: LoginRequest, db: Session = Depends(get_db)):
    user = get_user_by_email(db, req.email)
    if user is None or not verify_password(req.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )
    biz = db.get(Business, user.business_id)
    if biz is None:
        raise HTTPException(status_code=404, detail="Business not found")

    token = create_access_token(user.id, biz.id)
    return TokenResponse(
        access_token=token,
        business_id=biz.id,
        business_name=biz.name,
        owner_name=biz.owner_name,
    )


@router.post("/auth/telegram-link-code", response_model=TelegramLinkCodeResponse)
def generate_telegram_link_code(
    auth: tuple[User, Business] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    user, biz = auth
    code = f"{secrets.randbelow(900000) + 100000}"
    expires_at = utcnow() + timedelta(minutes=15)

    link = db.scalar(
        select(TelegramLink).where(
            TelegramLink.business_id == biz.id,
            TelegramLink.user_id == user.id,
        )
    )
    if link is None:
        link = TelegramLink(
            business_id=biz.id,
            user_id=user.id,
            link_code=code,
            code_expires_at=expires_at,
        )
        db.add(link)
    else:
        link.link_code = code
        link.code_expires_at = expires_at
    db.commit()
    return TelegramLinkCodeResponse(link_code=code, expires_at=expires_at.isoformat())


@router.get("/business")
def get_business(
    auth: tuple[User, Business] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _, biz = auth
    telegram_links = db.scalars(
        select(TelegramLink).where(
            TelegramLink.business_id == biz.id,
            TelegramLink.chat_id.is_not(None),
        )
    ).all()
    return {
        "id": biz.id,
        "name": biz.name,
        "owner_name": biz.owner_name,
        "business_type": biz.business_type,
        "mobile": biz.mobile,
        "language": biz.language,
        "start_date": biz.start_date.isoformat(),
        "anomaly_threshold_pct": biz.anomaly_threshold_pct,
        "loans_balance": books.get_account_balance(db, biz.id, LOANS_CODE),
        "telegram_linked": len(telegram_links) > 0,
    }


@router.patch("/business")
def update_business(
    req: BusinessUpdate,
    auth: tuple[User, Business] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _, biz = auth
    if req.name is not None:
        biz.name = req.name.strip()
    if req.owner_name is not None:
        biz.owner_name = req.owner_name.strip()
    if req.business_type is not None:
        biz.business_type = req.business_type.strip()
    if req.mobile is not None:
        biz.mobile = req.mobile.strip()
    if req.anomaly_threshold_pct is not None:
        biz.anomaly_threshold_pct = req.anomaly_threshold_pct
    db.commit()
    db.refresh(biz)
    return {
        "id": biz.id,
        "name": biz.name,
        "owner_name": biz.owner_name,
        "business_type": biz.business_type,
        "mobile": biz.mobile,
        "anomaly_threshold_pct": biz.anomaly_threshold_pct,
    }
