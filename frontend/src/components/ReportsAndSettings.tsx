"use client";

import { useState } from "react";
import { SalesTrendChart } from "@/components/DashboardCharts";
import { apiFetch } from "@/lib/api";
import { formatPaise } from "@/lib/money";
import { UI_STRINGS } from "@/lib/strings";
import { DailyClosingItem, OverviewData } from "@/lib/types";

export function ReportsView({
  token,
  overview,
  closings,
  onOpenClosing,
  onRefresh,
}: {
  token: string;
  overview: OverviewData;
  closings: DailyClosingItem[];
  onOpenClosing: (d: string) => void;
  onRefresh: () => void;
}) {
  const [error, setError] = useState<string | null>(null);
  const [reviewRange, setReviewRange] = useState<"weekly" | "monthly">("weekly");
  const cashIndication = overview.sales_total - overview.purchases_total - overview.expenses_total;
  const series30d = overview.daily_sales_30d ?? overview.sales_trend;
  const reviewPoints = reviewRange === "weekly" ? series30d.slice(-7) : series30d;

  async function handleReopen(closingDate: string) {
    const reason = window.prompt(`Reason for reopening ${closingDate}:`, "Need to adjust entry");
    if (!reason) return;
    setError(null);
    try {
      await apiFetch(`/api/closings/${closingDate}/reopen`, token, {
        method: "POST",
        body: JSON.stringify({ reason }),
      });
      onRefresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not reopen day");
    }
  }

  return (
    <div className="space-y-5">
      <div className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-xs text-amber-900 dark:border-amber-800 dark:bg-amber-950/40 dark:text-amber-200">
        <p className="font-semibold">{UI_STRINGS.cashBasedNotice}</p>
        <p className="mt-1">
          Period Cash-Based Indication (Sales - Purchases - Expenses):{" "}
          <span className="font-bold">{formatPaise(cashIndication)}</span>
        </p>
      </div>

      <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
            Daily Sales Review Graph
          </h3>
          <div className="flex rounded-lg bg-slate-100 p-0.5 text-[11px] font-medium dark:bg-slate-800">
            <button
              type="button"
              onClick={() => setReviewRange("weekly")}
              className={`rounded-md px-2.5 py-1 transition ${
                reviewRange === "weekly"
                  ? "bg-white text-slate-900 shadow-sm dark:bg-slate-700 dark:text-white"
                  : "text-slate-600 dark:text-slate-300"
              }`}
            >
              Weekly Review (7D)
            </button>
            <button
              type="button"
              onClick={() => setReviewRange("monthly")}
              className={`rounded-md px-2.5 py-1 transition ${
                reviewRange === "monthly"
                  ? "bg-white text-slate-900 shadow-sm dark:bg-slate-700 dark:text-white"
                  : "text-slate-600 dark:text-slate-300"
              }`}
            >
              Monthly Review (30D)
            </button>
          </div>
        </div>
        <SalesTrendChart points={reviewPoints} />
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
              <th className="px-4 py-3">Status</th>
              <th className="px-4 py-3 text-right">Net Sales</th>
              <th className="px-4 py-3 text-right">Purchases</th>
              <th className="px-4 py-3 text-right">Expenses</th>
              <th className="px-4 py-3 text-right">Closing Cash</th>
              <th className="px-4 py-3 text-right">Closing Bank</th>
              <th className="px-4 py-3 text-right">Action</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
            {closings.map((c) => (
              <tr key={c.id}>
                <td className="px-4 py-3 font-medium">{c.closing_date}</td>
                <td className="px-4 py-3 text-xs">{c.status}</td>
                <td className="px-4 py-3 text-right font-semibold text-brand-700 dark:text-emerald-400">
                  {formatPaise(c.net_sales)}
                </td>
                <td className="px-4 py-3 text-right">{formatPaise(c.total_purchases)}</td>
                <td className="px-4 py-3 text-right">{formatPaise(c.total_expenses)}</td>
                <td className="px-4 py-3 text-right">{formatPaise(c.actual_cash)}</td>
                <td className="px-4 py-3 text-right">{formatPaise(c.actual_bank)}</td>
                <td className="px-4 py-3 text-right">
                  {c.status === "COMPLETED" ? (
                    <button
                      onClick={() => handleReopen(c.closing_date)}
                      className="rounded border border-slate-300 px-2.5 py-1 text-xs font-medium hover:bg-slate-50 dark:border-slate-700 dark:hover:bg-slate-800"
                    >
                      Reopen
                    </button>
                  ) : (
                    <button
                      onClick={() => onOpenClosing(c.closing_date)}
                      className="rounded bg-brand-600 px-2.5 py-1 text-xs font-semibold text-white"
                    >
                      Close Now
                    </button>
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

export function SettingsView({
  token,
  business,
  onUpdated,
}: {
  token: string;
  business: {
    name: string;
    owner_name: string;
    business_type: string;
    mobile: string;
    start_date: string;
    anomaly_threshold_pct: number;
    telegram_linked: boolean;
  };
  onUpdated: () => void;
}) {
  const [name, setName] = useState(business.name);
  const [ownerName, setOwnerName] = useState(business.owner_name);
  const [mobile, setMobile] = useState(business.mobile);
  const [threshold, setThreshold] = useState(String(business.anomaly_threshold_pct));
  const [linkCode, setLinkCode] = useState<string | null>(null);
  const [savedMsg, setSavedMsg] = useState<string | null>(null);
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [pwError, setPwError] = useState<string | null>(null);
  const [pwSavedMsg, setPwSavedMsg] = useState<string | null>(null);
  const [pwSaving, setPwSaving] = useState(false);

  async function handleSave(e: React.FormEvent) {
    e.preventDefault();
    await apiFetch("/api/business", token, {
      method: "PATCH",
      body: JSON.stringify({
        name,
        owner_name: ownerName,
        mobile,
        anomaly_threshold_pct: Number(threshold) || 40,
      }),
    });
    setSavedMsg("Settings saved.");
    onUpdated();
  }

  async function handleGenerateLinkCode() {
    const res = await apiFetch<{ link_code: string; expires_at: string }>(
      "/api/auth/telegram-link-code",
      token,
      { method: "POST" }
    );
    setLinkCode(res.link_code);
  }

  async function handleChangePassword(e: React.FormEvent) {
    e.preventDefault();
    setPwError(null);
    setPwSavedMsg(null);
    if (newPassword.length < 6) {
      setPwError("New password must be at least 6 characters.");
      return;
    }
    if (newPassword !== confirmPassword) {
      setPwError("New passwords do not match.");
      return;
    }
    setPwSaving(true);
    try {
      const res = await apiFetch<{ status: string; message: string }>(
        "/api/auth/change-password",
        token,
        {
          method: "POST",
          body: JSON.stringify({
            current_password: currentPassword,
            new_password: newPassword,
          }),
        }
      );
      setCurrentPassword("");
      setNewPassword("");
      setConfirmPassword("");
      setPwSavedMsg(res.message);
    } catch (err) {
      setPwError(err instanceof Error ? err.message : "Failed to update password");
    } finally {
      setPwSaving(false);
    }
  }

  return (
    <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
      <form
        onSubmit={handleSave}
        className="space-y-4 rounded-xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900"
      >
        <h3 className="text-base font-bold text-slate-900 dark:text-slate-100">
          Business Profile
        </h3>
        <div>
          <label className="block text-xs font-medium text-slate-700 dark:text-slate-300">
            Shop Name
          </label>
          <input
            value={name}
            onChange={(e) => setName(e.target.value)}
            className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
          />
        </div>
        <div>
          <label className="block text-xs font-medium text-slate-700 dark:text-slate-300">
            Owner Name
          </label>
          <input
            value={ownerName}
            onChange={(e) => setOwnerName(e.target.value)}
            className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
          />
        </div>
        <div className="grid grid-cols-2 gap-3">
          <div>
            <label className="block text-xs font-medium text-slate-700 dark:text-slate-300">
              Mobile
            </label>
            <input
              value={mobile}
              onChange={(e) => setMobile(e.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-700 dark:text-slate-300">
              Sales Anomaly Threshold (%)
            </label>
            <input
              type="number"
              min={5}
              max={200}
              value={threshold}
              onChange={(e) => setThreshold(e.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
        </div>
        <p className="text-xs text-slate-500 dark:text-slate-400">
          Language: English | Bookkeeping Start Date: {business.start_date}
        </p>
        {savedMsg && (
          <p className="text-xs font-medium text-brand-700 dark:text-emerald-400">{savedMsg}</p>
        )}
        <button
          type="submit"
          className="rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white hover:bg-brand-700"
        >
          Save Settings
        </button>
      </form>

      <div className="space-y-4 rounded-xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <h3 className="text-base font-bold text-slate-900 dark:text-slate-100">
          Telegram Bot Sync
        </h3>
        <p className="text-sm text-slate-600 dark:text-slate-300">
          Status:{" "}
          <span className="font-semibold">
            {business.telegram_linked ? "Linked" : "Not linked yet"}
          </span>
        </p>
        <p className="text-xs text-slate-500 dark:text-slate-400">
          Generate a 6-digit one-time code below, then send <code>/link &lt;code&gt;</code> to
          your Business Saathi Telegram bot.
        </p>
        <button
          type="button"
          onClick={handleGenerateLinkCode}
          className="rounded-lg border border-brand-600 bg-brand-50 px-4 py-2 text-sm font-semibold text-brand-700 hover:bg-brand-100 dark:border-emerald-700 dark:bg-emerald-950/60 dark:text-emerald-300 dark:hover:bg-emerald-900/60"
        >
          Generate One-Time Link Code
        </button>
        {linkCode && (
          <div className="rounded-xl border border-slate-200 bg-slate-50 p-4 text-center dark:border-slate-700 dark:bg-slate-800">
            <p className="text-xs text-slate-500 dark:text-slate-400">
              Send this command in Telegram (valid 15 min):
            </p>
            <p className="mt-1 font-mono text-2xl font-bold tracking-widest text-slate-900 dark:text-slate-100">
              /link {linkCode}
            </p>
          </div>
        )}
      </div>

      <form
        onSubmit={handleChangePassword}
        className="space-y-4 rounded-xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900 lg:col-span-2"
      >
        <h3 className="text-base font-bold text-slate-900 dark:text-slate-100">
          Change Password
        </h3>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
          <div>
            <label className="block text-xs font-medium text-slate-700 dark:text-slate-300">
              Current Password
            </label>
            <input
              type="password"
              required
              value={currentPassword}
              onChange={(e) => setCurrentPassword(e.target.value)}
              placeholder="••••••••"
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-700 dark:text-slate-300">
              New Password (min 6 chars)
            </label>
            <input
              type="password"
              required
              minLength={6}
              value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)}
              placeholder="••••••••"
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-700 dark:text-slate-300">
              Confirm New Password
            </label>
            <input
              type="password"
              required
              minLength={6}
              value={confirmPassword}
              onChange={(e) => setConfirmPassword(e.target.value)}
              placeholder="••••••••"
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
        </div>
        {pwError && (
          <p className="text-xs font-medium text-red-600 dark:text-rose-400">{pwError}</p>
        )}
        {pwSavedMsg && (
          <p className="text-xs font-medium text-brand-700 dark:text-emerald-400">{pwSavedMsg}</p>
        )}
        <button
          type="submit"
          disabled={pwSaving}
          className="rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white hover:bg-brand-700 disabled:opacity-50"
        >
          {pwSaving ? "Updating..." : "Update Password"}
        </button>
      </form>
    </div>
  );
}
