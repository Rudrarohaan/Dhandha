from dataclasses import dataclass

from app.accounting.types import AccountType, ExpenseCategory


@dataclass(frozen=True)
class AccountSpec:
    code: str
    name: str
    account_type: AccountType
    is_control: bool = False


CASH_CODE = "1001"
BANK_CODE = "1002"
CUSTOMER_RECEIVABLE_CODE = "1100"
FIXED_ASSETS_CODE = "1200"
SUPPLIER_PAYABLE_CODE = "2001"
EXPENSE_PAYABLE_CODE = "2002"
LOANS_CODE = "2100"
CAPITAL_CODE = "3001"
DRAWINGS_CODE = "3002"
SALES_CODE = "4001"
OTHER_INCOME_CODE = "4002"
SALES_REFUNDS_CODE = "4100"
PURCHASES_CODE = "5001"
OTHER_EXPENSES_CODE = "5199"
CASH_BANK_VARIANCE_CODE = "5200"

EXPENSE_CATEGORY_TO_CODE: dict[ExpenseCategory, str] = {
    ExpenseCategory.RENT: "5101",
    ExpenseCategory.ELECTRICITY: "5102",
    ExpenseCategory.SALARY: "5103",
    ExpenseCategory.TRANSPORTATION: "5104",
    ExpenseCategory.TELEPHONE_INTERNET: "5105",
    ExpenseCategory.REPAIRS_MAINTENANCE: "5106",
    ExpenseCategory.PACKAGING: "5107",
    ExpenseCategory.CLEANING: "5108",
    ExpenseCategory.OTHER_EXPENSES: "5199",
}

# Fixed allowlist of counter-accounts for NON_CASH payment mode (PRD Section 7.2)
NON_CASH_COUNTER_CODES: frozenset[str] = frozenset(
    {
        CAPITAL_CODE,
        DRAWINGS_CODE,
        LOANS_CODE,
        SUPPLIER_PAYABLE_CODE,
        CUSTOMER_RECEIVABLE_CODE,
        EXPENSE_PAYABLE_CODE,
    }
)

DEFAULT_CHART_OF_ACCOUNTS: tuple[AccountSpec, ...] = (
    # Assets
    AccountSpec(CASH_CODE, "Cash", AccountType.ASSET),
    AccountSpec(BANK_CODE, "Bank/UPI", AccountType.ASSET),
    AccountSpec(CUSTOMER_RECEIVABLE_CODE, "Customer Receivable", AccountType.ASSET, is_control=True),
    AccountSpec(FIXED_ASSETS_CODE, "Fixed Assets", AccountType.ASSET),
    # Liabilities
    AccountSpec(SUPPLIER_PAYABLE_CODE, "Supplier Payable", AccountType.LIABILITY, is_control=True),
    AccountSpec(EXPENSE_PAYABLE_CODE, "Expense Payable", AccountType.LIABILITY),
    AccountSpec(LOANS_CODE, "Loans", AccountType.LIABILITY),
    # Equity
    AccountSpec(CAPITAL_CODE, "Capital", AccountType.EQUITY),
    AccountSpec(DRAWINGS_CODE, "Drawings", AccountType.EQUITY),
    # Income & Contra-income
    AccountSpec(SALES_CODE, "Sales", AccountType.INCOME),
    AccountSpec(OTHER_INCOME_CODE, "Other Income", AccountType.INCOME),
    AccountSpec(SALES_REFUNDS_CODE, "Sales Refunds", AccountType.CONTRA_INCOME),
    # Expenses
    AccountSpec(PURCHASES_CODE, "Purchases", AccountType.EXPENSE),
    AccountSpec("5101", "Rent", AccountType.EXPENSE),
    AccountSpec("5102", "Electricity", AccountType.EXPENSE),
    AccountSpec("5103", "Salary", AccountType.EXPENSE),
    AccountSpec("5104", "Transportation", AccountType.EXPENSE),
    AccountSpec("5105", "Telephone and Internet", AccountType.EXPENSE),
    AccountSpec("5106", "Repairs and Maintenance", AccountType.EXPENSE),
    AccountSpec("5107", "Packaging", AccountType.EXPENSE),
    AccountSpec("5108", "Cleaning", AccountType.EXPENSE),
    AccountSpec(OTHER_EXPENSES_CODE, "Other Expenses", AccountType.EXPENSE),
    AccountSpec(CASH_BANK_VARIANCE_CODE, "Cash and Bank Variance", AccountType.EXPENSE),
)
