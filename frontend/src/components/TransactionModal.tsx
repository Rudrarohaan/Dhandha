"use client";

import { useState } from "react";
import { Sparkles, X } from "lucide-react";
import { apiFetch, newIdempotencyKey } from "@/lib/api";
import { formatPaise, paiseToInputString, parseRupeesToPaise, todayISO } from "@/lib/money";
import {
  EXPENSE_CATEGORIES,
  NON_CASH_COUNTERS,
  TXN_TYPES,
  UI_STRINGS,
} from "@/lib/strings";
import { AIExtractResult, PartyItem, TransactionItem } from "@/lib/types";

interface Props {
  token: string;
  parties: PartyItem[];
  editingTxn?: TransactionItem | null;
  defaultTxnType?: string;
  onClose: () => void;
  onSaved: () => void;
  onPartyCreated: (party: PartyItem) => void;
}

export function TransactionModal({
  token,
  parties,
  editingTxn,
  defaultTxnType = "PURCHASE",
  onClose,
  onSaved,
  onPartyCreated,
}: Props) {
  const [aiText, setAiText] = useState("");
  const [aiLoading, setAiLoading] = useState(false);
  const [aiNote, setAiNote] = useState<string | null>(null);
  const [aiLogId, setAiLogId] = useState<number | null>(null);
  const [unknownParty, setUnknownParty] = useState<{
    name: string;
    type: "CUSTOMER" | "SUPPLIER";
  } | null>(null);

  const [txnType, setTxnType] = useState(editingTxn?.txn_type ?? defaultTxnType);
  const [txnDate, setTxnDate] = useState(editingTxn?.txn_date ?? todayISO());
  const [partyId, setPartyId] = useState<number | "">(editingTxn?.party_id ?? "");
  const [category, setCategory] = useState(editingTxn?.expense_category ?? "OTHER_EXPENSES");
  const [totalStr, setTotalStr] = useState(
    editingTxn ? paiseToInputString(editingTxn.total_amount) : ""
  );
  const [paymentMode, setPaymentMode] = useState(editingTxn?.payment_mode ?? "CASH");
  const [cashStr, setCashStr] = useState(
    editingTxn ? paiseToInputString(editingTxn.cash_paid_amount) : ""
  );
  const [bankStr, setBankStr] = useState(
    editingTxn ? paiseToInputString(editingTxn.bank_paid_amount) : ""
  );
  const [counterCode, setCounterCode] = useState("3001");
  const [description, setDescription] = useState(editingTxn?.description ?? "");
  const [reason, setReason] = useState("Updated entry");
  const [newPartyName, setNewPartyName] = useState("");
  const [showNewParty, setShowNewParty] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const needsSupplier = txnType === "PURCHASE" || txnType === "SUPPLIER_PAYMENT";
  const needsCustomer = txnType === "CREDIT_SALE" || txnType === "CUSTOMER_COLLECTION";
  const showsParty = needsSupplier || needsCustomer;
  const filteredParties = parties.filter((p) =>
    needsSupplier ? p.party_type === "SUPPLIER" : needsCustomer ? p.party_type === "CUSTOMER" : true
  );

  const totalPaise = parseRupeesToPaise(totalStr) ?? 0;
  let cashPaid = 0;
  let bankPaid = 0;
  let nonCash = 0;
  if (paymentMode === "CASH") {
    cashPaid = cashStr === "" ? totalPaise : (parseRupeesToPaise(cashStr) ?? 0);
  } else if (paymentMode === "UPI") {
    bankPaid = bankStr === "" ? totalPaise : (parseRupeesToPaise(bankStr) ?? 0);
  } else if (paymentMode === "BOTH") {
    cashPaid = parseRupeesToPaise(cashStr) ?? 0;
    bankPaid = parseRupeesToPaise(bankStr) ?? 0;
  } else if (paymentMode === "NON_CASH") {
    nonCash = totalPaise;
  }
  const creditPaise = Math.max(0, totalPaise - cashPaid - bankPaid - nonCash);

  async function handleAiExtract() {
    if (!aiText.trim()) return;
    setError(null);
    setAiLoading(true);
    setAiNote(null);
    setUnknownParty(null);
    try {
      const res = await apiFetch<AIExtractResult>("/api/ai/extract", token, {
        method: "POST",
        body: JSON.stringify({ text: aiText, reference_date: txnDate }),
      });
      if (!res.available) {
        setAiNote("AI provider not configured — please fill the form below directly.");
        return;
      }
      setAiLogId(res.log_id);
      const ext = res.extracted;
      if (ext.type) setTxnType(ext.type);
      if (ext.txn_date) setTxnDate(ext.txn_date);
      if (ext.category) setCategory(ext.category);
      if (ext.total_amount_paise !== null) setTotalStr(paiseToInputString(ext.total_amount_paise));
      if (ext.payment_mode) setPaymentMode(ext.payment_mode);
      if (ext.cash_paid_paise !== null) setCashStr(paiseToInputString(ext.cash_paid_paise));
      else if (ext.paid_amount_paise !== null && ext.payment_mode === "CASH") {
        setCashStr(paiseToInputString(ext.paid_amount_paise));
      }
      if (ext.bank_paid_paise !== null) setBankStr(paiseToInputString(ext.bank_paid_paise));
      else if (ext.paid_amount_paise !== null && ext.payment_mode === "UPI") {
        setBankStr(paiseToInputString(ext.paid_amount_paise));
      }
      if (ext.description) setDescription(ext.description);
      if (res.matched_party_id) setPartyId(res.matched_party_id);
      if (res.unknown_party_name && res.expected_party_type) {
        setUnknownParty({ name: res.unknown_party_name, type: res.expected_party_type });
      }
      setAiNote(
        res.validation_errors.length > 0
          ? `Review warnings: ${res.validation_errors.join("; ")}`
          : "AI filled fields below. Please verify and tap Confirm & Post."
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "AI extraction failed");
    } finally {
      setAiLoading(false);
    }
  }

  async function handleQuickCreateParty(name: string, type: "CUSTOMER" | "SUPPLIER") {
    setError(null);
    try {
      const created = await apiFetch<PartyItem>("/api/parties", token, {
        method: "POST",
        body: JSON.stringify({ name, party_type: type }),
      });
      onPartyCreated(created);
      setPartyId(created.party_id);
      setUnknownParty(null);
      setShowNewParty(false);
      setNewPartyName("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not create party");
    }
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    if (totalPaise <= 0) {
      setError("Please enter a valid positive amount.");
      return;
    }
    setSaving(true);
    try {
      const payload = {
        txn_type: txnType,
        txn_date: txnDate,
        total_amount: totalPaise,
        payment_mode: paymentMode,
        cash_paid_amount: cashPaid,
        bank_paid_amount: bankPaid,
        non_cash_amount: nonCash,
        party_id: showsParty && partyId !== "" ? Number(partyId) : null,
        expense_category: txnType === "EXPENSE" ? category : null,
        counter_account_code: paymentMode === "NON_CASH" ? counterCode : null,
        description,
        source: "web",
        idempotency_key: newIdempotencyKey("web"),
      };

      if (editingTxn) {
        await apiFetch<TransactionItem>(`/api/transactions/${editingTxn.id}/edit`, token, {
          method: "POST",
          body: JSON.stringify({ new_transaction: payload, reason }),
        });
      } else {
        const posted = await apiFetch<TransactionItem>("/api/transactions", token, {
          method: "POST",
          body: JSON.stringify(payload),
        });
        if (aiLogId) {
          await apiFetch(
            `/api/ai/extractions/${aiLogId}/decision?decision=CONFIRMED&resulting_txn_id=${posted.id}`,
            token,
            { method: "POST" }
          );
        }
      }
      onSaved();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save transaction");
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/60 p-4 overflow-y-auto">
      <div className="w-full max-w-xl rounded-2xl border border-slate-200 bg-white p-6 shadow-xl dark:border-slate-800 dark:bg-slate-900">
        <div className="flex items-center justify-between border-b border-slate-100 pb-3 dark:border-slate-800">
          <h2 className="text-lg font-bold text-slate-900 dark:text-slate-100">
            {editingTxn ? `Correct Transaction #${editingTxn.id}` : "Record Transaction"}
          </h2>
          <button
            onClick={onClose}
            className="rounded-lg p-1 text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        {!editingTxn && (
          <div className="mt-4 rounded-xl border border-brand-100 bg-brand-50/50 p-3 dark:border-emerald-900 dark:bg-emerald-950/30">
            <label className="flex items-center gap-1.5 text-xs font-semibold text-brand-700 dark:text-emerald-400">
              <Sparkles className="h-3.5 w-3.5" />
              Hinglish / English Quick Extract
            </label>
            <div className="mt-1.5 flex gap-2">
              <input
                value={aiText}
                onChange={(e) => setAiText(e.target.value)}
                placeholder="e.g. Ramesh se 5000 ka maal liya, 2000 diya"
                className="flex-1 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm"
              />
              <button
                type="button"
                disabled={aiLoading}
                onClick={handleAiExtract}
                className="rounded-lg bg-brand-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-brand-700 disabled:opacity-50"
              >
                {aiLoading ? "Parsing..." : "Extract"}
              </button>
            </div>
            <p className="mt-1 text-[11px] text-slate-500 dark:text-slate-400">
              {UI_STRINGS.aiReadOnlyNotice}
            </p>
            {aiNote && (
              <p className="mt-1.5 text-xs font-medium text-brand-700 dark:text-emerald-300">
                {aiNote}
              </p>
            )}
            {unknownParty && (
              <div className="mt-2 flex items-center justify-between rounded-lg bg-amber-50 px-2.5 py-1.5 text-xs text-amber-900 dark:bg-amber-950/60 dark:text-amber-200">
                <span>
                  Party &ldquo;{unknownParty.name}&rdquo; not in {unknownParty.type.toLowerCase()} list.
                </span>
                <button
                  type="button"
                  onClick={() => handleQuickCreateParty(unknownParty.name, unknownParty.type)}
                  className="font-semibold underline"
                >
                  Create Now
                </button>
              </div>
            )}
          </div>
        )}

        {error && (
          <div className="mt-3 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700 dark:border-red-800 dark:bg-red-950/50 dark:text-red-300">
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit} className="mt-4 space-y-3">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div>
              <label className="block text-xs font-medium text-slate-700 dark:text-slate-300">
                Transaction Type
              </label>
              <select
                value={txnType}
                onChange={(e) => setTxnType(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              >
                {TXN_TYPES.map((t) => (
                  <option key={t.value} value={t.value}>
                    {t.label}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 dark:text-slate-300">
                Date
              </label>
              <input
                type="date"
                required
                value={txnDate}
                onChange={(e) => setTxnDate(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
          </div>

          {showsParty && (
            <div>
              <div className="flex items-center justify-between">
                <label className="block text-xs font-medium text-slate-700 dark:text-slate-300">
                  {needsSupplier ? "Supplier" : "Customer"}
                </label>
                <button
                  type="button"
                  onClick={() => setShowNewParty(!showNewParty)}
                  className="text-xs font-semibold text-brand-600 dark:text-emerald-400 hover:underline"
                >
                  {showNewParty ? "Choose Existing" : "+ New Party"}
                </button>
              </div>
              {showNewParty ? (
                <div className="mt-1 flex gap-2">
                  <input
                    value={newPartyName}
                    onChange={(e) => setNewPartyName(e.target.value)}
                    placeholder="Enter party name"
                    className="flex-1 rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                  <button
                    type="button"
                    onClick={() =>
                      newPartyName.trim() &&
                      handleQuickCreateParty(
                        newPartyName.trim(),
                        needsSupplier ? "SUPPLIER" : "CUSTOMER"
                      )
                    }
                    className="rounded-lg bg-slate-800 px-3 py-2 text-xs font-semibold text-white dark:bg-slate-700"
                  >
                    Add
                  </button>
                </div>
              ) : (
                <select
                  value={partyId}
                  onChange={(e) => setPartyId(e.target.value ? Number(e.target.value) : "")}
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                >
                  <option value="">-- Select --</option>
                  {filteredParties.map((p) => (
                    <option key={p.party_id} value={p.party_id}>
                      {p.name} (Bal: {formatPaise(p.balance)})
                    </option>
                  ))}
                </select>
              )}
            </div>
          )}

          {txnType === "EXPENSE" && (
            <div>
              <label className="block text-xs font-medium text-slate-700 dark:text-slate-300">
                Expense Category
              </label>
              <select
                value={category}
                onChange={(e) => setCategory(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              >
                {EXPENSE_CATEGORIES.map((c) => (
                  <option key={c.value} value={c.value}>
                    {c.label}
                  </option>
                ))}
              </select>
            </div>
          )}

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div>
              <label className="block text-xs font-medium text-slate-700 dark:text-slate-300">
                Total Amount (₹)
              </label>
              <input
                required
                value={totalStr}
                onChange={(e) => setTotalStr(e.target.value)}
                placeholder="5000"
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 dark:text-slate-300">
                Payment Mode
              </label>
              <select
                value={paymentMode}
                onChange={(e) => setPaymentMode(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              >
                <option value="CASH">Cash</option>
                <option value="UPI">Bank / UPI</option>
                <option value="BOTH">Both (Cash + UPI)</option>
                <option value="CREDIT">Full Credit</option>
                <option value="NON_CASH">Non-Cash (Counter Account)</option>
              </select>
            </div>
          </div>

          {(paymentMode === "CASH" || paymentMode === "BOTH") && (
            <div>
              <label className="block text-xs font-medium text-slate-700 dark:text-slate-300">
                Cash Paid / Received Now (₹){" "}
                {paymentMode === "CASH" && "(leave blank for full total)"}
              </label>
              <input
                value={cashStr}
                onChange={(e) => setCashStr(e.target.value)}
                placeholder={paymentMode === "CASH" ? totalStr || "0" : "0"}
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
          )}

          {(paymentMode === "UPI" || paymentMode === "BOTH") && (
            <div>
              <label className="block text-xs font-medium text-slate-700 dark:text-slate-300">
                Bank / UPI Paid / Received Now (₹){" "}
                {paymentMode === "UPI" && "(leave blank for full total)"}
              </label>
              <input
                value={bankStr}
                onChange={(e) => setBankStr(e.target.value)}
                placeholder={paymentMode === "UPI" ? totalStr || "0" : "0"}
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
          )}

          {paymentMode === "NON_CASH" && (
            <div>
              <label className="block text-xs font-medium text-slate-700 dark:text-slate-300">
                Counter Account
              </label>
              <select
                value={counterCode}
                onChange={(e) => setCounterCode(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              >
                {NON_CASH_COUNTERS.map((a) => (
                  <option key={a.code} value={a.code}>
                    {a.code} — {a.label}
                  </option>
                ))}
              </select>
            </div>
          )}

          {(txnType === "PURCHASE" || txnType === "EXPENSE" || txnType === "CREDIT_SALE") && (
            <div className="rounded-lg bg-slate-50 px-3 py-2 text-xs text-slate-700 dark:bg-slate-800 dark:text-slate-300">
              <div className="flex justify-between font-medium">
                <span>Unpaid Credit Portion:</span>
                <span>{formatPaise(creditPaise)}</span>
              </div>
              {txnType === "CREDIT_SALE" && (
                <p className="mt-1 text-[11px] text-slate-500 dark:text-slate-400">
                  {UI_STRINGS.partialCreditExplain}
                </p>
              )}
            </div>
          )}

          <div>
            <label className="block text-xs font-medium text-slate-700 dark:text-slate-300">
              Description
            </label>
            <input
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder="Optional note"
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          </div>

          {editingTxn && (
            <div>
              <label className="block text-xs font-medium text-slate-700 dark:text-slate-300">
                Correction Reason
              </label>
              <input
                required
                value={reason}
                onChange={(e) => setReason(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
          )}

          <div className="flex justify-end gap-2 pt-2">
            <button
              type="button"
              onClick={onClose}
              className="rounded-lg border border-slate-300 px-4 py-2 text-sm font-medium text-slate-700 dark:border-slate-700 dark:text-slate-200"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={saving}
              className="rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white hover:bg-brand-700 disabled:opacity-50"
            >
              {saving
                ? "Posting..."
                : editingTxn
                  ? "Post Reversal & Replacement"
                  : "Confirm & Post"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
