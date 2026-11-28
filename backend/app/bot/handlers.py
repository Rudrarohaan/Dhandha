"""python-telegram-bot handlers backed by persistent conversation_state (PRD Section 11)."""

from dataclasses import asdict
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
import logging

from sqlalchemy import select
from sqlalchemy.orm import Session
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from app.accounting import books, books_queries
from app.accounting.chart import BANK_CODE, CASH_CODE
from app.accounting.engine import (
    AccountingError,
    ClosedDayLockedError,
    NegativeSalesNotAcknowledgedError,
    PostTransactionCmd,
    PreviousDayPendingError,
    create_party,
    finalize_daily_closing,
    post_transaction,
    preview_daily_closing,
)
from app.accounting.types import (
    ExpenseCategory,
    PartyType,
    PaymentMode,
    TxnType,
)
from app.ai.service import (
    explain_closing,
    extract_transaction,
    format_paise,
    transcribe_voice_note,
    update_extraction_decision,
)
from app.config import settings
from app.db import SessionLocal, utcnow
from app.i18n.en import STRINGS
from app.models.accounting import Party, Transaction
from app.models.bot_ai import ConversationState
from app.models.business import Business, TelegramLink

logger = logging.getLogger(__name__)
FLOW_TTL_MINUTES = 15


def _parse_rupees_to_paise(text: str) -> int | None:
    cleaned = text.strip().replace(",", "").replace("₹", "")
    try:
        dec = Decimal(cleaned)
    except InvalidOperation:
        return None
    if dec < 0:
        return None
    return int((dec * 100).to_integral_value())


def _main_menu_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("Purchase", callback_data="menu:PURCHASE"),
                InlineKeyboardButton("Expense", callback_data="menu:EXPENSE"),
            ],
            [
                InlineKeyboardButton("Cash & Bank", callback_data="menu:CASH_BANK"),
                InlineKeyboardButton("Customer Credit", callback_data="menu:CUSTOMER_CREDIT"),
            ],
            [
                InlineKeyboardButton("Supplier Credit", callback_data="menu:SUPPLIER_CREDIT"),
                InlineKeyboardButton("Capital & Others", callback_data="menu:CAPITAL_OTHER"),
            ],
            [
                InlineKeyboardButton("Sales Summary", callback_data="menu:SALES_SUMMARY"),
                InlineKeyboardButton("View Books", callback_data="menu:VIEW_BOOKS"),
            ],
            [InlineKeyboardButton("Daily Closing", callback_data="menu:DAILY_CLOSING")],
        ]
    )


def _cancel_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([[InlineKeyboardButton(STRINGS["btn_cancel"], callback_data="flow:CANCEL")]])


def _as_utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt


def _get_or_create_state(db: Session, chat_id: str) -> ConversationState:
    state = db.scalar(select(ConversationState).where(ConversationState.chat_id == chat_id))
    if state is None:
        state = ConversationState(chat_id=chat_id, step="IDLE", collected_data={})
        db.add(state)
        db.flush()
    if state.expires_at and _as_utc(state.expires_at) < utcnow() and state.step != "IDLE":
        state.step = "IDLE"
        state.flow_type = None
        state.collected_data = {}
        state.expires_at = None
        state.collected_data = {"_expired_notice": True}
    return state


def _reset_state(state: ConversationState) -> None:
    state.step = "IDLE"
    state.flow_type = None
    state.collected_data = {}
    state.expires_at = None


def _touch_expiry(state: ConversationState) -> None:
    state.expires_at = utcnow() + timedelta(minutes=FLOW_TTL_MINUTES)


def _resolve_business(db: Session, chat_id: str) -> Business | None:
    link = db.scalar(select(TelegramLink).where(TelegramLink.chat_id == chat_id))
    if link is None:
        return None
    return db.get(Business, link.business_id)


