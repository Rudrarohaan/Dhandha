from datetime import date
from typing import Literal

from pydantic import BaseModel, Field

from app.accounting.types import (
    ClosingFlag,
    ClosingStatus,
    ExpenseCategory,
    PartyType,
    PaymentMode,
    TxnType,
)


class OpeningPartyItem(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    opening_balance: int = Field(ge=0)


class OnboardingRequest(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=6, max_length=128)
    business_name: str = Field(min_length=1, max_length=200)
    owner_name: str = Field(min_length=1, max_length=200)
    business_type: str = Field(default="Kirana", max_length=50)
    mobile: str = Field(min_length=6, max_length=30)
    start_date: date
    opening_cash: int = Field(ge=0)
    opening_bank: int = Field(ge=0)
    customer_openings: list[OpeningPartyItem] = Field(default_factory=list)
    supplier_openings: list[OpeningPartyItem] = Field(default_factory=list)
    opening_loans: int = Field(default=0, ge=0)


class LoginRequest(BaseModel):
    email: str
    password: str


class ForgotPasswordRequest(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    mobile: str = Field(min_length=6, max_length=30)


class ForgotPasswordResponse(BaseModel):
    delivery_channel: Literal["telegram", "mobile_verified"]
    message: str
    expires_in_minutes: int
    dev_reset_code: str | None = None


class ResetPasswordRequest(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    code: str = Field(min_length=6, max_length=12)
    new_password: str = Field(min_length=6, max_length=128)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=6, max_length=128)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    business_id: int
    business_name: str
    owner_name: str


class TelegramLinkCodeResponse(BaseModel):
    link_code: str
    expires_at: str


class BusinessUpdate(BaseModel):
    name: str | None = None
    owner_name: str | None = None
    business_type: str | None = None
    mobile: str | None = None
    anomaly_threshold_pct: int | None = Field(default=None, ge=5, le=200)


class PartyCreate(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    party_type: PartyType
    phone: str | None = Field(default=None, max_length=30)
    opening_balance: int = Field(default=0, ge=0)


class PartyUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=150)
    phone: str | None = Field(default=None, max_length=30)


class PartyOut(BaseModel):
    party_id: int
    name: str
    party_type: str
    phone: str | None
    opening_balance: int
    balance: int


class TransactionCreate(BaseModel):
    txn_type: TxnType
    txn_date: date
    total_amount: int = Field(gt=0)
    payment_mode: PaymentMode
    cash_paid_amount: int = Field(default=0, ge=0)
    bank_paid_amount: int = Field(default=0, ge=0)
    non_cash_amount: int = Field(default=0, ge=0)
    party_id: int | None = None
    expense_category: ExpenseCategory | None = None
    counter_account_code: str | None = None
    description: str = Field(default="", max_length=500)
    source: Literal["web", "telegram", "seed", "closing"] = "web"
    idempotency_key: str = Field(min_length=1, max_length=128)


class TransactionReverseRequest(BaseModel):
    idempotency_key: str = Field(min_length=1, max_length=128)
    reason: str = Field(min_length=1, max_length=300)


class TransactionEditRequest(BaseModel):
    new_transaction: TransactionCreate
    reason: str = Field(min_length=1, max_length=300)


class TransactionOut(BaseModel):
    id: int
    txn_type: str
    txn_date: str
    party_id: int | None
    party_name: str | None = None
    expense_category: str | None
    total_amount: int
    cash_paid_amount: int
    bank_paid_amount: int
    non_cash_amount: int
    credit_amount: int
    payment_mode: str
    description: str
    status: str
    source: str
    reverses_txn_id: int | None
    created_at: str


class ClosingPreviewRequest(BaseModel):
    closing_date: date
    actual_cash: int = Field(ge=0)
    actual_bank: int = Field(ge=0)
    owner_sales_estimate: int | None = Field(default=None, ge=0)


class ClosingPreviewResponse(BaseModel):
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
    flags: list[ClosingFlag]
    master_formula: dict[str, int] = Field(default_factory=dict)


class ClosingFinalizeRequest(ClosingPreviewRequest):
    negative_acknowledged: bool = False
    ai_explanation: str | None = None


class NonOperatingDayRequest(BaseModel):
    closing_date: date
    reason: str = Field(default="Shop closed / Holiday", max_length=300)


class ClosingReopenRequest(BaseModel):
    reason: str = Field(min_length=1, max_length=300)


class DailyClosingOut(BaseModel):
    id: int
    closing_date: date
    status: ClosingStatus
    opening_cash: int
    opening_bank: int
    actual_cash: int
    actual_bank: int
    derived_cash_sales: int
    derived_bank_sales: int
    credit_sales: int
    customer_refunds: int
    net_sales: int
    total_purchases: int
    total_expenses: int
    owner_sales_estimate: int | None
    unexplained_variance: int | None
    flags: list[str]
    ai_explanation: str | None
    negative_acknowledged: bool
    reopened_reason: str | None


class AIExtractRequest(BaseModel):
    text: str = Field(min_length=1, max_length=1000)
    reference_date: date | None = None
    chat_id: str | None = None


class AIExtractedPayload(BaseModel):
    type: TxnType | None = None
    party_name: str | None = None
    total_amount_paise: int | None = Field(default=None, ge=0)
    paid_amount_paise: int | None = Field(default=None, ge=0)
    cash_paid_paise: int | None = Field(default=None, ge=0)
    bank_paid_paise: int | None = Field(default=None, ge=0)
    payment_mode: PaymentMode | None = None
    category: ExpenseCategory | None = None
    txn_date: date | None = None
    description: str = ""
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    missing_fields: list[str] = Field(default_factory=list)


class AIExtractResult(BaseModel):
    log_id: int
    extracted: AIExtractedPayload
    matched_party_id: int | None = None
    matched_party_name: str | None = None
    unknown_party_name: str | None = None
    expected_party_type: PartyType | None = None
    validation_errors: list[str] = Field(default_factory=list)
    available: bool = True
    summary_text: str = ""
