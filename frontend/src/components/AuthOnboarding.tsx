"use client";

import { useState } from "react";
import { ThemeToggle } from "@/components/ThemeToggle";
import { apiFetch } from "@/lib/api";
import { formatPaise, parseRupeesToPaise, todayISO } from "@/lib/money";
import { AuthSession } from "@/lib/types";

interface Props {
  onSuccess: (session: AuthSession) => void;
}

interface OpeningPartyDraft {
  name: string;
  amount: string;
}

export function AuthOnboarding({ onSuccess }: Props) {
  const [tab, setTab] = useState<"login" | "onboard">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  // Forgot / Reset password state
  const [forgotMode, setForgotMode] = useState<null | "request" | "reset">(null);
  const [resetMobile, setResetMobile] = useState("");
  const [resetCode, setResetCode] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [devResetCode, setDevResetCode] = useState<string | null>(null);

  // Onboarding wizard state
  const [step, setStep] = useState<1 | 2 | 3>(1);
  const [bizName, setBizName] = useState("");
  const [ownerName, setOwnerName] = useState("");
  const [bizType, setBizType] = useState("Kirana");
  const [mobile, setMobile] = useState("");
  const [startDate, setStartDate] = useState(todayISO());
  const [openingCash, setOpeningCash] = useState("0");
  const [openingBank, setOpeningBank] = useState("0");
  const [openingLoans, setOpeningLoans] = useState("0");
  const [customers, setCustomers] = useState<OpeningPartyDraft[]>([]);
  const [suppliers, setSuppliers] = useState<OpeningPartyDraft[]>([]);

  async function handleLogin(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setNotice(null);
    setLoading(true);
    try {
      const session = await apiFetch<AuthSession>("/api/auth/login", null, {
        method: "POST",
        body: JSON.stringify({ email, password }),
      });
      onSuccess(session);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Login failed");
    } finally {
      setLoading(false);
    }
  }

  async function handleForgotRequest(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setNotice(null);
    setLoading(true);
    try {
      const res = await apiFetch<{
        delivery_channel: "telegram" | "mobile_verified";
        message: string;
        expires_in_minutes: number;
        dev_reset_code: string | null;
      }>("/api/auth/forgot-password", null, {
        method: "POST",
        body: JSON.stringify({ email, mobile: resetMobile }),
      });
      setNotice(res.message);
      setDevResetCode(res.dev_reset_code);
      setResetCode(res.dev_reset_code ?? "");
      setForgotMode("reset");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Verification failed");
    } finally {
      setLoading(false);
    }
  }

  async function handleResetPassword(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    if (newPassword.length < 6) {
      setError("New password must be at least 6 characters.");
      return;
    }
    if (newPassword !== confirmPassword) {
      setError("New passwords do not match.");
      return;
    }
    setLoading(true);
    try {
      const res = await apiFetch<{ status: string; message: string }>(
        "/api/auth/reset-password",
        null,
        {
          method: "POST",
          body: JSON.stringify({ email, code: resetCode.trim(), new_password: newPassword }),
        }
      );
      setForgotMode(null);
      setPassword("");
      setResetMobile("");
      setResetCode("");
      setNewPassword("");
      setConfirmPassword("");
      setDevResetCode(null);
      setNotice(res.message);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Password reset failed");
    } finally {
      setLoading(false);
    }
  }

  const cashP = parseRupeesToPaise(openingCash) ?? 0;
  const bankP = parseRupeesToPaise(openingBank) ?? 0;
  const loansP = parseRupeesToPaise(openingLoans) ?? 0;
  const custTotalP = customers.reduce((s, c) => s + (parseRupeesToPaise(c.amount) ?? 0), 0);
  const supTotalP = suppliers.reduce((s, s2) => s + (parseRupeesToPaise(s2.amount) ?? 0), 0);
  const openingCapitalP = cashP + bankP + custTotalP - supTotalP - loansP;

  async function handleOnboardSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const session = await apiFetch<AuthSession>("/api/onboarding", null, {
        method: "POST",
        body: JSON.stringify({
          email,
          password,
          business_name: bizName,
          owner_name: ownerName,
          business_type: bizType,
          mobile,
          start_date: startDate,
          opening_cash: cashP,
          opening_bank: bankP,
          opening_loans: loansP,
          customer_openings: customers
            .filter((c) => c.name.trim())
            .map((c) => ({ name: c.name.trim(), opening_balance: parseRupeesToPaise(c.amount) ?? 0 })),
          supplier_openings: suppliers
            .filter((s) => s.name.trim())
            .map((s) => ({ name: s.name.trim(), opening_balance: parseRupeesToPaise(s.amount) ?? 0 })),
        }),
      });
      onSuccess(session);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Onboarding failed");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-50 px-4 py-10 dark:bg-slate-950">
      <div className="w-full max-w-lg rounded-2xl border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-900 sm:p-8">
        <div className="mb-6">
          <div className="flex items-center justify-between">
            <span className="inline-block rounded-full bg-brand-50 px-3 py-1 text-xs font-semibold text-brand-700 dark:bg-emerald-950/60 dark:text-emerald-300">
              Business Saathi
            </span>
            <ThemeToggle />
          </div>
          <h1 className="mt-2 text-2xl font-bold text-slate-900 dark:text-slate-100">
            Kirana Bookkeeping
          </h1>
          <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
            Double-entry accounting, daily cash/UPI reconciliation, and Telegram + Web sync.
          </p>
        </div>

        <div className="mb-6 flex rounded-lg bg-slate-100 p-1 text-sm font-medium dark:bg-slate-800">
          <button
            type="button"
            onClick={() => {
              setTab("login");
              setForgotMode(null);
              setError(null);
              setNotice(null);
            }}
            className={`flex-1 rounded-md py-2 transition ${
              tab === "login"
                ? "bg-white text-slate-900 shadow-sm dark:bg-slate-700 dark:text-white"
                : "text-slate-600 dark:text-slate-300"
            }`}
          >
            Sign In
          </button>
          <button
            type="button"
            onClick={() => {
              setTab("onboard");
              setForgotMode(null);
              setError(null);
              setNotice(null);
            }}
            className={`flex-1 rounded-md py-2 transition ${
              tab === "onboard"
                ? "bg-white text-slate-900 shadow-sm dark:bg-slate-700 dark:text-white"
                : "text-slate-600 dark:text-slate-300"
            }`}
          >
            New Shop Onboarding
          </button>
        </div>

        {error && (
          <div className="mb-4 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700 dark:border-red-800 dark:bg-red-950/50 dark:text-red-300">
            {error}
          </div>
        )}
        {notice && (
          <div className="mb-4 rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-sm text-emerald-800 dark:border-emerald-800 dark:bg-emerald-950/50 dark:text-emerald-200">
            {notice}
          </div>
        )}

        {tab === "login" ? (
          forgotMode === "request" ? (
            <form onSubmit={handleForgotRequest} className="space-y-4">
              <div>
                <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
                  Reset Password
                </h2>
                <p className="mt-1 text-xs text-slate-600 dark:text-slate-400">
                  Enter your account email and registered shop mobile number. If Telegram is linked,
                  we will send a 6-digit code there.
                </p>
              </div>
              <div>
                <label className="block text-sm font-medium text-slate-700 dark:text-slate-300">
                  Email
                </label>
                <input
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="owner@yourshop.in"
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-brand-500 focus:outline-none"
                />
              </div>
              <div>
                <label className="block text-sm font-medium text-slate-700 dark:text-slate-300">
                  Registered Mobile
                </label>
                <input
                  type="tel"
                  required
                  value={resetMobile}
                  onChange={(e) => setResetMobile(e.target.value)}
                  placeholder="9876543210"
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-brand-500 focus:outline-none"
                />
              </div>
              <div className="flex gap-2">
                <button
                  type="button"
                  onClick={() => {
                    setForgotMode(null);
                    setError(null);
                    setNotice(null);
                  }}
                  className="flex-1 rounded-lg border border-slate-300 px-4 py-2.5 text-sm font-medium text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:text-slate-200 dark:hover:bg-slate-800"
                >
                  Back to Sign In
                </button>
                <button
                  type="submit"
                  disabled={loading}
                  className="flex-1 rounded-lg bg-brand-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-brand-700 disabled:opacity-50"
                >
                  {loading ? "Verifying..." : "Send Reset Code"}
                </button>
              </div>
            </form>
          ) : forgotMode === "reset" ? (
            <form onSubmit={handleResetPassword} className="space-y-4">
              {devResetCode && (
                <div className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-center text-xs text-slate-600 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-300">
                  One-time verified reset code:{" "}
                  <span className="font-mono text-sm font-bold tracking-widest text-slate-900 dark:text-slate-100">
                    {devResetCode}
                  </span>
                </div>
              )}
              <div>
                <label className="block text-sm font-medium text-slate-700 dark:text-slate-300">
                  6-Digit Reset Code
                </label>
                <input
                  required
                  value={resetCode}
                  onChange={(e) => setResetCode(e.target.value)}
                  placeholder="123456"
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 font-mono text-sm tracking-widest focus:border-brand-500 focus:outline-none"
                />
              </div>
              <div>
                <label className="block text-sm font-medium text-slate-700 dark:text-slate-300">
                  New Password (min 6 chars)
                </label>
                <input
                  type="password"
                  required
                  minLength={6}
                  value={newPassword}
                  onChange={(e) => setNewPassword(e.target.value)}
                  placeholder="••••••••"
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-brand-500 focus:outline-none"
                />
              </div>
              <div>
                <label className="block text-sm font-medium text-slate-700 dark:text-slate-300">
                  Confirm New Password
                </label>
                <input
                  type="password"
                  required
                  minLength={6}
                  value={confirmPassword}
                  onChange={(e) => setConfirmPassword(e.target.value)}
                  placeholder="••••••••"
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-brand-500 focus:outline-none"
                />
              </div>
              <div className="flex gap-2">
                <button
                  type="button"
                  onClick={() => {
                    setForgotMode(null);
                    setDevResetCode(null);
                    setError(null);
                    setNotice(null);
                  }}
                  className="flex-1 rounded-lg border border-slate-300 px-4 py-2.5 text-sm font-medium text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:text-slate-200 dark:hover:bg-slate-800"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={loading}
                  className="flex-1 rounded-lg bg-brand-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-brand-700 disabled:opacity-50"
                >
                  {loading ? "Resetting..." : "Reset Password"}
                </button>
              </div>
            </form>
          ) : (
            <form onSubmit={handleLogin} className="space-y-4">
              <div>
                <label className="block text-sm font-medium text-slate-700 dark:text-slate-300">
                  Email
                </label>
                <input
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="owner@yourshop.in"
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-brand-500 focus:outline-none"
                />
              </div>
              <div>
                <div className="flex items-center justify-between">
                  <label className="block text-sm font-medium text-slate-700 dark:text-slate-300">
                    Password
                  </label>
                  <button
                    type="button"
                    onClick={() => {
                      setForgotMode("request");
                      setError(null);
                      setNotice(null);
                    }}
                    className="text-xs font-medium text-brand-700 hover:underline dark:text-emerald-400"
                  >
                    Forgot password?
                  </button>
                </div>
                <input
                  type="password"
                  required
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="••••••••"
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-brand-500 focus:outline-none"
                />
              </div>

              <button
                type="submit"
                disabled={loading}
                className="w-full rounded-lg bg-brand-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-brand-700 disabled:opacity-50"
              >
                {loading ? "Signing in..." : "Sign In"}
              </button>
            </form>
          )
        ) : (
          <form onSubmit={handleOnboardSubmit} className="space-y-4">
            <div className="flex items-center justify-between text-xs font-medium text-slate-500 dark:text-slate-400">
              <span className={step === 1 ? "text-brand-700 dark:text-emerald-400 font-semibold" : ""}>
                1. Shop & Login
              </span>
              <span className={step === 2 ? "text-brand-700 dark:text-emerald-400 font-semibold" : ""}>
                2. Opening Balances
              </span>
              <span className={step === 3 ? "text-brand-700 dark:text-emerald-400 font-semibold" : ""}>
                3. Review Capital
              </span>
            </div>

            {step === 1 && (
              <div className="space-y-3">
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <div>
                    <label className="block text-xs font-medium text-slate-700">Shop Name</label>
                    <input
                      required
                      value={bizName}
                      onChange={(e) => setBizName(e.target.value)}
                      placeholder="Laxmi Kirana Store"
                      className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-medium text-slate-700">Owner Name</label>
                    <input
                      required
                      value={ownerName}
                      onChange={(e) => setOwnerName(e.target.value)}
                      placeholder="Raghav Sharma"
                      className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                    />
                  </div>
                </div>
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                  <div>
                    <label className="block text-xs font-medium text-slate-700">Type</label>
                    <select
                      value={bizType}
                      onChange={(e) => setBizType(e.target.value)}
                      className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                    >
                      <option value="Kirana">Kirana</option>
                      <option value="Retail">Retail</option>
                      <option value="Other">Other</option>
                    </select>
                  </div>
                  <div>
                    <label className="block text-xs font-medium text-slate-700">Mobile</label>
                    <input
                      required
                      value={mobile}
                      onChange={(e) => setMobile(e.target.value)}
                      placeholder="9876543210"
                      className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-medium text-slate-700">Start Date</label>
                    <input
                      type="date"
                      required
                      value={startDate}
                      onChange={(e) => setStartDate(e.target.value)}
                      className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                    />
                  </div>
                </div>
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <div>
                    <label className="block text-xs font-medium text-slate-700">Email</label>
                    <input
                      type="email"
                      required
                      value={email}
                      onChange={(e) => setEmail(e.target.value)}
                      className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-medium text-slate-700">Password (min 6)</label>
                    <input
                      type="password"
                      required
                      minLength={6}
                      value={password}
                      onChange={(e) => setPassword(e.target.value)}
                      className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                    />
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => setStep(2)}
                  className="w-full rounded-lg bg-brand-600 py-2.5 text-sm font-semibold text-white hover:bg-brand-700"
                >
                  Next: Opening Balances
                </button>
              </div>
            )}

            {step === 2 && (
              <div className="space-y-3">
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                  <div>
                    <label className="block text-xs font-medium text-slate-700">Opening Cash (₹)</label>
                    <input
                      required
                      value={openingCash}
                      onChange={(e) => setOpeningCash(e.target.value)}
                      className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-medium text-slate-700">Opening Bank/UPI (₹)</label>
                    <input
                      required
                      value={openingBank}
                      onChange={(e) => setOpeningBank(e.target.value)}
                      className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-medium text-slate-700">Existing Loans (₹)</label>
                    <input
                      value={openingLoans}
                      onChange={(e) => setOpeningLoans(e.target.value)}
                      className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                    />
                  </div>
                </div>

                <div>
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-medium text-slate-700">Customer Opening Receivables</span>
                    <button
                      type="button"
                      onClick={() => setCustomers([...customers, { name: "", amount: "0" }])}
                      className="text-xs font-semibold text-brand-600 hover:underline"
                    >
                      + Add Customer
                    </button>
                  </div>
                  {customers.map((c, idx) => (
                    <div key={idx} className="mt-1.5 flex gap-2">
                      <input
                        placeholder="Customer name"
                        value={c.name}
                        onChange={(e) => {
                          const next = [...customers];
                          next[idx].name = e.target.value;
                          setCustomers(next);
                        }}
                        className="flex-1 rounded-lg border border-slate-300 px-2.5 py-1.5 text-sm"
                      />
                      <input
                        placeholder="₹ Amount"
                        value={c.amount}
                        onChange={(e) => {
                          const next = [...customers];
                          next[idx].amount = e.target.value;
                          setCustomers(next);
                        }}
                        className="w-28 rounded-lg border border-slate-300 px-2.5 py-1.5 text-sm"
                      />
                    </div>
                  ))}
                </div>

                <div>
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-medium text-slate-700">Supplier Opening Payables</span>
                    <button
                      type="button"
                      onClick={() => setSuppliers([...suppliers, { name: "", amount: "0" }])}
                      className="text-xs font-semibold text-brand-600 hover:underline"
                    >
                      + Add Supplier
                    </button>
                  </div>
                  {suppliers.map((s, idx) => (
                    <div key={idx} className="mt-1.5 flex gap-2">
                      <input
                        placeholder="Supplier name"
                        value={s.name}
                        onChange={(e) => {
                          const next = [...suppliers];
                          next[idx].name = e.target.value;
                          setSuppliers(next);
                        }}
                        className="flex-1 rounded-lg border border-slate-300 px-2.5 py-1.5 text-sm"
                      />
                      <input
                        placeholder="₹ Amount"
                        value={s.amount}
                        onChange={(e) => {
                          const next = [...suppliers];
                          next[idx].amount = e.target.value;
                          setSuppliers(next);
                        }}
                        className="w-28 rounded-lg border border-slate-300 px-2.5 py-1.5 text-sm"
                      />
                    </div>
                  ))}
                </div>

                <div className="flex gap-2">
                  <button
                    type="button"
                    onClick={() => setStep(1)}
                    className="flex-1 rounded-lg border border-slate-300 py-2 text-sm font-medium text-slate-700"
                  >
                    Back
                  </button>
                  <button
                    type="button"
                    onClick={() => setStep(3)}
                    className="flex-1 rounded-lg bg-brand-600 py-2 text-sm font-semibold text-white"
                  >
                    Next: Review
                  </button>
                </div>
              </div>
            )}

            {step === 3 && (
              <div className="space-y-3">
                <div className="rounded-xl border border-slate-200 bg-slate-50 p-4 text-sm space-y-1.5 dark:border-slate-700 dark:bg-slate-800">
                  <div className="flex justify-between">
                    <span className="text-slate-600 dark:text-slate-300">Cash + Bank/UPI</span>
                    <span className="font-medium">{formatPaise(cashP + bankP)}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-slate-600 dark:text-slate-300">Customer Receivables</span>
                    <span className="font-medium">{formatPaise(custTotalP)}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-slate-600 dark:text-slate-300">Less: Supplier Payables</span>
                    <span className="font-medium text-red-600 dark:text-rose-400">
                      -{formatPaise(supTotalP)}
                    </span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-slate-600 dark:text-slate-300">Less: Existing Loans</span>
                    <span className="font-medium text-red-600 dark:text-rose-400">
                      -{formatPaise(loansP)}
                    </span>
                  </div>
                  <div className="border-t border-slate-200 pt-2 flex justify-between font-semibold text-slate-900 dark:border-slate-700 dark:text-slate-100">
                    <span>
                      Opening Capital {openingCapitalP < 0 ? "(Net Deficit)" : "(Balancing Equity)"}
                    </span>
                    <span>{formatPaise(openingCapitalP)}</span>
                  </div>
                </div>
                <p className="text-xs text-slate-500 dark:text-slate-400">
                  Opening balances post only after confirmation and reconcile subsidiary ledgers to
                  control accounts.
                </p>
                <div className="flex gap-2">
                  <button
                    type="button"
                    onClick={() => setStep(2)}
                    className="flex-1 rounded-lg border border-slate-300 py-2 text-sm font-medium text-slate-700 dark:border-slate-700 dark:text-slate-200"
                  >
                    Back
                  </button>
                  <button
                    type="submit"
                    disabled={loading}
                    className="flex-1 rounded-lg bg-brand-600 py-2 text-sm font-semibold text-white hover:bg-brand-700 disabled:opacity-50"
                  >
                    {loading ? "Creating Shop..." : "Confirm & Launch"}
                  </button>
                </div>
              </div>
            )}
          </form>
        )}
      </div>
    </div>
  );
}
