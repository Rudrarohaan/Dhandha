"use client";

import { useState } from "react";
import { formatPaise } from "@/lib/money";

export interface SalesPoint {
  date: string;
  net_sales: number;
  cash_sales: number;
  bank_sales: number;
  credit_sales: number;
  status: string;
}

export interface PieSlice {
  label: string;
  value: number;
  color: string;
}

export function SalesTrendChart({ points }: { points: SalesPoint[] }) {
  const [hoverIdx, setHoverIdx] = useState<number | null>(null);

  if (points.length === 0) {
    return (
      <p className="mt-4 text-xs text-slate-500 dark:text-slate-400">
        No closed sales days in the selected range yet.
      </p>
    );
  }

  const width = 560;
  const height = 220;
  const padL = 56;
  const padR = 16;
  const padT = 18;
  const padB = 34;
  const plotW = width - padL - padR;
  const plotH = height - padT - padB;

  const maxVal = Math.max(
    100,
    ...points.map((p) =>
      Math.max(0, p.cash_sales) + Math.max(0, p.bank_sales) + Math.max(0, p.credit_sales)
    ),
    ...points.map((p) => Math.max(0, p.net_sales))
  );

  const stepW = plotW / points.length;
  const barW = Math.min(44, Math.max(12, stepW * 0.52));

  const yFor = (val: number) => padT + plotH - (Math.max(0, val) / maxVal) * plotH;

  const linePath =
    points.length > 1
      ? points
          .map((p, idx) => {
            const x = padL + idx * stepW + stepW / 2;
            const y = yFor(p.net_sales);
            return `${idx === 0 ? "M" : "L"}${x.toFixed(1)},${y.toFixed(1)}`;
          })
          .join(" ")
      : "";

  const activePoint = hoverIdx !== null ? points[hoverIdx] : points[points.length - 1];

  return (
    <div className="mt-3 space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
        <div className="flex flex-wrap items-center gap-3 text-slate-600 dark:text-slate-300">
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-sm bg-emerald-500" /> Cash
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-sm bg-sky-500" /> Bank/UPI
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-sm bg-amber-500" /> Credit
          </span>
        </div>
        {activePoint && (
          <div className="text-[11px] font-medium text-slate-700 dark:text-slate-300">
            <span className="font-semibold">{activePoint.date}:</span>{" "}
            <span className="text-emerald-600 dark:text-emerald-400">
              {formatPaise(activePoint.net_sales)}
            </span>
          </div>
        )}
      </div>

      <svg
        viewBox={`0 0 ${width} ${height}`}
        className="w-full h-52 overflow-visible"
        role="img"
        aria-label="Sales Trend Graph"
      >
        {[0, 0.25, 0.5, 0.75, 1].map((t) => {
          const val = Math.round(maxVal * t);
          const y = yFor(val);
          return (
            <g key={t}>
              <line
                x1={padL}
                x2={width - padR}
                y1={y}
                y2={y}
                className="stroke-slate-200 dark:stroke-slate-800"
                strokeDasharray={t === 0 ? undefined : "3 3"}
              />
              <text
                x={padL - 8}
                y={y + 3}
                textAnchor="end"
                className="fill-slate-400 text-[10px]"
              >
                {formatPaise(val)}
              </text>
            </g>
          );
        })}

        {points.map((p, idx) => {
          const cx = padL + idx * stepW + stepW / 2;
          const x = cx - barW / 2;
          const cashH = (Math.max(0, p.cash_sales) / maxVal) * plotH;
          const bankH = (Math.max(0, p.bank_sales) / maxVal) * plotH;
          const credH = (Math.max(0, p.credit_sales) / maxVal) * plotH;

          const baseY = padT + plotH;
          const cashY = baseY - cashH;
          const bankY = cashY - bankH;
          const credY = bankY - credH;
          const isActive = hoverIdx === idx;

          const showLabel =
            points.length <= 7 || idx === 0 || idx === points.length - 1 || idx % 3 === 0;

          return (
            <g
              key={p.date}
              onMouseEnter={() => setHoverIdx(idx)}
              onMouseLeave={() => setHoverIdx(null)}
              className="cursor-pointer"
            >
              {isActive && (
                <rect
                  x={x - 4}
                  y={padT}
                  width={barW + 8}
                  height={plotH}
                  rx={6}
                  className="fill-slate-100 dark:fill-slate-800/70"
                />
              )}
              {cashH > 0 && (
                <rect x={x} y={cashY} width={barW} height={cashH} rx={2} fill="#10b981" />
              )}
              {bankH > 0 && (
                <rect x={x} y={bankY} width={barW} height={bankH} rx={2} fill="#0ea5e9" />
              )}
              {credH > 0 && (
                <rect x={x} y={credY} width={barW} height={credH} rx={2} fill="#f59e0b" />
              )}
              {showLabel && (
                <text
                  x={cx}
                  y={height - 10}
                  textAnchor="middle"
                  className="fill-slate-500 dark:fill-slate-400 text-[10px]"
                >
                  {p.date.slice(5)}
                </text>
              )}
            </g>
          );
        })}

        {linePath && (
          <>
            <path
              d={linePath}
              fill="none"
              stroke="#0f766e"
              strokeWidth={2}
              strokeLinecap="round"
            />
            {points.map((p, idx) => {
              const cx = padL + idx * stepW + stepW / 2;
              const cy = yFor(p.net_sales);
              return (
                <circle
                  key={`dot-${p.date}`}
                  cx={cx}
                  cy={cy}
                  r={hoverIdx === idx ? 4.5 : 3}
                  fill="#0f766e"
                  stroke="#ffffff"
                  strokeWidth={1.5}
                />
              );
            })}
          </>
        )}
      </svg>
    </div>
  );
}