async def cmd_start(update: Update, _context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.effective_chat is None or update.message is None:
        return
    chat_id = str(update.effective_chat.id)
    with SessionLocal() as db:
        biz = _resolve_business(db, chat_id)
        if biz is None:
            await update.message.reply_text(STRINGS["link_required"], parse_mode="Markdown")
            return
        state = _get_or_create_state(db, chat_id)
        state.business_id = biz.id
        _reset_state(state)
        db.commit()
    await update.message.reply_text(
        STRINGS["welcome"], parse_mode="Markdown", reply_markup=_main_menu_keyboard()
    )


async def cmd_link(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.effective_chat is None or update.message is None:
        return
    chat_id = str(update.effective_chat.id)
    if not context.args:
        await update.message.reply_text("Usage: `/link 123456`", parse_mode="Markdown")
        return
    code = context.args[0].strip()

    with SessionLocal() as db:
        link = db.scalar(select(TelegramLink).where(TelegramLink.link_code == code))
        if link is None or (link.code_expires_at and _as_utc(link.code_expires_at) < utcnow()):
            await update.message.reply_text(STRINGS["link_invalid"])
            return
        link.chat_id = chat_id
        link.linked_at = utcnow()
        link.link_code = None
        biz = db.get(Business, link.business_id)
        state = _get_or_create_state(db, chat_id)
        state.business_id = link.business_id
        _reset_state(state)
        db.commit()
        biz_name = biz.name if biz else "your shop"

    await update.message.reply_text(
        STRINGS["link_success"].format(business_name=biz_name),
        parse_mode="Markdown",
        reply_markup=_main_menu_keyboard(),
    )


def _post_from_collected(db: Session, biz_id: int, data: dict, idem_key: str) -> tuple[str, int]:
    txn_type = TxnType(data["txn_type"])
    mode = PaymentMode(data.get("payment_mode", PaymentMode.CASH.value))
    total = int(data["total_amount"])
    cash_paid = int(data.get("cash_paid_amount", 0))
    bank_paid = int(data.get("bank_paid_amount", 0))
    txn_date = date.fromisoformat(data.get("txn_date", date.today().isoformat()))
    cat = ExpenseCategory(data["expense_category"]) if data.get("expense_category") else None

    txn = post_transaction(
        db,
        biz_id,
        PostTransactionCmd(
            txn_type=txn_type,
            txn_date=txn_date,
            total_amount=total,
            payment_mode=mode,
            cash_paid_amount=cash_paid,
            bank_paid_amount=bank_paid,
            party_id=data.get("party_id"),
            expense_category=cat,
            description=data.get("description", ""),
            source="telegram",
            idempotency_key=idem_key,
        ),
    )
    if data.get("ai_log_id"):
        update_extraction_decision(db, biz_id, int(data["ai_log_id"]), "CONFIRMED", txn.id)

    cash_bal = format_paise(books.get_account_balance(db, biz_id, CASH_CODE))
    bank_bal = format_paise(books.get_account_balance(db, biz_id, BANK_CODE))
    return STRINGS["posted_success"].format(cash=cash_bal, bank=bank_bal), txn.id


def _confirmation_text(data: dict) -> str:
    lines = ["*Confirm Entry*"]
    lines.append(f"Type: `{data['txn_type']}`")
    if data.get("party_name"):
        lines.append(f"Party: {data['party_name']}")
    if data.get("expense_category"):
        lines.append(f"Category: {data['expense_category']}")
    lines.append(f"Total: {format_paise(int(data['total_amount']))}")
    paid = int(data.get("cash_paid_amount", 0)) + int(data.get("bank_paid_amount", 0))
    if paid > 0:
        lines.append(f"Paid/Received now: {format_paise(paid)}")
    lines.append(f"Mode: {data.get('payment_mode', 'CASH')}")
    lines.append(f"Date: {data.get('txn_date', date.today().isoformat())}")
    return "\n".join(lines)


def _party_picker_kb(db: Session, biz_id: int, party_type: PartyType) -> InlineKeyboardMarkup:
    parties = db.scalars(
        select(Party)
        .where(Party.business_id == biz_id, Party.party_type == party_type.value, Party.is_active.is_(True))
        .order_by(Party.name)
        .limit(12)
    ).all()
    rows = [
        [InlineKeyboardButton(p.name, callback_data=f"party:{p.id}")] for p in parties
    ]
    rows.append([InlineKeyboardButton("+ New Party", callback_data=f"party_new:{party_type.value}")])
    rows.append([InlineKeyboardButton(STRINGS["btn_cancel"], callback_data="flow:CANCEL")])
    return InlineKeyboardMarkup(rows)


async def handle_callback(update: Update, _context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if query is None or update.effective_chat is None:
        return
    await query.answer()
    chat_id = str(update.effective_chat.id)
    cb = query.data or ""

    with SessionLocal() as db:
        biz = _resolve_business(db, chat_id)
        if biz is None:
            await query.edit_message_text(STRINGS["link_required"], parse_mode="Markdown")
            return
        state = _get_or_create_state(db, chat_id)
        state.business_id = biz.id

        if cb == "flow:CANCEL":
            ai_log_id = state.collected_data.get("ai_log_id")
            if ai_log_id:
                update_extraction_decision(db, biz.id, int(ai_log_id), "CANCELLED")
            _reset_state(state)
            db.commit()
            await query.edit_message_text(STRINGS["cancelled"], reply_markup=_main_menu_keyboard())
            return

        if cb == "flow:CONFIRM":
            idem_key = f"tg-{chat_id}-{query.id}"
            already = db.scalar(
                select(Transaction.id).where(
                    Transaction.business_id == biz.id,
                    Transaction.idempotency_key == idem_key,
                )
            )
            if already is not None:
                await query.edit_message_text(
                    STRINGS["duplicate_tap"], reply_markup=_main_menu_keyboard()
                )
                return
            if state.step != "CONFIRM" or "txn_type" not in state.collected_data:
                _reset_state(state)
                db.commit()
                await query.edit_message_text(
                    STRINGS["flow_expired"], reply_markup=_main_menu_keyboard()
                )
                return
            try:
                msg, _ = _post_from_collected(db, biz.id, state.collected_data, idem_key)
                _reset_state(state)
                db.commit()
                await query.edit_message_text(msg, reply_markup=_main_menu_keyboard())
            except (ClosedDayLockedError, AccountingError) as exc:
                _reset_state(state)
                db.commit()
                await query.edit_message_text(f"Error: {exc}", reply_markup=_main_menu_keyboard())
            return

        if cb == "ai:CREATE_PARTY":
            data = dict(state.collected_data)
            p_name = data.get("unknown_party_name")
            p_type = PartyType(data["expected_party_type"])
            party = create_party(db, biz.id, p_name, p_type)
            data["party_id"] = party.id
            data["party_name"] = party.name
            data.pop("unknown_party_name", None)
            state.collected_data = data
            _touch_expiry(state)
            db.commit()
            kb = InlineKeyboardMarkup(
                [
                    [InlineKeyboardButton(STRINGS["btn_confirm"], callback_data="flow:CONFIRM")],
                    [InlineKeyboardButton(STRINGS["btn_cancel"], callback_data="flow:CANCEL")],
                ]
            )
            await query.edit_message_text(
                f"Created {p_type.value.title()} *{party.name}*.\n\n{_confirmation_text(data)}",
                parse_mode="Markdown",
                reply_markup=kb,
            )
            return

        if cb.startswith("menu:"):
            section = cb.split(":", 1)[1]
            today = date.today()
            if section == "SALES_SUMMARY":
                ov = books_queries.get_overview(db, biz.id, today, today)
                txt = (
                    f"*Today ({today.isoformat()})*\n"
                    f"Sales: {format_paise(ov['sales_total'])}\n"
                    f"Purchases: {format_paise(ov['purchases_total'])}\n"
                    f"Expenses: {format_paise(ov['expenses_total'])}\n"
                    f"Closing Status: {ov['closing_status']}"
                )
                await query.edit_message_text(txt, parse_mode="Markdown", reply_markup=_main_menu_keyboard())
                return

            if section == "VIEW_BOOKS":
                ov = books_queries.get_overview(db, biz.id, today, today)
                txt = (
                    f"*Live Books Summary (as of {today.isoformat()})*\n"
                    f"Cash Balance: {format_paise(ov['cash_balance'])}\n"
                    f"Bank/UPI Balance: {format_paise(ov['bank_balance'])}\n"
                    f"Combined Liquid: {format_paise(ov['combined_balance'])}\n"
                    f"Customer Receivable: {format_paise(ov['customer_outstanding'])}\n"
                    f"Supplier Payable: {format_paise(ov['supplier_outstanding'])}\n"
                    f"Expense Payable: {format_paise(ov['expense_payable'])}"
                )
                await query.edit_message_text(txt, parse_mode="Markdown", reply_markup=_main_menu_keyboard())
                return

            if section == "PURCHASE":
                state.flow_type = "GUIDED_TXN"
                state.step = "PICK_PARTY"
                state.collected_data = {"txn_type": TxnType.PURCHASE.value, "txn_date": today.isoformat()}
                _touch_expiry(state)
                db.commit()
                await query.edit_message_text(
                    "Select Supplier for Purchase:",
                    reply_markup=_party_picker_kb(db, biz.id, PartyType.SUPPLIER),
                )
                return

            if section == "EXPENSE":
                state.flow_type = "GUIDED_TXN"
                state.step = "PICK_EXPENSE_CAT"
                state.collected_data = {"txn_type": TxnType.EXPENSE.value, "txn_date": today.isoformat()}
                _touch_expiry(state)
                db.commit()
                cats = [
                    [InlineKeyboardButton(c.value.replace("_", " ").title(), callback_data=f"expcat:{c.value}")]
                    for c in ExpenseCategory
                ]
                cats.append([InlineKeyboardButton(STRINGS["btn_cancel"], callback_data="flow:CANCEL")])
                await query.edit_message_text("Choose Expense Category:", reply_markup=InlineKeyboardMarkup(cats))
                return

            if section == "CUSTOMER_CREDIT":
                kb = InlineKeyboardMarkup(
                    [
                        [InlineKeyboardButton("Credit Sale", callback_data="subtxn:CREDIT_SALE")],
                        [InlineKeyboardButton("Customer Collection", callback_data="subtxn:CUSTOMER_COLLECTION")],
                        [InlineKeyboardButton(STRINGS["btn_cancel"], callback_data="flow:CANCEL")],
                    ]
                )
                await query.edit_message_text("Customer Credit:", reply_markup=kb)
                return

            if section == "SUPPLIER_CREDIT":
                state.flow_type = "GUIDED_TXN"
                state.step = "PICK_PARTY"
                state.collected_data = {
                    "txn_type": TxnType.SUPPLIER_PAYMENT.value,
                    "txn_date": today.isoformat(),
                }
                _touch_expiry(state)
                db.commit()
                await query.edit_message_text(
                    "Select Supplier to pay:",
                    reply_markup=_party_picker_kb(db, biz.id, PartyType.SUPPLIER),
                )
                return

            if section == "CASH_BANK":
                kb = InlineKeyboardMarkup(
                    [
                        [InlineKeyboardButton("Cash -> Bank", callback_data="subtxn:CASH_TO_BANK")],
                        [InlineKeyboardButton("Bank -> Cash", callback_data="subtxn:BANK_TO_CASH")],
                        [InlineKeyboardButton("Customer Refund", callback_data="subtxn:CUSTOMER_REFUND")],
                        [InlineKeyboardButton(STRINGS["btn_cancel"], callback_data="flow:CANCEL")],
                    ]
                )
                await query.edit_message_text("Cash & Bank:", reply_markup=kb)
                return

            if section == "CAPITAL_OTHER":
                kb = InlineKeyboardMarkup(
                    [
                        [InlineKeyboardButton("Capital Introduced", callback_data="subtxn:CAPITAL_INTRODUCED")],
                        [InlineKeyboardButton("Drawings", callback_data="subtxn:DRAWINGS")],
                        [InlineKeyboardButton("Loan Received", callback_data="subtxn:LOAN_RECEIVED")],
                        [InlineKeyboardButton("Loan Repayment", callback_data="subtxn:LOAN_REPAYMENT")],
                        [InlineKeyboardButton("Asset Purchase", callback_data="subtxn:ASSET_PURCHASE")],
                        [InlineKeyboardButton("Other Receipt", callback_data="subtxn:OTHER_RECEIPT")],
                        [InlineKeyboardButton(STRINGS["btn_cancel"], callback_data="flow:CANCEL")],
                    ]
                )
                await query.edit_message_text("Capital & Others:", reply_markup=kb)
                return

            if section == "DAILY_CLOSING":
                state.flow_type = "DAILY_CLOSING"
                state.step = "CLOSING_CASH"
                state.collected_data = {"closing_date": today.isoformat()}
                _touch_expiry(state)
                db.commit()
                await query.edit_message_text(
                    f"Daily Closing for *{today.isoformat()}*.\nEnter actual physical *Cash* count (in rupees):",
                    parse_mode="Markdown",
                    reply_markup=_cancel_kb(),
                )
                return

        if cb.startswith("subtxn:"):
            t = TxnType(cb.split(":", 1)[1])
            state.flow_type = "GUIDED_TXN"
            state.collected_data = {"txn_type": t.value, "txn_date": date.today().isoformat()}
            _touch_expiry(state)
            if t in (TxnType.CREDIT_SALE, TxnType.CUSTOMER_COLLECTION):
                state.step = "PICK_PARTY"
                db.commit()
                await query.edit_message_text(
                    "Select Customer:",
                    reply_markup=_party_picker_kb(db, biz.id, PartyType.CUSTOMER),
                )
            else:
                state.step = "ENTER_TOTAL"
                db.commit()
                await query.edit_message_text("Enter total amount in rupees:", reply_markup=_cancel_kb())
            return

        if cb.startswith("party:"):
            pid = int(cb.split(":", 1)[1])
            party = db.get(Party, pid)
            data = dict(state.collected_data)
            data["party_id"] = pid
            data["party_name"] = party.name if party else ""
            state.collected_data = data
            state.step = "ENTER_TOTAL"
            _touch_expiry(state)
            db.commit()
            await query.edit_message_text("Enter total amount in rupees:", reply_markup=_cancel_kb())
            return

        if cb.startswith("party_new:"):
            ptype = cb.split(":", 1)[1]
            data = dict(state.collected_data)
            data["new_party_type"] = ptype
            state.collected_data = data
            state.step = "ENTER_NEW_PARTY_NAME"
            _touch_expiry(state)
            db.commit()
            await query.edit_message_text("Enter the new party's name:", reply_markup=_cancel_kb())
            return

        if cb.startswith("expcat:"):
            cat = cb.split(":", 1)[1]
            data = dict(state.collected_data)
            data["expense_category"] = cat
            state.collected_data = data
            state.step = "ENTER_TOTAL"
            _touch_expiry(state)
            db.commit()
            await query.edit_message_text("Enter expense amount in rupees:", reply_markup=_cancel_kb())
            return

        if cb.startswith("mode:"):
            mode = cb.split(":", 1)[1]
            data = dict(state.collected_data)
            data["payment_mode"] = mode
            total = int(data["total_amount"])
            txn_type = TxnType(data["txn_type"])
            if mode == PaymentMode.CREDIT.value:
                data["cash_paid_amount"] = 0
                data["bank_paid_amount"] = 0
            elif txn_type in (TxnType.PURCHASE, TxnType.EXPENSE, TxnType.CREDIT_SALE):
                state.collected_data = data
                state.step = "ENTER_PAID"
                _touch_expiry(state)
                db.commit()
                await query.edit_message_text(
                    f"Total is {format_paise(total)}. How much paid/received immediately in {mode}? (Enter `0` if full credit):",
                    parse_mode="Markdown",
                    reply_markup=_cancel_kb(),
                )
                return
            else:
                if mode == PaymentMode.CASH.value:
                    data["cash_paid_amount"] = total
                    data["bank_paid_amount"] = 0
                else:
                    data["cash_paid_amount"] = 0
                    data["bank_paid_amount"] = total

            state.collected_data = data
            state.step = "CONFIRM"
            _touch_expiry(state)
            db.commit()
            kb = InlineKeyboardMarkup(
                [
                    [InlineKeyboardButton(STRINGS["btn_confirm"], callback_data="flow:CONFIRM")],
                    [InlineKeyboardButton(STRINGS["btn_cancel"], callback_data="flow:CANCEL")],
                ]
            )
            await query.edit_message_text(
                _confirmation_text(data), parse_mode="Markdown", reply_markup=kb
            )
            return

        if cb == "closing:OUTFLOW_YES":
            _reset_state(state)
            db.commit()
            await query.edit_message_text(
                "Please record the missing payment first, then tap Daily Closing again.",
                reply_markup=_main_menu_keyboard(),
            )
            return

        if cb == "closing:OUTFLOW_NO":
            state.step = "CLOSING_ESTIMATE"
            _touch_expiry(state)
            db.commit()
            kb = InlineKeyboardMarkup(
                [
                    [InlineKeyboardButton(STRINGS["btn_skip"], callback_data="closing:SKIP_ESTIMATE")],
                    [InlineKeyboardButton(STRINGS["btn_cancel"], callback_data="flow:CANCEL")],
                ]
            )
            await query.edit_message_text(
                STRINGS["closing_owner_estimate_prompt"], reply_markup=kb
            )
            return

        if cb == "closing:SKIP_ESTIMATE":
            await _show_closing_preview(query, db, biz, state, estimate=None)
            return

        if cb in ("closing:CONFIRM", "closing:ACK_CONFIRM"):
            ack = cb == "closing:ACK_CONFIRM"
            data = state.collected_data
            try:
                closing = finalize_daily_closing(
                    db,
                    biz.id,
                    date.fromisoformat(data["closing_date"]),
                    actual_cash=int(data["actual_cash"]),
                    actual_bank=int(data["actual_bank"]),
                    owner_sales_estimate=data.get("owner_sales_estimate"),
                    negative_acknowledged=ack,
                    ai_explanation=data.get("ai_explanation"),
                )
                _reset_state(state)
                db.commit()
                await query.edit_message_text(
                    f"Day *{closing.closing_date.isoformat()}* closed!\n"
                    f"Net Sales: {format_paise(closing.net_sales)}\n"
                    f"Cash: {format_paise(closing.actual_cash)} | Bank/UPI: {format_paise(closing.actual_bank)}",
                    parse_mode="Markdown",
                    reply_markup=_main_menu_keyboard(),
                )
            except NegativeSalesNotAcknowledgedError:
                kb = InlineKeyboardMarkup(
                    [
                        [
                            InlineKeyboardButton(
                                STRINGS["btn_acknowledge_confirm"],
                                callback_data="closing:ACK_CONFIRM",
                            )
                        ],
                        [InlineKeyboardButton(STRINGS["btn_cancel"], callback_data="flow:CANCEL")],
                    ]
                )
                await query.edit_message_text(
                    STRINGS["closing_negative_warning"].format(
                        net_sales=format_paise(int(data.get("preview_net_sales", 0)))
                    ),
                    reply_markup=kb,
                )
            except (PreviousDayPendingError, ClosedDayLockedError, AccountingError) as exc:
                _reset_state(state)
                db.commit()
                await query.edit_message_text(f"Cannot close: {exc}", reply_markup=_main_menu_keyboard())
            return


async def _show_closing_preview(query, db: Session, biz: Business, state: ConversationState, estimate: int | None):
    data = dict(state.collected_data)
    data["owner_sales_estimate"] = estimate
    preview = preview_daily_closing(
        db,
        biz.id,
        date.fromisoformat(data["closing_date"]),
        actual_cash=int(data["actual_cash"]),
        actual_bank=int(data["actual_bank"]),
        owner_sales_estimate=estimate,
    )
    note = explain_closing(asdict(preview))
    data["ai_explanation"] = note
    data["preview_net_sales"] = preview.net_sales
    state.collected_data = data
    state.step = "CLOSING_CONFIRM"
    _touch_expiry(state)
    db.commit()

    lines = [
        f"*Daily Closing Preview ({preview.closing_date.isoformat()})*",
        f"Opening Combined: {format_paise(preview.opening_combined)}",
        f"Closing Cash: {format_paise(preview.actual_cash)} | Bank/UPI: {format_paise(preview.actual_bank)}",
        f"Derived Cash Sales: {format_paise(preview.derived_cash_sales)}",
        f"Derived Bank/UPI Sales: {format_paise(preview.derived_bank_sales)}",
        f"Credit Sales: {format_paise(preview.unpaid_credit_sales)}",
        f"Refunds: {format_paise(preview.customer_refunds)}",
        f"*Net Sales: {format_paise(preview.net_sales)}*",
    ]
    if preview.unexplained_variance is not None:
        lines.append(f"Estimate Variance: {format_paise(preview.unexplained_variance)}")
    if preview.flags:
        lines.append(f"Flags: {', '.join(f.value for f in preview.flags)}")
    lines.append(f"\n_{note}_")

    confirm_cb = (
        "closing:ACK_CONFIRM"
        if (preview.net_sales <= 0 or preview.derived_cash_and_bank_sales < 0)
        else "closing:CONFIRM"
    )
    confirm_label = (
        STRINGS["btn_acknowledge_confirm"]
        if confirm_cb == "closing:ACK_CONFIRM"
        else STRINGS["btn_confirm"]
    )
    kb = InlineKeyboardMarkup(
        [
            [InlineKeyboardButton(confirm_label, callback_data=confirm_cb)],
            [InlineKeyboardButton(STRINGS["btn_cancel"], callback_data="flow:CANCEL")],
        ]
    )
    if hasattr(query, "edit_message_text"):
        await query.edit_message_text("\n".join(lines), parse_mode="Markdown", reply_markup=kb)
    else:
        await query.reply_text("\n".join(lines), parse_mode="Markdown", reply_markup=kb)


async def handle_message(update: Update, _context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.effective_chat is None or update.message is None or not update.message.text:
        return
    chat_id = str(update.effective_chat.id)
    text = update.message.text.strip()

    with SessionLocal() as db:
        biz = _resolve_business(db, chat_id)
        if biz is None:
            await update.message.reply_text(STRINGS["link_required"], parse_mode="Markdown")
            return
        state = _get_or_create_state(db, chat_id)
        state.business_id = biz.id
        data_copy = dict(state.collected_data)
        expired_notice = data_copy.pop("_expired_notice", False)
        if expired_notice:
            state.collected_data = data_copy

        if state.step == "ENTER_NEW_PARTY_NAME":
            data = dict(state.collected_data)
            ptype = PartyType(data.pop("new_party_type"))
            party = create_party(db, biz.id, text, ptype)
            data["party_id"] = party.id
            data["party_name"] = party.name
            state.collected_data = data
            state.step = "ENTER_TOTAL"
            _touch_expiry(state)
            db.commit()
            await update.message.reply_text(
                f"Added {party.name}. Enter total amount in rupees:", reply_markup=_cancel_kb()
            )
            return

        if state.step == "ENTER_TOTAL":
            paise = _parse_rupees_to_paise(text)
            if paise is None or paise <= 0:
                await update.message.reply_text("Please enter a valid positive amount in rupees.")
                return
            data = dict(state.collected_data)
            data["total_amount"] = paise
            txn_type = TxnType(data["txn_type"])
            if txn_type in (TxnType.CASH_TO_BANK, TxnType.BANK_TO_CASH):
                data["payment_mode"] = PaymentMode.CASH.value if txn_type == TxnType.CASH_TO_BANK else PaymentMode.UPI.value
                state.collected_data = data
                state.step = "CONFIRM"
                _touch_expiry(state)
                db.commit()
                kb = InlineKeyboardMarkup(
                    [
                        [InlineKeyboardButton(STRINGS["btn_confirm"], callback_data="flow:CONFIRM")],
                        [InlineKeyboardButton(STRINGS["btn_cancel"], callback_data="flow:CANCEL")],
                    ]
                )
                await update.message.reply_text(_confirmation_text(data), parse_mode="Markdown", reply_markup=kb)
                return

            state.collected_data = data
            state.step = "PICK_MODE"
            _touch_expiry(state)
            db.commit()
            modes = [
                [
                    InlineKeyboardButton("Cash", callback_data="mode:CASH"),
                    InlineKeyboardButton("UPI / Bank", callback_data="mode:UPI"),
                ]
            ]
            if txn_type in (TxnType.PURCHASE, TxnType.EXPENSE, TxnType.CREDIT_SALE):
                modes.append([InlineKeyboardButton("Full Credit", callback_data="mode:CREDIT")])
            modes.append([InlineKeyboardButton(STRINGS["btn_cancel"], callback_data="flow:CANCEL")])
            await update.message.reply_text("Select payment mode:", reply_markup=InlineKeyboardMarkup(modes))
            return

        if state.step == "ENTER_PAID":
            paise = _parse_rupees_to_paise(text)
            data = dict(state.collected_data)
            total = int(data["total_amount"])
            if paise is None or paise > total:
                await update.message.reply_text("Enter a valid paid amount (0 up to total).")
                return
            if data["payment_mode"] == PaymentMode.CASH.value:
                data["cash_paid_amount"] = paise
                data["bank_paid_amount"] = 0
            else:
                data["cash_paid_amount"] = 0
                data["bank_paid_amount"] = paise
            state.collected_data = data
            state.step = "CONFIRM"
            _touch_expiry(state)
            db.commit()
            kb = InlineKeyboardMarkup(
                [
                    [InlineKeyboardButton(STRINGS["btn_confirm"], callback_data="flow:CONFIRM")],
                    [InlineKeyboardButton(STRINGS["btn_cancel"], callback_data="flow:CANCEL")],
                ]
            )
            await update.message.reply_text(_confirmation_text(data), parse_mode="Markdown", reply_markup=kb)
            return

        if state.step == "CLOSING_CASH":
            paise = _parse_rupees_to_paise(text)
            if paise is None:
                await update.message.reply_text("Enter a valid cash balance in rupees.")
                return
            data = dict(state.collected_data)
            data["actual_cash"] = paise
            state.collected_data = data
            state.step = "CLOSING_BANK"
            _touch_expiry(state)
            db.commit()
            await update.message.reply_text("Enter actual Bank/UPI balance in rupees:", reply_markup=_cancel_kb())
            return

        if state.step == "CLOSING_BANK":
            paise = _parse_rupees_to_paise(text)
            if paise is None:
                await update.message.reply_text("Enter a valid bank/UPI balance in rupees.")
                return
            data = dict(state.collected_data)
            data["actual_bank"] = paise
            state.collected_data = data
            state.step = "CLOSING_OUTFLOW_CHECK"
            _touch_expiry(state)
            db.commit()
            kb = InlineKeyboardMarkup(
                [
                    [
                        InlineKeyboardButton("Yes, add payment", callback_data="closing:OUTFLOW_YES"),
                        InlineKeyboardButton("No, continue", callback_data="closing:OUTFLOW_NO"),
                    ],
                    [InlineKeyboardButton(STRINGS["btn_cancel"], callback_data="flow:CANCEL")],
                ]
            )
            await update.message.reply_text(
                STRINGS["closing_unrecorded_outflow_prompt"].format(closing_date=data["closing_date"]),
                reply_markup=kb,
            )
            return

        if state.step == "CLOSING_ESTIMATE":
            paise = _parse_rupees_to_paise(text)
            if paise is None:
                await update.message.reply_text("Enter a valid estimated sales amount, or tap Skip.")
                return
            await _show_closing_preview(update.message, db, biz, state, estimate=paise)
            return

        # Default IDLE: route free-text English/Hinglish to Gemini AI extraction (PRD Section 10.1)
        if expired_notice:
            await update.message.reply_text(STRINGS["flow_expired"])

        await _route_free_text_to_ai(update.message, db, biz, state, chat_id, text)


async def _route_free_text_to_ai(
    message,
    db: Session,
    biz: Business,
    state: ConversationState,
    chat_id: str,
    text: str,
) -> None:
    result = extract_transaction(db, biz.id, text, chat_id=chat_id)
    if not result.available:
        db.commit()
        await message.reply_text(
            STRINGS["ai_unavailable"], reply_markup=_main_menu_keyboard()
        )
        return

    if result.validation_errors or result.extracted.missing_fields or result.extracted.confidence < 0.6:
        errs = result.validation_errors + [
            f"Missing: {', '.join(result.extracted.missing_fields)}"
            if result.extracted.missing_fields
            else ""
        ]
        msg = "Need a bit more clarity before posting:\n" + "\n".join(e for e in errs if e)
        db.commit()
        await message.reply_text(msg, reply_markup=_main_menu_keyboard())
        return

    ext = result.extracted
    assert ext.type is not None and ext.total_amount_paise is not None
    mode = ext.payment_mode or PaymentMode.CASH
    paid = ext.paid_amount_paise if ext.paid_amount_paise is not None else (
        ext.total_amount_paise if mode in (PaymentMode.CASH, PaymentMode.UPI) else 0
    )
    cash_paid = ext.cash_paid_paise if ext.cash_paid_paise is not None else (
        paid if mode == PaymentMode.CASH else 0
    )
    bank_paid = ext.bank_paid_paise if ext.bank_paid_paise is not None else (
        paid if mode == PaymentMode.UPI else 0
    )
    collected = {
        "txn_type": ext.type.value,
        "txn_date": (ext.txn_date or date.today()).isoformat(),
        "total_amount": ext.total_amount_paise,
        "cash_paid_amount": cash_paid,
        "bank_paid_amount": bank_paid,
        "payment_mode": mode.value,
        "party_id": result.matched_party_id,
        "party_name": result.matched_party_name,
        "expense_category": ext.category.value if ext.category else None,
        "description": ext.description or text,
        "ai_log_id": result.log_id,
    }

    if result.unknown_party_name and result.expected_party_type:
        collected["unknown_party_name"] = result.unknown_party_name
        collected["expected_party_type"] = result.expected_party_type.value
        state.flow_type = "AI_CONFIRM"
        state.step = "AI_UNKNOWN_PARTY"
        state.collected_data = collected
        _touch_expiry(state)
        db.commit()
        kb = InlineKeyboardMarkup(
            [
                [
                    InlineKeyboardButton(
                        f"Create '{result.unknown_party_name}' & Preview",
                        callback_data="ai:CREATE_PARTY",
                    )
                ],
                [InlineKeyboardButton(STRINGS["btn_cancel"], callback_data="flow:CANCEL")],
            ]
        )
        await message.reply_text(
            STRINGS["ai_unknown_party"].format(
                party_name=result.unknown_party_name,
                party_type=result.expected_party_type.value.lower(),
            ),
            reply_markup=kb,
        )
        return

    state.flow_type = "AI_CONFIRM"
    state.step = "CONFIRM"
    state.collected_data = collected
    _touch_expiry(state)
    db.commit()
    kb = InlineKeyboardMarkup(
        [
            [InlineKeyboardButton(STRINGS["btn_confirm"], callback_data="flow:CONFIRM")],
            [InlineKeyboardButton(STRINGS["btn_cancel"], callback_data="flow:CANCEL")],
        ]
    )
    await message.reply_text(
        _confirmation_text(collected), parse_mode="Markdown", reply_markup=kb
    )


async def handle_voice(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.effective_chat is None or update.message is None or update.message.voice is None:
        return
    chat_id = str(update.effective_chat.id)
    tg_file = await context.bot.get_file(update.message.voice.file_id)
    audio_bytes = bytes(await tg_file.download_as_bytearray())
    transcript = transcribe_voice_note(audio_bytes, mime_type="audio/ogg")
    if not transcript:
        await update.message.reply_text(STRINGS["ai_unavailable"], reply_markup=_main_menu_keyboard())
        return

    with SessionLocal() as db:
        biz = _resolve_business(db, chat_id)
        if biz is None:
            await update.message.reply_text(STRINGS["link_required"], parse_mode="Markdown")
            return
        state = _get_or_create_state(db, chat_id)
        state.business_id = biz.id
        await update.message.reply_text(f"Heard: _{transcript}_", parse_mode="Markdown")
        await _route_free_text_to_ai(update.message, db, biz, state, chat_id, transcript)


def build_telegram_application() -> Application | None:
    if not settings.telegram_bot_token or settings.telegram_mode == "disabled":
        return None
    app = Application.builder().token(settings.telegram_bot_token).build()
    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("menu", cmd_start))
    app.add_handler(CommandHandler("link", cmd_link))
    app.add_handler(CallbackQueryHandler(handle_callback))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    app.add_handler(MessageHandler(filters.VOICE, handle_voice))
    return app
