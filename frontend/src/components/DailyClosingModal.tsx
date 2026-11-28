"use client";

import { useState } from "react";
import { AlertTriangle, CheckCircle2, X } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { formatPaise, parseRupeesToPaise, todayISO } from "@/lib/money";
import { ClosingPreview } from "@/lib/types";

interface Props {
  token: string;
  initialDate?: string;
  onClose: () => void;
  onRecordMissingPayment: () => void;
  onCompleted: () => void;
}

export function DailyClosingModal({
  token,
  initialDate,
  onClose,
  onRecordMissingPayment,
  onCompleted,
}: Props) {
  const [closingDate, setClosingDate] = useState(initialDate || todayISO());
  const [actualCashStr, setActualCashStr] = useState("");
  const [actualBankStr, setActualBankStr] = useState("");
  const [estimateStr, setEstimateStr] = useState("");
  const [outflowsConfirmed, setOutflowsConfirmed] = useState(false);
  const [negAck, setNegAck] = useState(false);

  const [preview, setPreview] = useState<ClosingPreview | null>(null);
  const [aiNote, setAiNote] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  async function handlePreview(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    const cashP = parseRupeesToPaise(actualCashStr);
    const bankP = parseRupeesToPaise(actualBankStr);
    if (cashP === null || bankP === null) {
      setError("Please enter valid non-negative Cash and Bank/UPI balances.");
      return;
    }
    const estP = estimateStr.trim() ? parseRupeesToPaise(estimateStr) : null;
    if (estimateStr.trim() && estP === null) {
      setError("Owner estimate must be a valid rupee amount.");
      return;
    }

    setLoading(true);
    try {
      const prev = await apiFetch<ClosingPreview>("/api/closings/preview", token, {
        method: "POST",
        body: JSON.stringify({
          closing_date: closingDate,
          actual_cash: cashP,
          actual_bank: bankP,
          owner_sales_estimate: estP,
        }),
      });
      setPreview(prev);
      const exp = await apiFetch<{ explanation: string }>("/api/ai/explain-closing", token, {
        method: "POST",
        body: JSON.stringify({
          closing_date: closingDate,
          actual_cash: cashP,
          actual_bank: bankP,
          owner_sales_estimate: estP,
        }),
      });
      setAiNote(exp.explanation);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not calculate preview");
    } finally {
      setLoading(false);
    }
  }

  async function handleFinalize() {
    if (!preview) return;
    setError(null);
    setLoading(true);
    try {
      await apiFetch("/api/closings/finalize", token, {
        method: "POST",
        body: JSON.stringify({
          closing_date: preview.closing_date,
          actual_cash: preview.actual_cash,
          actual_bank: preview.actual_bank,
          owner_sales_estimate: preview.owner_sales_estimate,
          negative_acknowledged: negAck,
          ai_explanation: aiNote,
        }),
      });
      onCompleted();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to finalize closing");
    } finally {
      setLoading(false);
    }
  }

  async function handleMarkNonOperating() {
    setError(null);
    setLoading(true);
    try {
      await apiFetch("/api/closings/non-operating", token, {
        method: "POST",
        body: JSON.stringify({ closing_date: closingDate, reason: "Shop closed / Holiday" }),
      });
      onCompleted();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not mark non-operating");
    } finally {
      setLoading(false);
    }
  }

  const requiresNegAck =
    preview !== null && (preview.net_sales <= 0 || preview.derived_cash_and_bank_sales < 0);

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/60 p-4 overflow-y-auto">
      <div className="w-full max-w-xl rounded-2xl border border-slate-200 bg-white p-6 shadow-xl dark:border-slate-800 dark:bg-slate-900">
        <div className="flex items-center justify-between border-b border-slate-100 pb-3 dark:border-slate-800">
          <h2 className="text-lg font-bold text-slate-900 dark:text-slate-100">
            Daily Closing &amp; Sales Reconciliation
          </h2>
          <button
            onClick={onClose}
            className="rounded-lg p-1 text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        {error && (
          <div className="mt-3 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700 dark:border-red-800 dark:bg-red-950/50 dark:text-red-300">
            {error}
          </div>
        )}

        {!preview ? (
          <form onSubmit={handlePreview} className="mt-4 space-y-4">
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
              <div>
                <label className="block text-xs font-medium text-slate-700 dark:text-slate-300">
                  Closing Date
                </label>
                <input
                  type="date"
                  required
                  value={closingDate}
                  onChange={(e) => setClosingDate(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700 dark:text-slate-300">
                  Actual Cash (₹)
                </label>
                <input
                  required
                  value={actualCashStr}
                  onChange={(e) => setActualCashStr(e.target.value)}
                  placeholder="17000"
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700 dark:text-slate-300">
                  Actual Bank/UPI (₹)
                </label>
                <input
                  required
                  value={actualBankStr}
                  onChange={(e) => setActualBankStr(e.target.value)}
                  placeholder="19000"
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
            </div>

            <div className="rounded-xl border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900 dark:border-amber-800 dark:bg-amber-950/40 dark:text-amber-200">
              <p className="font-semibold">Unrecorded Outflow Safeguard Check</p>
              <p className="mt-1">
                Any payments not yet entered today (tea, labour, personal use, small supplier
                payments)? Missing outflows silently lower derived sales.
              </p>
              <div className="mt-2 flex flex-wrap items-center gap-3">
                <label className="flex items-center gap-1.5 font-medium">
                  <input
                    type="checkbox"
                    checked={outflowsConfirmed}
                    onChange={(e) => setOutflowsConfirmed(e.target.checked)}
                  />
                  All payments for {closingDate} are entered
                </label>
                <button
                  type="button"
                  onClick={onRecordMissingPayment}
                  className="font-semibold underline"
                >
                  + Record Missing Payment
                </button>
              </div>
            </div>

            <div>
              <label className="block text-xs font-medium text-slate-700 dark:text-slate-300">
                Owner Sales Estimate (Optional, ₹)
              </label>
              <input
                value={estimateStr}
                onChange={(e) => setEstimateStr(e.target.value)}
                placeholder="Leave blank to skip"
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
            </div>

            <div className="flex flex-wrap items-center justify-between gap-2 pt-2">
              <button
                type="button"
                disabled={loading}
                onClick={handleMarkNonOperating}
                className="rounded-lg border border-slate-300 px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:text-slate-200 dark:hover:bg-slate-800"
              >
                Mark Day Non-Operating
              </button>
              <div className="flex gap-2">
                <button
                  type="button"
                  onClick={onClose}
                  className="rounded-lg border border-slate-300 px-4 py-2 text-sm font-medium text-slate-700 dark:border-slate-700 dark:text-slate-200"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={loading || !outflowsConfirmed}
                  className="rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white hover:bg-brand-700 disabled:opacity-50"
                >
                  {loading ? "Calculating..." : "Calculate Summary"}
                </button>
              </div>
            </div>
          </form>
        ) : (
          <div className="mt-4 space-y-4">
            <div className="rounded-xl border border-slate-200 bg-slate-50 p-4 text-sm space-y-1.5 dark:border-slate-700 dark:bg-slate-800">
              <div className="flex justify-between">
                <span className="text-slate-600 dark:text-slate-300">Opening Combined (Cash + Bank)</span>
                <span>{formatPaise(preview.opening_combined)}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-600 dark:text-slate-300">Closing Combined (Cash + Bank)</span>
                <span>{formatPaise(preview.closing_combined)}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-600 dark:text-slate-300">+ Total Payments</span>
                <span>{formatPaise(preview.total_payments)}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-600 dark:text-slate-300">- Non-Sales Receipts</span>
                <span>{formatPaise(preview.non_sales_receipts)}</span>
              </div>
              <div className="border-t border-slate-200 pt-1.5 flex justify-between font-medium dark:border-slate-700">
                <span>Derived Cash & Bank Sales</span>
                <span>
                  {formatPaise(preview.derived_cash_and_bank_sales)} (Cash{" "}
                  {formatPaise(preview.derived_cash_sales)}, UPI{" "}
                  {formatPaise(preview.derived_bank_sales)})
                </span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-600 dark:text-slate-300">+ Unpaid Credit Sales</span>
                <span>{formatPaise(preview.unpaid_credit_sales)}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-600 dark:text-slate-300">- Customer Refunds</span>
                <span>{formatPaise(preview.customer_refunds)}</span>
              </div>
              <div className="border-t border-slate-200 pt-2 flex justify-between text-base font-bold text-slate-900 dark:border-slate-700 dark:text-slate-100">
                <span>Net Sales</span>
                <span className="text-brand-700 dark:text-emerald-400">
                  {formatPaise(preview.net_sales)}
                </span>
              </div>
              {preview.unexplained_variance !== null && (
                <div className="flex justify-between text-xs text-amber-800 dark:text-amber-300 pt-1">
                  <span>Unexplained Difference (Derived - Estimate)</span>
                  <span className="font-semibold">{formatPaise(preview.unexplained_variance)}</span>
                </div>
              )}
            </div>

            {preview.master_formula && (
              <details className="rounded-xl border border-slate-200 bg-white p-3 text-xs dark:border-slate-700 dark:bg-slate-800/70">
                <summary className="cursor-pointer font-semibold text-slate-800 dark:text-slate-200">
                  CA Master Formula Proof (Receivables / Payables / Liquid Reconciliation)
                </summary>
                <div className="mt-2.5 space-y-1 text-slate-600 dark:text-slate-300">
                  <div className="flex justify-between">
                    <span>+ Closing Cash &amp; Bank/UPI</span>
                    <span>{formatPaise(preview.master_formula.closing_combined)}</span>
                  </div>
                  <div className="flex justify-between">
                    <span>+ Total Purchases (excl. NON_CASH)</span>
                    <span>{formatPaise(preview.master_formula.purchases_excl_non_cash)}</span>
                  </div>
                  <div className="flex justify-between">
                    <span>+ Capital Withdrawn / Drawings</span>
                    <span>{formatPaise(preview.master_formula.drawings_cash_bank)}</span>
                  </div>
                  <div className="flex justify-between">
                    <span>+ Actual Cash/Bank Expense Outflows</span>
                    <span>{formatPaise(preview.master_formula.cash_bank_expense_outflows)}</span>
                  </div>
                  <div className="flex justify-between">
                    <span>+ Fixed Assets Purchased (Cash/Bank)</span>
                    <span>{formatPaise(preview.master_formula.fixed_assets_purchased)}</span>
                  </div>
                  <div className="flex justify-between">
                    <span>+ Loan Repaid &amp; Interest Paid</span>
                    <span>{formatPaise(preview.master_formula.loan_repaid_and_interest)}</span>
                  </div>
                  <div className="flex justify-between">
                    <span>+ Closing Receivables (Debtors)</span>
                    <span>{formatPaise(preview.master_formula.closing_receivables)}</span>
                  </div>
                  <div className="flex justify-between">
                    <span>+ Opening Payables (Creditors)</span>
                    <span>{formatPaise(preview.master_formula.opening_payables)}</span>
                  </div>
                  <div className="flex justify-between text-rose-700 dark:text-rose-400">
                    <span>- Opening Cash &amp; Bank/UPI</span>
                    <span>-{formatPaise(preview.master_formula.opening_combined)}</span>
                  </div>
                  <div className="flex justify-between text-rose-700 dark:text-rose-400">
                    <span>- Capital Introduced &amp; Loans Taken</span>
                    <span>
                      -{formatPaise(
                        preview.master_formula.capital_introduced +
                          preview.master_formula.loans_taken
                      )}
                    </span>
                  </div>
                  <div className="flex justify-between text-rose-700 dark:text-rose-400">
                    <span>- Other Cash/UPI Inflows (Asset Sold, etc.)</span>
                    <span>-{formatPaise(preview.master_formula.other_cash_inflows)}</span>
                  </div>
                  <div className="flex justify-between text-rose-700 dark:text-rose-400">
                    <span>- Opening Receivables (Debtors)</span>
                    <span>-{formatPaise(preview.master_formula.opening_receivables)}</span>
                  </div>
                  <div className="flex justify-between text-rose-700 dark:text-rose-400">
                    <span>- Closing Payables (Creditors)</span>
                    <span>-{formatPaise(preview.master_formula.closing_payables)}</span>
                  </div>
                  <div className="border-t border-slate-200 pt-1.5 flex justify-between font-bold text-slate-900 dark:border-slate-700 dark:text-slate-100">
                    <span>Total Net Sales (Master Formula)</span>
                    <span className="text-brand-700 dark:text-emerald-400">
                      {formatPaise(preview.master_formula.net_sales)}
                    </span>
                  </div>
                </div>
              </details>
            )}

            {preview.flags.length > 0 && (
              <div className="flex items-start gap-2 rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900 dark:border-amber-800 dark:bg-amber-950/40 dark:text-amber-200">
                <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5" />
                <div>
                  <span className="font-semibold">Flags:</span> {preview.flags.join(", ")}
                </div>
              </div>
            )}

            {aiNote && (
              <div className="rounded-lg border border-slate-200 bg-white p-3 text-xs text-slate-700 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-300">
                <span className="font-semibold text-slate-900 dark:text-slate-100">Note: </span>
                {aiNote}
              </div>
            )}

            {requiresNegAck && (
              <label className="flex items-center gap-2 rounded-lg border border-red-200 bg-red-50 p-3 text-xs font-medium text-red-800 dark:border-red-800 dark:bg-red-950/50 dark:text-red-300">
                <input
                  type="checkbox"
                  checked={negAck}
                  onChange={(e) => setNegAck(e.target.checked)}
                />
                I acknowledge zero or negative derived sales and want to lock this day.
              </label>
            )}

            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setPreview(null)}
                className="rounded-lg border border-slate-300 px-4 py-2 text-sm font-medium text-slate-700 dark:border-slate-700 dark:text-slate-200"
              >
                Back
              </button>
              <button
                type="button"
                disabled={loading || (requiresNegAck && !negAck)}
                onClick={handleFinalize}
                className="inline-flex items-center gap-1.5 rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white hover:bg-brand-700 disabled:opacity-50"
              >
                <CheckCircle2 className="h-4 w-4" />
                {loading ? "Locking Day..." : "Confirm & Lock Day"}
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
