"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import {
  BookOpen,
  ClipboardList,
  CreditCard,
  FileBarChart2,
  Landmark,
  LayoutDashboard,
  LogOut,
  Menu,
  Plus,
  Receipt,
  Settings,
  ShoppingBag,
  TrendingUp,
  Users,
  Wallet,
  X,
} from "lucide-react";
import { AuthOnboarding } from "@/components/AuthOnboarding";
import { DailyClosingModal } from "@/components/DailyClosingModal";
import { OverviewView } from "@/components/OverviewView";
import { ReportsView, SettingsView } from "@/components/ReportsAndSettings";
import {
  CashBankBookView,
  PartyCreditBookView,
  SalesBookView,
  SimpleTxnBookView,
} from "@/components/SevenBooksViews";
import { TransactionModal } from "@/components/TransactionModal";
import { TransactionsView } from "@/components/TransactionsView";
import { DashboardTabSkeleton } from "@/components/SkeletonLoaders";
import { ThemeToggle } from "@/components/ThemeToggle";
import { ApiError, apiFetch } from "@/lib/api";
import {
  formatPaise,
  shiftDaysISO,
  startOfMonthISO,
  startOfWeekISO,
  todayISO,
} from "@/lib/money";
import {
  AuthSession,
  DailyClosingItem,
  NavSection,
  OverviewData,
  PartyItem,
  PeriodPreset,
  TransactionItem,
} from "@/lib/types";

const NAV_ITEMS: Array<{ id: NavSection; label: string; icon: React.ComponentType<{ className?: string }> }> = [
  { id: "overview", label: "Overview", icon: LayoutDashboard },
  { id: "transactions", label: "Transactions", icon: ClipboardList },
  { id: "sales", label: "Sales Book", icon: TrendingUp },
  { id: "purchases", label: "Purchase Book", icon: ShoppingBag },
  { id: "expenses", label: "Expense Book", icon: Receipt },
  { id: "cash-bank", label: "Cash & Bank Book", icon: Wallet },
  { id: "customer-credit", label: "Customer Credit Book", icon: Users },
  { id: "supplier-credit", label: "Supplier Credit Book", icon: CreditCard },
  { id: "capital-other", label: "Capital & Others", icon: Landmark },
  { id: "reports", label: "Reports", icon: FileBarChart2 },
  { id: "settings", label: "Business Settings", icon: Settings },
];

