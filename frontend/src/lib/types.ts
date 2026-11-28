export type PeriodPreset = "today" | "yesterday" | "week" | "month" | "custom";

export type NavSection =
  | "overview"
  | "transactions"
  | "sales"
  | "purchases"
  | "expenses"
  | "cash-bank"
  | "customer-credit"
  | "supplier-credit"
  | "capital-other"
  | "reports"
  | "settings";

export interface AuthSession {
  access_token: string;
  business_id: number;
  business_name: string;
  owner_name: string;
}

export interface PartyItem {
  party_id: number;
  name: string;
  party_type: "CUSTOMER" | "SUPPLIER";
  phone: string | null;
  opening_balance: number;
  balance: number;
}

export interface TransactionItem {
  id: number;
  txn_type: string;
  txn_date: string;
  party_id: number | null;
  party_name: string | null;
  expense_category: string | null;
  total_amount: number;
  cash_paid_amount: number;
  bank_paid_amount: number;
  non_cash_amount: number;
  credit_amount: number;
  payment_mode: string;
  description: string;
  status: "POSTED" | "REVERSED";
  source: string;
  reverses_txn_id: number | null;
  created_at: string;
}

export interface OverviewData {
  start_date: string;
  end_date: string;
  sales_total: number;
  purchases_total: number;
  expenses_total: number;
  cash_balance: number;
  bank_balance: number;
  combined_balance: number;
  customer_outstanding: number;
  supplier_outstanding: number;
  expense_payable: number;
  closing_status: string;
  pending_closing_dates: string[];
  sales_trend: Array<{
    date: string;
    net_sales: number;
    cash_sales: number;
    bank_sales: number;
    credit_sales: number;
    status: string;
  }>;
  daily_sales_30d?: Array<{
    date: string;
    net_sales: number;
    cash_sales: number;
    bank_sales: number;
    credit_sales: number;
    status: string;
  }>;
  expense_category_summary: Array<{
    category: string;
    amount: number;
  }>;
}

export interface ClosingPreview {
  closing_date: string;
  opening_cash: number;
  opening_bank: number;
  opening_combined: number;
  actual_cash: number;
  actual_bank: number;
  closing_combined: number;
  total_payments: number;
  non_sales_receipts: number;
  derived_cash_sales: number;
  derived_bank_sales: number;
  derived_cash_and_bank_sales: number;
  unpaid_credit_sales: number;
  customer_refunds: number;
  net_sales: number;
  total_purchases: number;
  total_expenses: number;
  owner_sales_estimate: number | null;
  unexplained_variance: number | null;
  flags: string[];
  master_formula?: Record<string, number>;
}

export interface DailyClosingItem {
  id: number;
  closing_date: string;
  status: string;
  opening_cash: number;
  opening_bank: number;
  actual_cash: number;
  actual_bank: number;
  derived_cash_sales: number;
  derived_bank_sales: number;
  credit_sales: number;
  customer_refunds: number;
  net_sales: number;
  total_purchases: number;
  total_expenses: number;
  owner_sales_estimate: number | null;
  unexplained_variance: number | null;
  flags: string[];
  ai_explanation: string | null;
  negative_acknowledged: boolean;
  reopened_reason: string | null;
}

export interface AIExtractResult {
  log_id: number;
  extracted: {
    type: string | null;
    party_name: string | null;
    total_amount_paise: number | null;
    paid_amount_paise: number | null;
    cash_paid_paise: number | null;
    bank_paid_paise: number | null;
    payment_mode: string | null;
    category: string | null;
    txn_date: string | null;
    description: string;
    confidence: number;
    missing_fields: string[];
  };
  matched_party_id: number | null;
  matched_party_name: string | null;
  unknown_party_name: string | null;
  expected_party_type: "CUSTOMER" | "SUPPLIER" | null;
  validation_errors: string[];
  available: boolean;
  summary_text: string;
}
