"use client";

import { SalesTrendChart } from "@/components/DashboardCharts";
import { formatPaise } from "@/lib/money";
import { UI_STRINGS } from "@/lib/strings";
import { PartyItem, TransactionItem } from "@/lib/types";

export function SalesBookView({
  data,
}: {
  data: {
    rows: Array<{
      date: string;
      status: string;
      cash_sales: number;
      bank_sales: number;
      credit_sales: number;
      customer_refunds: number;
      net_sales: number;
      flags: string[];
    }>;
    total_net_sales: number;
    total_cash_sales: number;
    total_bank_sales: number;
    total_credit_sales: number;
  };
}) {
  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        <SummaryPill label="Net Sales" value={formatPaise(data.total_net_sales)} />
        <SummaryPill label="Cash Sales (Derived)" value={formatPaise(data.total_cash_sales)} />
        <SummaryPill label="Bank/UPI Sales" value={formatPaise(data.total_bank_sales)} />
        <SummaryPill label="Credit Sales" value={formatPaise(data.total_credit_sales)} />
      </div>
      {data.rows.length > 0 && (
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900">
          <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
            Daily Sales Graph
          </h3>
          <SalesTrendChart points={[...data.rows].reverse()} />
        </div>
      )}
      <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <table className="w-full text-left text-sm">
          <thead className="bg-slate-50 text-xs uppercase text-slate-500 dark:bg-slate-800/70 dark:text-slate-400">
            <tr>
              <th className="px-4 py-3">Date</th>
              <th className="px-4 py-3">Status</th>
              <th className="px-4 py-3 text-right">Cash Sales</th>
              <th className="px-4 py-3 text-right">UPI/Bank</th>
              <th className="px-4 py-3 text-right">Credit Sales</th>
              <th className="px-4 py-3 text-right">Refunds</th>
              <th className="px-4 py-3 text-right">Net Sales</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
            {data.rows.map((r) => (
              <tr key={r.date}>
                <td className="px-4 py-3 font-medium">{r.date}</td>
                <td className="px-4 py-3 text-xs">{r.status}</td>
                <td className="px-4 py-3 text-right">{formatPaise(r.cash_sales)}</td>
                <td className="px-4 py-3 text-right">{formatPaise(r.bank_sales)}</td>
                <td className="px-4 py-3 text-right">{formatPaise(r.credit_sales)}</td>
                <td className="px-4 py-3 text-right text-rose-600 dark:text-rose-400">
                  {formatPaise(r.customer_refunds)}
                </td>
                <td className="px-4 py-3 text-right font-bold text-brand-700 dark:text-emerald-400">
                  {formatPaise(r.net_sales)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

export function SimpleTxnBookView({
  title,
  summaryItems,
  rows,
  onNew,
}: {
  title: string;
  summaryItems: Array<{ label: string; value: string }>;
  rows: TransactionItem[];
  onNew: () => void;
}) {
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap gap-3">
          {summaryItems.map((s) => (
            <SummaryPill key={s.label} label={s.label} value={s.value} />
          ))}
        </div>
        <button
          onClick={onNew}
          className="rounded-lg bg-brand-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-brand-700"
        >
          + Add to {title}
        </button>
      </div>

      <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <table className="w-full text-left text-sm">
          <thead className="bg-slate-50 text-xs uppercase text-slate-500 dark:bg-slate-800/70 dark:text-slate-400">
            <tr>
              <th className="px-4 py-3">Date</th>
              <th className="px-4 py-3">Type / Category</th>
              <th className="px-4 py-3">Party / Note</th>
              <th className="px-4 py-3">Mode</th>
              <th className="px-4 py-3 text-right">Total</th>
              <th className="px-4 py-3 text-right">Paid</th>
              <th className="px-4 py-3 text-right">Credit</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
            {rows.length === 0 ? (
              <tr>
                <td
                  colSpan={7}
                  className="px-4 py-6 text-center text-xs text-slate-500 dark:text-slate-400"
                >
                  No entries in selected period.
                </td>
              </tr>
            ) : (
              rows.map((r) => (
                <tr key={r.id}>
                  <td className="px-4 py-3">{r.txn_date}</td>
                  <td className="px-4 py-3 text-xs font-medium">
                    {r.expense_category || r.txn_type.replace(/_/g, " ")}
                  </td>
                  <td className="px-4 py-3">
                    <span className="font-medium">{r.party_name || "—"}</span>
                    {r.description && (
                      <span className="block text-xs text-slate-500 dark:text-slate-400">
                        {r.description}
                      </span>
                    )}
                  </td>
                  <td className="px-4 py-3 text-xs">{r.payment_mode}</td>
                  <td className="px-4 py-3 text-right font-semibold">
                    {formatPaise(r.total_amount)}
                  </td>
                  <td className="px-4 py-3 text-right">
                    {formatPaise(r.cash_paid_amount + r.bank_paid_amount)}
                  </td>
                  <td className="px-4 py-3 text-right text-amber-700 dark:text-amber-400 font-medium">
                    {formatPaise(r.credit_amount)}
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}

export function CashBankBookView({
  data,
}: {
  data: {
    opening_cash: number;
    opening_bank: number;
    closing_cash: number;
    closing_bank: number;
    combined_balance: number;
    movements: TransactionItem[];
  };
}) {
  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
        <SummaryPill label="Opening Cash" value={formatPaise(data.opening_cash)} />
        <SummaryPill label="Opening Bank" value={formatPaise(data.opening_bank)} />
        <SummaryPill label="Cash Balance" value={formatPaise(data.closing_cash)} />
        <SummaryPill label="Bank/UPI Balance" value={formatPaise(data.closing_bank)} />
        <SummaryPill label="Combined" value={formatPaise(data.combined_balance)} />
      </div>
      <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <table className="w-full text-left text-sm">
          <thead className="bg-slate-50 text-xs uppercase text-slate-500 dark:bg-slate-800/70 dark:text-slate-400">
            <tr>
              <th className="px-4 py-3">Date</th>
              <th className="px-4 py-3">Type</th>
              <th className="px-4 py-3">Party / Note</th>
              <th className="px-4 py-3 text-right">Cash Movement</th>
              <th className="px-4 py-3 text-right">Bank/UPI Movement</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
            {data.movements.map((m) => (
              <tr key={m.id}>
                <td className="px-4 py-3">{m.txn_date}</td>
                <td className="px-4 py-3 text-xs font-medium">{m.txn_type.replace(/_/g, " ")}</td>
                <td className="px-4 py-3">{m.party_name || m.description || "—"}</td>
                <td className="px-4 py-3 text-right">{formatPaise(m.cash_paid_amount)}</td>
                <td className="px-4 py-3 text-right">{formatPaise(m.bank_paid_amount)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

export function PartyCreditBookView({
  kind,
  data,
  onNew,
}: {
  kind: "CUSTOMER" | "SUPPLIER";
  data: {
    total_outstanding: number;
    parties: PartyItem[];
    transactions: TransactionItem[];
  };
  onNew: () => void;
}) {
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <SummaryPill
          label={kind === "CUSTOMER" ? "Total Customer Receivable" : "Total Supplier Payable"}
          value={formatPaise(data.total_outstanding)}
        />
        <button
          onClick={onNew}
          className="rounded-lg bg-brand-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-brand-700"
        >
          + Record {kind === "CUSTOMER" ? "Credit Sale / Collection" : "Purchase / Payment"}
        </button>
      </div>

      {kind === "CUSTOMER" && (
        <p className="rounded-lg border border-sky-200 bg-sky-50 px-3 py-2 text-xs text-sky-900 dark:border-sky-800 dark:bg-sky-950/40 dark:text-sky-200">
          {UI_STRINGS.partialCreditExplain}
        </p>
      )}

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {data.parties.map((p) => (
          <div
            key={p.party_id}
            className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900"
          >
            <div className="flex items-center justify-between">
              <span className="font-semibold text-slate-900 dark:text-slate-100">{p.name}</span>
              <span className="text-sm font-bold text-slate-900 dark:text-slate-100">
                {formatPaise(p.balance)}
              </span>
            </div>
            <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
              Opening: {formatPaise(p.opening_balance)}
            </p>
          </div>
        ))}
      </div>

      <SimpleTxnBookView
        title={kind === "CUSTOMER" ? "Customer Credit" : "Supplier Credit"}
        summaryItems={[]}
        rows={data.transactions}
        onNew={onNew}
      />
    </div>
  );
}

function SummaryPill({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-xl border border-slate-200 bg-white px-4 py-3 shadow-sm dark:border-slate-800 dark:bg-slate-900">
      <p className="text-[11px] font-medium uppercase tracking-wide text-slate-500 dark:text-slate-400">
        {label}
      </p>
      <p className="mt-1 text-lg font-bold text-slate-900 dark:text-slate-100">{value}</p>
    </div>
  );
}