export default function DashboardPage() {
  const [session, setSession] = useState<AuthSession | null>(null);
  const [nav, setNav] = useState<NavSection>("overview");
  const [mobileMenu, setMobileMenu] = useState(false);

  const [preset, setPreset] = useState<PeriodPreset>("today");
  const [customStart, setCustomStart] = useState(todayISO());
  const [customEnd, setCustomEnd] = useState(todayISO());

  const [overview, setOverview] = useState<OverviewData | null>(null);
  const [parties, setParties] = useState<PartyItem[]>([]);
  const [transactions, setTransactions] = useState<TransactionItem[]>([]);
  const [salesBook, setSalesBook] = useState<any>(null);
  const [purchaseBook, setPurchaseBook] = useState<any>(null);
  const [expenseBook, setExpenseBook] = useState<any>(null);
  const [cashBankBook, setCashBankBook] = useState<any>(null);
  const [customerBook, setCustomerBook] = useState<any>(null);
  const [supplierBook, setSupplierBook] = useState<any>(null);
  const [capitalBook, setCapitalBook] = useState<any>(null);
  const [closings, setClosings] = useState<DailyClosingItem[]>([]);
  const [business, setBusiness] = useState<any>(null);

  const [txnModal, setTxnModal] = useState<{
    open: boolean;
    editing?: TransactionItem | null;
    defaultType?: string;
  }>({ open: false });
  const [closingModalDate, setClosingModalDate] = useState<string | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [authNotice, setAuthNotice] = useState<string | null>(null);
  const [loadedRangeKey, setLoadedRangeKey] = useState<string | null>(null);
  const [loadedTabs, setLoadedTabs] = useState<Partial<Record<NavSection, boolean>>>({});

  const loadedRangeKeyRef = useRef<string | null>(null);
  const loadedTabsRef = useRef<Set<NavSection>>(new Set());
  const navRef = useRef<NavSection>(nav);
  navRef.current = nav;

  useEffect(() => {
    const raw = window.localStorage.getItem("bs_session");
    if (raw) {
      try {
        setSession(JSON.parse(raw));
      } catch {
        window.localStorage.removeItem("bs_session");
      }
    }
  }, []);

  const today = todayISO();
  let startDate = today;
  let endDate = today;
  if (preset === "yesterday") {
    startDate = shiftDaysISO(today, -1);
    endDate = startDate;
  } else if (preset === "week") {
    startDate = startOfWeekISO(today);
  } else if (preset === "month") {
    startDate = startOfMonthISO(today);
  } else if (preset === "custom") {
    startDate = customStart;
    endDate = customEnd;
  }

  const fetchTab = useCallback(
    async (targetNav: NavSection, t: string, qs: string, force = false) => {
      if (targetNav === "overview" || targetNav === "settings") {
        return;
      }
      if (!force && loadedTabsRef.current.has(targetNav)) {
        return;
      }
      if (targetNav === "transactions") {
        setTransactions(
          await apiFetch<TransactionItem[]>(`/api/transactions?${qs}&include_reversed=true`, t)
        );
      } else if (targetNav === "sales") {
        setSalesBook(await apiFetch(`/api/books/sales?${qs}`, t));
      } else if (targetNav === "purchases") {
        setPurchaseBook(await apiFetch(`/api/books/purchases?${qs}`, t));
      } else if (targetNav === "expenses") {
        setExpenseBook(await apiFetch(`/api/books/expenses?${qs}`, t));
      } else if (targetNav === "cash-bank") {
        setCashBankBook(await apiFetch(`/api/books/cash-bank?${qs}`, t));
      } else if (targetNav === "customer-credit") {
        setCustomerBook(await apiFetch(`/api/books/customer-credit?${qs}`, t));
      } else if (targetNav === "supplier-credit") {
        setSupplierBook(await apiFetch(`/api/books/supplier-credit?${qs}`, t));
      } else if (targetNav === "capital-other") {
        setCapitalBook(await apiFetch(`/api/books/capital-other?${qs}`, t));
      } else if (targetNav === "reports") {
        setClosings(await apiFetch<DailyClosingItem[]>("/api/closings", t));
      }
      loadedTabsRef.current.add(targetNav);
      setLoadedTabs((prev) => (prev[targetNav] ? prev : { ...prev, [targetNav]: true }));
    },
    []
  );

  const runLoad = useCallback(
    async (forceAll: boolean) => {
      if (!session) return;
      setLoadError(null);
      const t = session.access_token;
      const qs = `start_date=${startDate}&end_date=${endDate}`;
      const rangeKey = `${t}:${startDate}:${endDate}`;
      const activeNav = navRef.current;
      const needsCore = forceAll || loadedRangeKeyRef.current !== rangeKey;

      if (!needsCore && (activeNav === "overview" || activeNav === "settings" || loadedTabsRef.current.has(activeNav))) {
        return;
      }

      try {
        if (needsCore) {
          loadedTabsRef.current.clear();
          loadedRangeKeyRef.current = rangeKey;
          if (!forceAll) {
            setLoadedTabs({});
            setLoadedRangeKey(null);
          }
          const [ov, pts, biz] = await Promise.all([
            apiFetch<OverviewData>(`/api/overview?${qs}`, t),
            apiFetch<PartyItem[]>(`/api/parties?as_of=${endDate}`, t),
            apiFetch<any>("/api/business", t),
            fetchTab(activeNav, t, qs, true),
          ]);
          setOverview(ov);
          setParties(pts);
          setBusiness(biz);
          setLoadedRangeKey(rangeKey);
        } else {
          await fetchTab(activeNav, t, qs, false);
        }
      } catch (err) {
        if (needsCore) {
          loadedRangeKeyRef.current = null;
          setLoadedRangeKey(null);
        }
        if (err instanceof ApiError && err.status === 401) {
          window.localStorage.removeItem("bs_session");
          loadedRangeKeyRef.current = null;
          loadedTabsRef.current.clear();
          setLoadedRangeKey(null);
          setLoadedTabs({});
          setAuthNotice(
            err.message && err.message !== "Request failed (401)"
              ? `Signed out: ${err.message}. Please sign in again.`
              : "Your session expired. Please sign in again."
          );
          setSession(null);
          return;
        }
        setLoadError(err instanceof Error ? err.message : "Failed to load data");
      }
    },
    [session, startDate, endDate, fetchTab]
  );

  const refreshData = useCallback(() => runLoad(true), [runLoad]);

  useEffect(() => {
    void runLoad(false);
  }, [runLoad, nav]);

  function handleAuthSuccess(s: AuthSession) {
    window.localStorage.setItem("bs_session", JSON.stringify(s));
    loadedRangeKeyRef.current = null;
    loadedTabsRef.current.clear();
    setLoadedRangeKey(null);
    setLoadedTabs({});
    setAuthNotice(null);
    setSession(s);
  }

  function handleLogout() {
    window.localStorage.removeItem("bs_session");
    loadedRangeKeyRef.current = null;
    loadedTabsRef.current.clear();
    setLoadedRangeKey(null);
    setLoadedTabs({});
    setOverview(null);
    setBusiness(null);
    setAuthNotice(null);
    setSession(null);
  }

  if (!session) {
    return <AuthOnboarding onSuccess={handleAuthSuccess} sessionNotice={authNotice} />;
  }

  const currentRangeKey = `${session.access_token}:${startDate}:${endDate}`;
  const isRangeSynced = loadedRangeKey === currentRangeKey;
  const isTabReady =
    isRangeSynced &&
    (nav === "overview"
      ? overview !== null
      : nav === "settings"
        ? business !== null
        : Boolean(loadedTabs[nav]));
  const showSkeleton = !isTabReady && !loadError;

  return (
    <div className="flex min-h-screen bg-slate-50 dark:bg-slate-950">
      {/* Desktop Sidebar */}
      <aside className="hidden w-64 shrink-0 border-r border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900 lg:flex lg:flex-col">
        <div className="border-b border-slate-100 p-5 dark:border-slate-800">
          <div className="flex items-center gap-2">
            <BookOpen className="h-5 w-5 text-brand-600 dark:text-emerald-400" />
            <span className="text-base font-bold text-slate-900 dark:text-slate-100">
              Business Saathi
            </span>
          </div>
          <p className="mt-1 truncate text-xs font-medium text-slate-500 dark:text-slate-400">
            {session.business_name}
          </p>
        </div>
        <nav className="flex-1 space-y-1 p-3 overflow-y-auto">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active = nav === item.id;
            return (
              <button
                key={item.id}
                onClick={() => setNav(item.id)}
                className={`flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-sm font-medium transition ${
                  active
                    ? "bg-brand-50 text-brand-700 dark:bg-emerald-950/60 dark:text-emerald-300"
                    : "text-slate-600 hover:bg-slate-50 hover:text-slate-900 dark:text-slate-300 dark:hover:bg-slate-800 dark:hover:text-white"
                }`}
              >
                <Icon className="h-4 w-4 shrink-0" />
                {item.label}
              </button>
            );
          })}
        </nav>
        <div className="border-t border-slate-100 p-3 dark:border-slate-800">
          <button
            onClick={handleLogout}
            className="flex w-full items-center gap-2 rounded-lg px-3 py-2 text-sm font-medium text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800"
          >
            <LogOut className="h-4 w-4" /> Sign Out
          </button>
        </div>
      </aside>

      {/* Mobile Drawer */}
      {mobileMenu && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div className="w-64 bg-white p-4 shadow-xl flex flex-col dark:bg-slate-900">
            <div className="flex items-center justify-between border-b border-slate-200 pb-3 dark:border-slate-800">
              <span className="font-bold text-slate-900 dark:text-slate-100">
                {session.business_name}
              </span>
              <button
                onClick={() => setMobileMenu(false)}
                className="text-slate-600 dark:text-slate-300"
              >
                <X className="h-5 w-5" />
              </button>
            </div>
            <nav className="mt-3 flex-1 space-y-1 overflow-y-auto">
              {NAV_ITEMS.map((item) => {
                const Icon = item.icon;
                return (
                  <button
                    key={item.id}
                    onClick={() => {
                      setNav(item.id);
                      setMobileMenu(false);
                    }}
                    className={`flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-sm font-medium ${
                      nav === item.id
                        ? "bg-brand-50 text-brand-700 dark:bg-emerald-950/60 dark:text-emerald-300"
                        : "text-slate-600 dark:text-slate-300"
                    }`}
                  >
                    <Icon className="h-4 w-4" />
                    {item.label}
                  </button>
                );
              })}
            </nav>
            <button
              onClick={handleLogout}
              className="mt-2 flex items-center gap-2 rounded-lg px-3 py-2 text-sm text-slate-600 dark:text-slate-300"
            >
              <LogOut className="h-4 w-4" /> Sign Out
            </button>
          </div>
          <div className="flex-1 bg-slate-900/40" onClick={() => setMobileMenu(false)} />
        </div>
      )}

      {/* Main Content */}
      <div className="flex flex-1 flex-col min-w-0">
        <header className="sticky top-0 z-30 border-b border-slate-200 bg-white px-4 py-3 dark:border-slate-800 dark:bg-slate-900 sm:px-6">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-3">
              <button
                onClick={() => setMobileMenu(true)}
                className="rounded-lg p-1.5 text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800 lg:hidden"
              >
                <Menu className="h-5 w-5" />
              </button>
              <h1 className="text-base font-bold text-slate-900 dark:text-slate-100 sm:text-lg">
                {NAV_ITEMS.find((i) => i.id === nav)?.label}
              </h1>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <div className="flex rounded-lg bg-slate-100 p-0.5 text-xs font-medium dark:bg-slate-800">
                {(
                  [
                    ["today", "Today"],
                    ["yesterday", "Yesterday"],
                    ["week", "This Week"],
                    ["month", "This Month"],
                    ["custom", "Custom"],
                  ] as Array<[PeriodPreset, string]>
                ).map(([key, label]) => (
                  <button
                    key={key}
                    onClick={() => setPreset(key)}
                    className={`rounded-md px-2.5 py-1.5 transition ${
                      preset === key
                        ? "bg-white text-slate-900 shadow-sm dark:bg-slate-700 dark:text-white"
                        : "text-slate-600 dark:text-slate-300"
                    }`}
                  >
                    {label}
                  </button>
                ))}
              </div>
              {preset === "custom" && (
                <div className="flex items-center gap-1.5 text-xs">
                  <input
                    type="date"
                    value={customStart}
                    onChange={(e) => setCustomStart(e.target.value)}
                    className="rounded border border-slate-300 px-2 py-1"
                  />
                  <span>to</span>
                  <input
                    type="date"
                    value={customEnd}
                    onChange={(e) => setCustomEnd(e.target.value)}
                    className="rounded border border-slate-300 px-2 py-1"
                  />
                </div>
              )}
              <ThemeToggle />
              <button
                onClick={() => setTxnModal({ open: true, defaultType: "PURCHASE" })}
                className="inline-flex items-center gap-1 rounded-lg bg-brand-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-brand-700"
              >
                <Plus className="h-3.5 w-3.5" /> Entry
              </button>
            </div>
          </div>
        </header>

        <main className="flex-1 p-4 sm:p-6">
          {loadError && (
            <div className="mb-4 rounded-lg border border-red-200 bg-red-50 px-4 py-2 text-sm text-red-700">
              {loadError}
            </div>
          )}
          {showSkeleton ? (
            <DashboardTabSkeleton nav={nav} />
          ) : (
            <>
              {nav === "overview" && overview && (
                <OverviewView
                  data={overview}
                  onQuickAction={(t) => setTxnModal({ open: true, defaultType: t })}
                  onOpenClosing={(d) => setClosingModalDate(d || endDate)}
                />
              )}

              {nav === "transactions" && (
                <TransactionsView
                  token={session.access_token}
                  transactions={transactions}
                  onNew={() => setTxnModal({ open: true, defaultType: "PURCHASE" })}
                  onEdit={(t) => setTxnModal({ open: true, editing: t })}
                  onRefresh={refreshData}
                  onNeedReopen={() => setNav("reports")}
                />
              )}

              {nav === "sales" && salesBook && <SalesBookView data={salesBook} />}

              {nav === "purchases" && purchaseBook && (
                <SimpleTxnBookView
                  title="Purchase Book"
                  summaryItems={[
                    { label: "Total Purchases", value: formatPaise(purchaseBook.total_purchases) },
                    { label: "Credit Portion", value: formatPaise(purchaseBook.total_credit) },
                  ]}
                  rows={purchaseBook.rows}
                  onNew={() => setTxnModal({ open: true, defaultType: "PURCHASE" })}
                />
              )}

              {nav === "expenses" && expenseBook && (
                <SimpleTxnBookView
                  title="Expense Book"
                  summaryItems={[
                    { label: "Total Expenses", value: formatPaise(expenseBook.total_expenses) },
                    { label: "Expense Payable", value: formatPaise(expenseBook.total_unpaid) },
                  ]}
                  rows={expenseBook.rows}
                  onNew={() => setTxnModal({ open: true, defaultType: "EXPENSE" })}
                />
              )}

              {nav === "cash-bank" && cashBankBook && <CashBankBookView data={cashBankBook} />}

              {nav === "customer-credit" && customerBook && (
                <PartyCreditBookView
                  kind="CUSTOMER"
                  token={session.access_token}
                  data={customerBook}
                  onNew={() => setTxnModal({ open: true, defaultType: "CREDIT_SALE" })}
                  onRefresh={refreshData}
                />
              )}

              {nav === "supplier-credit" && supplierBook && (
                <PartyCreditBookView
                  kind="SUPPLIER"
                  token={session.access_token}
                  data={supplierBook}
                  onNew={() => setTxnModal({ open: true, defaultType: "SUPPLIER_PAYMENT" })}
                  onRefresh={refreshData}
                />
              )}

              {nav === "capital-other" && capitalBook && (
                <SimpleTxnBookView
                  title="Capital & Others"
                  summaryItems={[
                    { label: "Capital", value: formatPaise(capitalBook.capital_balance) },
                    { label: "Drawings", value: formatPaise(capitalBook.drawings_balance) },
                    { label: "Loans", value: formatPaise(capitalBook.loans_balance) },
                    { label: "Fixed Assets", value: formatPaise(capitalBook.fixed_assets_balance) },
                  ]}
                  rows={capitalBook.transactions}
                  onNew={() => setTxnModal({ open: true, defaultType: "CAPITAL_INTRODUCED" })}
                />
              )}

              {nav === "reports" && overview && (
                <ReportsView
                  token={session.access_token}
                  overview={overview}
                  closings={closings}
                  onOpenClosing={(d) => setClosingModalDate(d)}
                  onRefresh={refreshData}
                />
              )}

              {nav === "settings" && business && (
                <SettingsView
                  token={session.access_token}
                  business={business}
                  onUpdated={refreshData}
                />
              )}
            </>
          )}
        </main>
      </div>

      {txnModal.open && (
        <TransactionModal
          token={session.access_token}
          parties={parties}
          editingTxn={txnModal.editing}
          defaultTxnType={txnModal.defaultType}
          onClose={() => setTxnModal({ open: false })}
          onPartyCreated={(p) => setParties([...parties, p])}
          onSaved={() => {
            setTxnModal({ open: false });
            refreshData();
          }}
        />
      )}

      {closingModalDate && (
        <DailyClosingModal
          token={session.access_token}
          initialDate={closingModalDate}
          onClose={() => setClosingModalDate(null)}
          onRecordMissingPayment={() => {
            setClosingModalDate(null);
            setTxnModal({ open: true, defaultType: "EXPENSE" });
          }}
          onCompleted={() => {
            setClosingModalDate(null);
            refreshData();
          }}
        />
      )}
    </div>
  );
}
