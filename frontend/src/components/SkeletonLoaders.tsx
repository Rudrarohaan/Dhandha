"use client";

import { NavSection } from "@/lib/types";

function SkeletonBox({ className }: { className: string }) {
  return (
    <div
      className={`animate-pulse rounded-md bg-slate-200 dark:bg-slate-800 ${className}`}
    />
  );
}

function SummaryRowSkeleton({ count = 4 }: { count?: number }) {
  const cols =
    count === 3
      ? "sm:grid-cols-3"
      : count === 2
        ? "sm:grid-cols-2"
        : "sm:grid-cols-2 lg:grid-cols-4";
  return (
    <div className={`grid grid-cols-1 gap-4 ${cols}`}>
      {Array.from({ length: count }).map((_, idx) => (
        <div
          key={idx}
          className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900"
        >
          <SkeletonBox className="h-3 w-24" />
          <SkeletonBox className="mt-3 h-7 w-32" />
          <SkeletonBox className="mt-2 h-3 w-20" />
        </div>
      ))}
    </div>
  );
}

function TableSkeleton({ rows = 6, cols = 5 }: { rows?: number; cols?: number }) {
  return (
    <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm dark:border-slate-800 dark:bg-slate-900">
      <div className="border-b border-slate-200 bg-slate-50 px-4 py-3 dark:border-slate-800 dark:bg-slate-800/60">
        <div className="grid gap-4" style={{ gridTemplateColumns: `repeat(${cols}, minmax(0, 1fr))` }}>
          {Array.from({ length: cols }).map((_, idx) => (
            <SkeletonBox key={idx} className="h-3 w-20" />
          ))}
        </div>
      </div>
      <div className="divide-y divide-slate-100 dark:divide-slate-800">
        {Array.from({ length: rows }).map((_, rowIdx) => (
          <div
            key={rowIdx}
            className="grid gap-4 px-4 py-3.5"
            style={{ gridTemplateColumns: `repeat(${cols}, minmax(0, 1fr))` }}
          >
            {Array.from({ length: cols }).map((__, colIdx) => (
              <SkeletonBox
                key={colIdx}
                className={`h-4 ${colIdx === 0 ? "w-24" : colIdx === cols - 1 ? "w-16" : "w-28"}`}
              />
            ))}
          </div>
        ))}
      </div>
    </div>
  );
}

export function DashboardTabSkeleton({ nav }: { nav: NavSection }) {
  if (nav === "overview") {
    return (
      <div className="space-y-6" aria-busy="true" aria-label="Loading overview">
        <SummaryRowSkeleton count={4} />
        <SummaryRowSkeleton count={4} />
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900">
          <SkeletonBox className="h-4 w-28" />
          <div className="mt-3 flex flex-wrap gap-2">
            {Array.from({ length: 5 }).map((_, idx) => (
              <SkeletonBox key={idx} className="h-8 w-28 rounded-lg" />
            ))}
          </div>
        </div>
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
            <div className="flex items-center justify-between">
              <SkeletonBox className="h-4 w-36" />
              <SkeletonBox className="h-7 w-40 rounded-lg" />
            </div>
            <div className="mt-6 flex h-44 items-end gap-3">
              {[45, 70, 55, 85, 65, 90, 50].map((pct, i) => (
                <div
                  key={i}
                  className="flex-1 animate-pulse rounded-t-md bg-slate-200 dark:bg-slate-800"
                  style={{ height: `${pct}%` }}
                />
              ))}
            </div>
          </div>
          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
            <div className="flex items-center justify-between">
              <SkeletonBox className="h-4 w-36" />
              <SkeletonBox className="h-7 w-36 rounded-lg" />
            </div>
            <div className="mt-6 flex flex-col items-center gap-6 sm:flex-row">
              <div className="h-36 w-36 shrink-0 animate-pulse rounded-full border-[18px] border-slate-200 dark:border-slate-800" />
              <div className="w-full space-y-2.5">
                {Array.from({ length: 4 }).map((_, idx) => (
                  <SkeletonBox key={idx} className="h-4 w-full" />
                ))}
              </div>
            </div>
          </div>
        </div>
      </div>
    );
  }

  if (nav === "customer-credit" || nav === "supplier-credit") {
    return (
      <div className="space-y-4" aria-busy="true" aria-label="Loading credit book">
        <div className="flex items-center justify-between">
          <div className="space-y-1.5">
            <SkeletonBox className="h-6 w-48" />
            <SkeletonBox className="h-3 w-36" />
          </div>
          <SkeletonBox className="h-9 w-28 rounded-lg" />
        </div>
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {Array.from({ length: 6 }).map((_, idx) => (
            <div
              key={idx}
              className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900"
            >
              <div className="flex items-start justify-between gap-2">
                <div className="space-y-2">
                  <SkeletonBox className="h-4 w-32" />
                  <SkeletonBox className="h-3 w-24" />
                </div>
                <SkeletonBox className="h-5 w-20" />
              </div>
              <div className="mt-4 flex gap-2 border-t border-slate-100 pt-3 dark:border-slate-800">
                <SkeletonBox className="h-7 w-16 rounded-md" />
                <SkeletonBox className="h-7 w-24 rounded-md" />
              </div>
            </div>
          ))}
        </div>
        <TableSkeleton rows={5} cols={4} />
      </div>
    );
  }

  if (nav === "settings") {
    return (
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2" aria-busy="true" aria-label="Loading settings">
        {[1, 2].map((card) => (
          <div
            key={card}
            className="space-y-4 rounded-xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900"
          >
            <SkeletonBox className="h-5 w-36" />
            <SkeletonBox className="h-9 w-full rounded-lg" />
            <SkeletonBox className="h-9 w-full rounded-lg" />
            <SkeletonBox className="h-9 w-36 rounded-lg" />
          </div>
        ))}
        <div className="space-y-4 rounded-xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900 lg:col-span-2">
          <SkeletonBox className="h-5 w-40" />
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <SkeletonBox className="h-9 w-full rounded-lg" />
            <SkeletonBox className="h-9 w-full rounded-lg" />
            <SkeletonBox className="h-9 w-full rounded-lg" />
          </div>
          <SkeletonBox className="h-9 w-36 rounded-lg" />
        </div>
      </div>
    );
  }

  if (nav === "reports") {
    return (
      <div className="space-y-6" aria-busy="true" aria-label="Loading reports">
        <SummaryRowSkeleton count={3} />
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
          <SkeletonBox className="h-4 w-44" />
          <SkeletonBox className="mt-4 h-44 w-full rounded-lg" />
        </div>
        <TableSkeleton rows={6} cols={5} />
      </div>
    );
  }

  // Transactions & remaining Seven Books views
  return (
    <div className="space-y-4" aria-busy="true" aria-label="Loading book">
      <div className="flex items-center justify-between">
        <div className="space-y-1.5">
          <SkeletonBox className="h-6 w-44" />
          <SkeletonBox className="h-3 w-64" />
        </div>
        <SkeletonBox className="h-9 w-28 rounded-lg" />
      </div>
      {nav !== "transactions" && <SummaryRowSkeleton count={nav === "cash-bank" || nav === "sales" || nav === "capital-other" ? 4 : 2} />}
      <TableSkeleton rows={7} cols={5} />
    </div>
  );
}
