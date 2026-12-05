"""Authentication, onboarding, password reset, business settings, and Telegram link code endpoints."""

from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
import hashlib
import hmac
import logging
import secrets
import smtplib

from fastapi import APIRouter, Depends, HTTPException, status
import httpx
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
from app.config import settings
from app.db import get_db, utcnow
from app.models.business import Business, PasswordResetToken, TelegramLink, User
from app.schemas.api import (
    BusinessUpdate,
    ChangePasswordRequest,
    ForgotPasswordRequest,
    ForgotPasswordResponse,
    LoginRequest,
    OnboardingRequest,
    ResetPasswordRequest,
    TelegramLinkCodeResponse,
    TokenResponse,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api", tags=["auth-business"])

RESET_CODE_TTL_MINUTES = 15
RESET_MAX_ATTEMPTS = 5


def _as_utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt


def _hash_reset_code(user_id: int, code: str) -> str:
    payload = f"{user_id}:{code.strip()}:{settings.secret_key}".encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _send_email_reset_code(to_email: str, business_name: str, code: str) -> bool:
    if not settings.smtp_host:
        return False
    sender = settings.smtp_from or settings.smtp_user or "noreply@businesssaathi.local"
    msg = EmailMessage()
    msg["Subject"] = f"Password reset code for {business_name}"
    msg["From"] = sender
    msg["To"] = to_email
    msg.set_content(
        f"Your Business Saathi password reset code for {business_name} is: {code}\n\n"
        f"This code expires in {RESET_CODE_TTL_MINUTES} minutes. "
        "If you did not request a password reset, you can ignore this email."
    )
    try:
        if settings.smtp_port == 465:
            with smtplib.SMTP_SSL(settings.smtp_host, settings.smtp_port, timeout=10) as client:
                if settings.smtp_user and settings.smtp_password:
                    client.login(settings.smtp_user, settings.smtp_password)
                client.send_message(msg)
        else:
            with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as client:
                if settings.smtp_use_tls:
                    client.starttls()
                if settings.smtp_user and settings.smtp_password:
                    client.login(settings.smtp_user, settings.smtp_password)
                client.send_message(msg)
        return True
    except Exception as exc:
        logger.warning("Failed sending SMTP password reset email: %s", exc)
        return False


def _send_telegram_reset_code(chat_id: str, business_name: str, code: str) -> bool:
    if not settings.telegram_bot_token or settings.telegram_mode == "disabled":
        return False
    url = f"https://api.telegram.org/bot{settings.telegram_bot_token}/sendMessage"
    text = (
        f"Password reset code for {business_name}: {code}\n"
        f"Valid for {RESET_CODE_TTL_MINUTES} minutes. Ignore if you did not request this."
    )
    try:
        resp = httpx.post(url, json={"chat_id": chat_id, "text": text}, timeout=5.0)
        return resp.is_success
    except httpx.HTTPError as exc:
        logger.warning("Failed sending Telegram password reset code: %s", exc)
        return False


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


@router.post("/auth/forgot-password", response_model=ForgotPasswordResponse)
def forgot_password(req: ForgotPasswordRequest, db: Session = Depends(get_db)):
    user = get_user_by_email(db, req.email)
    biz = db.get(Business, user.business_id) if user is not None else None
    if user is None or biz is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No account found with this email",
        )

    now = utcnow()
    active_tokens = db.scalars(
        select(PasswordResetToken).where(
            PasswordResetToken.user_id == user.id,
            PasswordResetToken.used_at.is_(None),
        )
    ).all()
    for row in active_tokens:
        row.used_at = now

    code = f"{secrets.randbelow(900000) + 100000}"
    expires_at = now + timedelta(minutes=RESET_CODE_TTL_MINUTES)

    sent_via_email = _send_email_reset_code(user.email, biz.name, code)
    sent_via_telegram = False
    if not sent_via_email:
        telegram_link = db.scalar(
            select(TelegramLink).where(
                TelegramLink.user_id == user.id,
                TelegramLink.chat_id.is_not(None),
            )
        )
        sent_via_telegram = (
            telegram_link is not None
            and telegram_link.chat_id is not None
            and _send_telegram_reset_code(telegram_link.chat_id, biz.name, code)
        )

    if not sent_via_email and not sent_via_telegram and not settings.allow_dev_reset_code:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Email delivery is not configured and Telegram is not linked.",
        )

    channel = "email" if sent_via_email else ("telegram" if sent_via_telegram else "dev_preview")
    db.add(
        PasswordResetToken(
            user_id=user.id,
            code_hash=_hash_reset_code(user.id, code),
            channel=channel,
            expires_at=expires_at,
        )
    )
    db.commit()

    if sent_via_email:
        return ForgotPasswordResponse(
            delivery_channel="email",
            message=f"A 6-digit reset code has been sent to {user.email}.",
            expires_in_minutes=RESET_CODE_TTL_MINUTES,
            dev_reset_code=None,
        )

    if sent_via_telegram:
        return ForgotPasswordResponse(
            delivery_channel="telegram",
            message="A 6-digit reset code has been sent to your linked Telegram chat.",
            expires_in_minutes=RESET_CODE_TTL_MINUTES,
            dev_reset_code=None,
        )

    return ForgotPasswordResponse(
        delivery_channel="dev_preview",
        message="Email/Telegram delivery is not configured locally. Use the one-time reset code below.",
        expires_in_minutes=RESET_CODE_TTL_MINUTES,
        dev_reset_code=code,
    )


@router.post("/auth/reset-password")
def reset_password(req: ResetPasswordRequest, db: Session = Depends(get_db)):
    user = get_user_by_email(db, req.email)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired reset code",
        )

    now = utcnow()
    token_row = db.scalar(
        select(PasswordResetToken)
        .where(
            PasswordResetToken.user_id == user.id,
            PasswordResetToken.used_at.is_(None),
        )
        .order_by(PasswordResetToken.id.desc())
    )
    if (
        token_row is None
        or _as_utc(token_row.expires_at) < now
        or token_row.attempts >= RESET_MAX_ATTEMPTS
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired reset code",
        )

    expected_hash = _hash_reset_code(user.id, req.code)
    if not hmac.compare_digest(token_row.code_hash, expected_hash):
        token_row.attempts += 1
        if token_row.attempts >= RESET_MAX_ATTEMPTS:
            token_row.used_at = now
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired reset code",
        )

    user.password_hash = hash_password(req.new_password)
    token_row.used_at = now
    db.commit()
    return {
        "status": "ok",
        "message": "Password has been reset. You can now sign in with your new password.",
    }


@router.post("/auth/change-password")
def change_password(
    req: ChangePasswordRequest,
    auth: tuple[User, Business] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    user, _ = auth
    if not verify_password(req.current_password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Current password is incorrect",
        )
    user.password_hash = hash_password(req.new_password)
    db.commit()
    return {"status": "ok", "message": "Password updated successfully."}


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
