"use client";

import { useState } from "react";
import { AlertCircle, Lock, PlusCircle, Sparkles } from "lucide-react";
import { DonutPieChart, PieSlice, SalesTrendChart } from "@/components/DashboardCharts";
import { formatPaise } from "@/lib/money";
import { OverviewData } from "@/lib/types";

interface Props {
  data: OverviewData;
  onQuickAction: (defaultTxnType: string) => void;
  onOpenClosing: (closingDate?: string) => void;
}

const EXPENSE_PALETTE = [
  "#0ea5e9",
  "#10b981",
  "#f59e0b",
  "#ef4444",
  "#8b5cf6",
  "#ec4899",
  "#14b8a6",
  "#6366f1",
  "#64748b",
];

export function OverviewView({ data, onQuickAction, onOpenClosing }: Props) {
  const hasExpenses = data.expense_category_summary.length > 0;
  const [pieTab, setPieTab] = useState<"expenses" | "sales">(hasExpenses ? "expenses" : "sales");
  const [trendRange, setTrendRange] = useState<"period" | "weekly" | "monthly">(
    data.sales_trend.length <= 1 ? "weekly" : "period"
  );

  const series30d = data.daily_sales_30d ?? data.sales_trend;
  const activeTrendPoints =
    trendRange === "weekly"
      ? series30d.slice(-7)
      : trendRange === "monthly"
        ? series30d
        : data.sales_trend;

  const expenseSlices: PieSlice[] = data.expense_category_summary.map((item, idx) => ({
    label: item.category.replace(/_/g, " "),
    value: item.amount,
    color: EXPENSE_PALETTE[idx % EXPENSE_PALETTE.length],
  }));

  const cashSalesSum = data.sales_trend.reduce((acc, pt) => acc + Math.max(0, pt.cash_sales), 0);
  const bankSalesSum = data.sales_trend.reduce((acc, pt) => acc + Math.max(0, pt.bank_sales), 0);
  const creditSalesSum = data.sales_trend.reduce(
    (acc, pt) => acc + Math.max(0, pt.credit_sales),
    0
  );
  const salesMixSlices: PieSlice[] = [
    { label: "Cash Sales", value: cashSalesSum, color: "#10b981" },
    { label: "Bank / UPI Sales", value: bankSalesSum, color: "#0ea5e9" },
    { label: "Credit Sales", value: creditSalesSum, color: "#f59e0b" },
  ];

  return (
    <div className="space-y-6">
      {data.pending_closing_dates.length > 0 && (
        <div className="flex flex-col gap-3 rounded-xl border border-amber-200 bg-amber-50 p-4 dark:border-amber-800 dark:bg-amber-950/40 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex items-start gap-2.5 text-sm text-amber-900 dark:text-amber-200">
            <AlertCircle className="h-5 w-5 shrink-0 mt-0.5 text-amber-600 dark:text-amber-400" />
            <div>
              <p className="font-semibold">
                Pending Daily Closing ({data.pending_closing_dates.length} day
                {data.pending_closing_dates.length > 1 ? "s" : ""})
              </p>
              <p className="text-xs text-amber-800 dark:text-amber-300 mt-0.5">
                Next unclosed day: {data.pending_closing_dates[0]}
              </p>
            </div>
          </div>
          <button
            onClick={() => onOpenClosing(data.pending_closing_dates[0])}
            className="shrink-0 rounded-lg bg-amber-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-amber-700"
          >
            Close {data.pending_closing_dates[0]}
          </button>
        </div>
      )}

      {/* KPI Cards */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <KpiCard
          title="Sales"
          value={formatPaise(data.sales_total)}
          accent="text-brand-700 dark:text-emerald-400"
        />
        <KpiCard title="Purchases" value={formatPaise(data.purchases_total)} />
        <KpiCard title="Expenses" value={formatPaise(data.expenses_total)} />
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900">
          <p className="text-xs font-medium uppercase tracking-wide text-slate-500 dark:text-slate-400">
            Daily Closing Status
          </p>
          <p className="mt-2 inline-flex items-center gap-1.5 rounded-full bg-slate-100 px-2.5 py-1 text-xs font-semibold text-slate-800 dark:bg-slate-800 dark:text-slate-200">
            <Lock className="h-3.5 w-3.5" />
            {data.closing_status}
          </p>
          <p className="mt-2 text-xs text-slate-500 dark:text-slate-400">
            Position as of {data.end_date}
          </p>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <KpiCard title="Cash Balance" value={formatPaise(data.cash_balance)} />
        <KpiCard title="Bank / UPI Balance" value={formatPaise(data.bank_balance)} />
        <KpiCard
          title="Customer Outstanding"
          value={formatPaise(data.customer_outstanding)}
          accent="text-sky-700 dark:text-sky-400"
        />
        <KpiCard
          title="Supplier Outstanding"
          value={formatPaise(data.supplier_outstanding)}
          accent="text-rose-700 dark:text-rose-400"
        />
      </div>

      {/* Quick Actions */}
      <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">Quick Actions</h3>
        <div className="mt-3 flex flex-wrap gap-2">
          <button
            onClick={() => onQuickAction("PURCHASE")}
            className="inline-flex items-center gap-1.5 rounded-lg bg-brand-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-brand-700"
          >
            <Sparkles className="h-3.5 w-3.5" />
            AI / New Entry
          </button>
          <button
            onClick={() => onQuickAction("CREDIT_SALE")}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
          >
            <PlusCircle className="h-3.5 w-3.5" />
            Credit Sale
          </button>
          <button
            onClick={() => onQuickAction("CUSTOMER_COLLECTION")}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
          >
            Customer Collection
          </button>
          <button
            onClick={() => onQuickAction("EXPENSE")}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
          >
            Record Expense
          </button>
          <button
            onClick={() => onOpenClosing(data.pending_closing_dates[0] || data.end_date)}
            className="inline-flex items-center gap-1.5 rounded-lg border border-brand-600 bg-brand-50 px-3 py-2 text-xs font-semibold text-brand-700 hover:bg-brand-100 dark:border-emerald-700 dark:bg-emerald-950/60 dark:text-emerald-300 dark:hover:bg-emerald-900/60"
          >
            Daily Closing
          </button>
        </div>
      </div>

      {/* Sales Trend Graph & Breakdown Pie Chart */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
              Daily Sales Graph
            </h3>
            <div className="flex rounded-lg bg-slate-100 p-0.5 text-[11px] font-medium dark:bg-slate-800">
              {(
                [
                  ["period", "Filter"],
                  ["weekly", "Weekly (7D)"],
                  ["monthly", "Monthly (30D)"],
                ] as const
              ).map(([key, label]) => (
                <button
                  key={key}
                  type="button"
                  onClick={() => setTrendRange(key)}
                  className={`rounded-md px-2 py-1 transition ${
                    trendRange === key
                      ? "bg-white text-slate-900 shadow-sm dark:bg-slate-700 dark:text-white"
                      : "text-slate-600 dark:text-slate-300"
                  }`}
                >
                  {label}
                </button>
              ))}
            </div>
          </div>
          <SalesTrendChart points={activeTrendPoints} />
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
              {pieTab === "expenses" ? "Expense Category Summary" : "Sales Mode Breakdown"}
            </h3>
            <div className="flex rounded-lg bg-slate-100 p-0.5 text-[11px] font-medium dark:bg-slate-800">
              <button
                type="button"
                onClick={() => setPieTab("expenses")}
                className={`rounded-md px-2 py-1 transition ${
                  pieTab === "expenses"
                    ? "bg-white text-slate-900 shadow-sm dark:bg-slate-700 dark:text-white"
                    : "text-slate-600 dark:text-slate-300"
                }`}
              >
                Expenses
              </button>
              <button
                type="button"
                onClick={() => setPieTab("sales")}
                className={`rounded-md px-2 py-1 transition ${
                  pieTab === "sales"
                    ? "bg-white text-slate-900 shadow-sm dark:bg-slate-700 dark:text-white"
                    : "text-slate-600 dark:text-slate-300"
                }`}
              >
                Sales Mix
              </button>
            </div>
          </div>

          {pieTab === "expenses" ? (
            <DonutPieChart
              slices={expenseSlices}
              centerLabel="Expenses"
              emptyText="No expenses recorded in this period."
            />
          ) : (
            <DonutPieChart
              slices={salesMixSlices}
              centerLabel="Sales Mix"
              emptyText="No closed sales in this period yet."
            />
          )}
        </div>
      </div>
    </div>
  );
}

function KpiCard({
  title,
  value,
  accent = "text-slate-900 dark:text-slate-100",
}: {
  title: string;
  value: string;
  accent?: string;
}) {
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900">
      <p className="text-xs font-medium uppercase tracking-wide text-slate-500 dark:text-slate-400">
        {title}
      </p>
      <p className={`mt-2 text-2xl font-bold ${accent}`}>{value}</p>
    </div>
  );
}
