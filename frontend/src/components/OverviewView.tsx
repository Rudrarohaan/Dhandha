"use client";

import { AlertCircle, Lock, PlusCircle, Sparkles } from "lucide-react";
import { formatPaise } from "@/lib/money";
import { OverviewData } from "@/lib/types";

interface Props {
  data: OverviewData;
  onQuickAction: (defaultTxnType: string) => void;
  onOpenClosing: (closingDate?: string) => void;
}

export function OverviewView({ data, onQuickAction, onOpenClosing }: Props) {
  const maxTrend = Math.max(1, ...data.sales_trend.map((d) => Math.max(0, d.net_sales)));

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

      {/* Sales Trend & Expense Category Summary */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900">
          <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">Sales Trend</h3>
          {data.sales_trend.length === 0 ? (
            <p className="mt-4 text-xs text-slate-500 dark:text-slate-400">
              No closed sales days in the selected range yet.
            </p>
          ) : (
            <div className="mt-4 space-y-2.5">
              {data.sales_trend.map((pt) => {
                const pct = Math.max(4, Math.round((Math.max(0, pt.net_sales) / maxTrend) * 100));
                return (
                  <div key={pt.date} className="space-y-1">
                    <div className="flex justify-between text-xs">
                      <span className="text-slate-600 dark:text-slate-400">{pt.date}</span>
                      <span className="font-semibold text-slate-900 dark:text-slate-100">
                        {formatPaise(pt.net_sales)}
                      </span>
                    </div>
                    <div className="h-2 w-full rounded-full bg-slate-100 dark:bg-slate-800">
                      <div
                        className="h-2 rounded-full bg-brand-500"
                        style={{ width: `${pct}%` }}
                      />
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900">
          <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
            Expense Category Summary
          </h3>
          {data.expense_category_summary.length === 0 ? (
            <p className="mt-4 text-xs text-slate-500 dark:text-slate-400">
              No expenses recorded in this period.
            </p>
          ) : (
            <div className="mt-4 divide-y divide-slate-100 dark:divide-slate-800">
              {data.expense_category_summary.map((item) => (
                <div key={item.category} className="flex items-center justify-between py-2 text-sm">
                  <span className="text-slate-700 dark:text-slate-300">
                    {item.category.replace(/_/g, " ")}
                  </span>
                  <span className="font-semibold text-slate-900 dark:text-slate-100">
                    {formatPaise(item.amount)}
                  </span>
                </div>
              ))}
            </div>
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
