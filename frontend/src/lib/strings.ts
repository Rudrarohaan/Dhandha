/**
 * Single English UI strings dictionary (PRD Section 2).
 */
export const UI_STRINGS = {
  appName: "Business Saathi",
  appSubtitle: "Kirana Bookkeeping",
  cashBasedNotice:
    "Cash-Based Indication Only: Because inventory and stock are not tracked, Sales minus Purchases minus Expenses is NOT accounting profit.",
  partialCreditExplain:
    "Only unpaid credit posts to Customer Receivable / Sales during the day. Counter payment is captured in closing cash/bank reconciliation.",
  aiReadOnlyNotice:
    "AI extracts fields and explains figures only. Nothing is posted until you confirm.",
} as const;

export const TXN_TYPES = [
  { value: "PURCHASE", label: "Purchase" },
  { value: "EXPENSE", label: "Expense" },
  { value: "SUPPLIER_PAYMENT", label: "Supplier Payment" },
  { value: "EXPENSE_PAYMENT", label: "Expense Payable Settlement" },
  { value: "CREDIT_SALE", label: "Customer Credit Sale" },
  { value: "CUSTOMER_COLLECTION", label: "Customer Collection" },
  { value: "CASH_TO_BANK", label: "Cash to Bank Transfer" },
  { value: "BANK_TO_CASH", label: "Bank to Cash Transfer" },
  { value: "CUSTOMER_REFUND", label: "Customer Refund (Contra-Sale)" },
  { value: "CAPITAL_INTRODUCED", label: "Capital Introduced" },
  { value: "DRAWINGS", label: "Owner Drawings" },
  { value: "LOAN_RECEIVED", label: "Loan Received" },
  { value: "LOAN_REPAYMENT", label: "Loan Repayment (Principal)" },
  { value: "LOAN_INTEREST", label: "Loan Interest" },
  { value: "ASSET_PURCHASE", label: "Asset Purchase" },
  { value: "ASSET_SALE", label: "Asset Sale" },
  { value: "OTHER_RECEIPT", label: "Other Receipt" },
  { value: "OTHER_PAYMENT", label: "Other Payment" },
] as const;

export const EXPENSE_CATEGORIES = [
  { value: "RENT", label: "Rent" },
  { value: "ELECTRICITY", label: "Electricity" },
  { value: "SALARY", label: "Salary" },
  { value: "TRANSPORTATION", label: "Transportation" },
  { value: "TELEPHONE_INTERNET", label: "Telephone & Internet" },
  { value: "REPAIRS_MAINTENANCE", label: "Repairs & Maintenance" },
  { value: "PACKAGING", label: "Packaging" },
  { value: "CLEANING", label: "Cleaning" },
  { value: "OTHER_EXPENSES", label: "Other Expenses" },
] as const;

export const NON_CASH_COUNTERS = [
  { code: "3001", label: "Capital (Owner paid personally)" },
  { code: "3002", label: "Drawings" },
  { code: "2100", label: "Loans" },
  { code: "2001", label: "Supplier Payable" },
  { code: "1100", label: "Customer Receivable" },
  { code: "2002", label: "Expense Payable" },
] as const;
