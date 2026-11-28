"use client";

import { useState } from "react";
import { RotateCcw, Edit3 } from "lucide-react";
import { apiFetch, newIdempotencyKey } from "@/lib/api";
import { formatPaise } from "@/lib/money";
import { TransactionItem } from "@/lib/types";

interface Props {
  token: string;
  transactions: TransactionItem[];
  onNew: () => void;
  onEdit: (txn: TransactionItem) => void;
  onRefresh: () => void;
  onNeedReopen: (txnDate: string) => void;
}

export function TransactionsView({
  token,
  transactions,
  onNew,
  onEdit,
  onRefresh,
  onNeedReopen,
}: Props) {
  const [error, setError] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<number | null>(null);

  async function handleReverse(txn: TransactionItem) {
    const reason = window.prompt(`Reason for reversing #${txn.id}:`, "Entered by mistake");
    if (!reason) return;
    setError(null);
    setBusyId(txn.id);
    try {
      await apiFetch(`/api/transactions/${txn.id}/reverse`, token, {
        method: "POST",
        body: JSON.stringify({ idempotency_key: newIdempotencyKey("rev"), reason }),
      });
      onRefresh();
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Could not reverse transaction";
      setError(msg);
      if (msg.toLowerCase().includes("reopen")) {
        onNeedReopen(txn.txn_date);
      }
    } finally {
      setBusyId(null);
    }
  }

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-lg font-bold text-slate-900 dark:text-slate-100">Transactions</h2>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            Append-only ledger. Corrections post a linked reversal plus replacement entry.
          </p>
        </div>
        <button
          onClick={onNew}
          className="rounded-lg bg-brand-600 px-4 py-2 text-xs font-semibold text-white hover:bg-brand-700"
        >
          + New Entry
        </button>
      </div>

      {error && (
        <div className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700 dark:border-red-800 dark:bg-red-950/50 dark:text-red-300">
          {error}
        </div>
      )}

      <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <table className="w-full text-left text-sm">
          <thead className="bg-slate-50 text-xs uppercase text-slate-500 dark:bg-slate-800/70 dark:text-slate-400">
            <tr>
              <th className="px-4 py-3">Date</th>
              <th className="px-4 py-3">Type</th>
              <th className="px-4 py-3">Party / Note</th>
              <th className="px-4 py-3">Mode</th>
              <th className="px-4 py-3 text-right">Total</th>
              <th className="px-4 py-3 text-right">Paid</th>
              <th className="px-4 py-3 text-right">Credit</th>
              <th className="px-4 py-3">Status</th>
              <th className="px-4 py-3 text-right">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
            {transactions.map((t) => (
              <tr
                key={t.id}
                className={
                  t.status === "REVERSED" ? "bg-slate-50 opacity-65 dark:bg-slate-800/40" : ""
                }
              >
                <td className="px-4 py-3 whitespace-nowrap">{t.txn_date}</td>
                <td className="px-4 py-3 text-xs font-semibold">
                  {t.txn_type.replace(/_/g, " ")}
                  {t.expense_category && (
                    <span className="block font-normal text-slate-500 dark:text-slate-400">
                      {t.expense_category}
                    </span>
                  )}
                </td>
                <td className="px-4 py-3">
                  <span className="font-medium">{t.party_name || "—"}</span>
                  {t.description && (
                    <span className="block text-xs text-slate-500 dark:text-slate-400">
                      {t.description}
                    </span>
                  )}
                  {t.txn_type === "CREDIT_SALE" && t.cash_paid_amount + t.bank_paid_amount > 0 && (
                    <span className="mt-0.5 inline-block rounded bg-sky-50 px-1.5 py-0.5 text-[10px] font-medium text-sky-800 dark:bg-sky-950/60 dark:text-sky-300">
                      {formatPaise(t.cash_paid_amount + t.bank_paid_amount)} counter +{" "}
                      {formatPaise(t.credit_amount)} receivable
                    </span>
                  )}
                </td>
                <td className="px-4 py-3 text-xs">{t.payment_mode}</td>
                <td className="px-4 py-3 text-right font-semibold">
                  {formatPaise(t.total_amount)}
                </td>
                <td className="px-4 py-3 text-right">
                  {formatPaise(t.cash_paid_amount + t.bank_paid_amount)}
                </td>
                <td className="px-4 py-3 text-right">{formatPaise(t.credit_amount)}</td>
                <td className="px-4 py-3 text-xs">
                  <span
                    className={`rounded-full px-2 py-0.5 font-medium ${
                      t.status === "POSTED"
                        ? "bg-emerald-50 text-emerald-700 dark:bg-emerald-950/60 dark:text-emerald-300"
                        : "bg-slate-200 text-slate-700 dark:bg-slate-700 dark:text-slate-200"
                    }`}
                  >
                    {t.status}
                  </span>
                </td>
                <td className="px-4 py-3 text-right whitespace-nowrap">
                  {t.status === "POSTED" && (
                    <div className="inline-flex gap-1.5">
                      <button
                        onClick={() => onEdit(t)}
                        className="inline-flex items-center gap-1 rounded border border-slate-300 px-2 py-1 text-xs hover:bg-slate-50 dark:border-slate-700 dark:hover:bg-slate-800"
                      >
                        <Edit3 className="h-3 w-3" /> Edit
                      </button>
                      <button
                        disabled={busyId === t.id}
                        onClick={() => handleReverse(t)}
                        className="inline-flex items-center gap-1 rounded border border-rose-200 px-2 py-1 text-xs text-rose-700 hover:bg-rose-50 dark:border-rose-800 dark:text-rose-400 dark:hover:bg-rose-950/50"
                      >
                        <RotateCcw className="h-3 w-3" /> Reverse
                      </button>
                    </div>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
