"""Single English user-facing string dictionary (PRD v1.1 Section 2).

All user-facing copy for the Telegram bot, validation prompts, and API summaries
lives here so additional languages can be added later without touching business logic.
"""

STRINGS: dict[str, str] = {
    "welcome": (
        "Welcome to *Business Saathi*!\n"
        "Use the menu below to record a transaction, check your books, or type freely in "
        "English or Hinglish (e.g. `Ramesh se 5000 ka maal liya, 2000 cash diya`)."
    ),
    "menu_prompt": "Choose an option or type any transaction:",
    "link_required": (
        "Your Telegram chat is not linked to a shop yet.\n"
        "Generate a 6-digit code in the web dashboard (Settings -> Link Telegram) "
        "and send `/link <code>`."
    ),
    "link_success": "Linked successfully to *{business_name}*! You can now record transactions.",
    "link_invalid": "Invalid or expired link code. Please generate a new code from Web Settings.",
    "cancelled": "Cancelled. Nothing was saved.",
    "flow_expired": "Your previous entry expired due to inactivity. Starting fresh.",
    "duplicate_tap": "This entry was already recorded earlier (no duplicate posted).",
    "confirm_prompt": "Please confirm the entry above:",
    "posted_success": "Recorded! Updated balances:\nCash: {cash}\nBank/UPI: {bank}",
    "ai_unavailable": (
        "Smart text extraction is temporarily unavailable. Please use the guided menu below."
    ),
    "ai_unknown_party": (
        "Party '{party_name}' was not found in your {party_type} list. "
        "Would you like to create them?"
    ),
    "closing_unrecorded_outflow_prompt": (
        "Before we close {closing_date}, were there any payments not yet entered today? "
        "(tea, labour, personal use, small supplier payments)"
    ),
    "closing_owner_estimate_prompt": (
        "Optional: Roughly how much do you think total sales were today? "
        "(Send an amount in rupees, or tap Skip)"
    ),
    "closing_negative_warning": (
        "Warning: Derived net sales ({net_sales}) is zero or negative. "
        "Please double-check cash, bank/UPI, and unrecorded payments, or tap Acknowledge & Confirm."
    ),
    "closing_prev_day_pending": (
        "Cannot finalize closing for {closing_date} because previous operating day "
        "{pending_date} is not completed yet."
    ),
    "day_locked_error": (
        "Date {txn_date} is already closed. Reopen the day explicitly before making changes."
    ),
    "btn_confirm": "Confirm",
    "btn_edit": "Edit",
    "btn_cancel": "Cancel",
    "btn_skip": "Skip",
    "btn_acknowledge_confirm": "Acknowledge & Confirm",
}