export function DonutPieChart({
  slices,
  centerLabel,
  emptyText,
}: {
  slices: PieSlice[];
  centerLabel: string;
  emptyText: string;
}) {
  const [hoverIdx, setHoverIdx] = useState<number | null>(null);
  const positiveSlices = slices.filter((s) => s.value > 0);
  const total = positiveSlices.reduce((acc, s) => acc + s.value, 0);

  if (total <= 0) {
    return (
      <div className="mt-4 flex items-center gap-4">
        <svg viewBox="0 0 120 120" className="h-28 w-28 shrink-0">
          <circle
            cx="60"
            cy="60"
            r="44"
            fill="none"
            strokeWidth="16"
            className="stroke-slate-100 dark:stroke-slate-800"
          />
          <text
            x="60"
            y="64"
            textAnchor="middle"
            className="fill-slate-400 text-[11px] font-semibold"
          >
            ₹0
          </text>
        </svg>
        <p className="text-xs text-slate-500 dark:text-slate-400">{emptyText}</p>
      </div>
    );
  }

  const r = 56;
  const circumference = 2 * Math.PI * r;
  let cumulative = 0;

  return (
    <div className="mt-4 flex flex-col items-center gap-5 sm:flex-row sm:items-center">
      <div className="relative h-40 w-40 shrink-0">
        <svg viewBox="0 0 160 160" className="h-full w-full -rotate-90" role="img" aria-label={centerLabel}>
          {positiveSlices.map((s, idx) => {
            const len = (s.value / total) * circumference;
            const dashArray = `${len} ${circumference - len}`;
            const dashOffset = -cumulative;
            cumulative += len;
            const isHovered = hoverIdx === idx;
            return (
              <circle
                key={s.label}
                cx="80"
                cy="80"
                r={r}
                fill="none"
                stroke={s.color}
                strokeWidth={isHovered ? 26 : 22}
                strokeDasharray={dashArray}
                strokeDashoffset={dashOffset}
                onMouseEnter={() => setHoverIdx(idx)}
                onMouseLeave={() => setHoverIdx(null)}
                className="cursor-pointer transition-all duration-150"
              />
            );
          })}
        </svg>
        <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center text-center">
          <span className="text-[10px] font-medium uppercase tracking-wide text-slate-500 dark:text-slate-400">
            {hoverIdx !== null ? positiveSlices[hoverIdx].label : centerLabel}
          </span>
          <span className="mt-0.5 text-sm font-bold text-slate-900 dark:text-slate-100">
            {formatPaise(hoverIdx !== null ? positiveSlices[hoverIdx].value : total)}
          </span>
        </div>
      </div>

      <div className="w-full flex-1 space-y-2">
        {positiveSlices.map((s, idx) => {
          const pct = Math.round((s.value / total) * 100);
          return (
            <div
              key={s.label}
              onMouseEnter={() => setHoverIdx(idx)}
              onMouseLeave={() => setHoverIdx(null)}
              className="flex items-center justify-between rounded-lg px-2 py-1 text-xs hover:bg-slate-50 dark:hover:bg-slate-800/60"
            >
              <div className="flex items-center gap-2 min-w-0">
                <span
                  className="h-2.5 w-2.5 shrink-0 rounded-full"
                  style={{ backgroundColor: s.color }}
                />
                <span className="truncate text-slate-700 dark:text-slate-300">{s.label}</span>
              </div>
              <div className="ml-3 shrink-0 font-semibold text-slate-900 dark:text-slate-100">
                {formatPaise(s.value)}{" "}
                <span className="font-normal text-slate-400">({pct}%)</span>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
