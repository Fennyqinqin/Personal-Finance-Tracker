import { Fragment, useState } from "react";
import { Link } from "react-router-dom";
import {
  Area, AreaChart, Bar, BarChart, CartesianGrid, Legend,
  ResponsiveContainer, Tooltip, XAxis, YAxis,
} from "recharts";
import { Badge, Card, CollapsibleCard, ErrorBox, PageHeader, PeriodPicker, ProgressBar, Spinner, StatCard } from "../components/ui.jsx";
import { api } from "../lib/api";
import { PALETTE, colorOf, compact, fmtDate, idr, money, monthRange, pct, shortMonth } from "../lib/format";
import { useFetch } from "../lib/hooks";
import { GoalProgress } from "./Goals.jsx";

const FragmentRows = Fragment;
const GROUP_LABEL = { need: "Needs", want: "Wants", saving: "Saving", untagged: "Untagged" };
const GROUP_COLOR = { need: "#6366f1", want: "#f97316", saving: "#22c55e", untagged: "#94a3b8" };

const ARC = (cx, cy, r, a0, a1) => {
  // point helper: angle in radians, 0 = top, clockwise
  const pt = (a) => [cx + r * Math.sin(a), cy - r * Math.cos(a)];
  return [pt(a0), pt(a1)];
};

/* one ring segment from angle a0 to a1 (radians, 0 = top, clockwise) */
function ringPath(cx, cy, R, r, a0, a1) {
  const full = a1 - a0 >= Math.PI * 2 - 1e-6;
  if (full) a1 = a0 + Math.PI * 2 - 1e-4;
  const [o0, o1] = ARC(cx, cy, R, a0, a1);
  const [i0, i1] = ARC(cx, cy, r, a0, a1);
  const large = a1 - a0 > Math.PI ? 1 : 0;
  return `M${o0} A${R},${R} 0 ${large} 1 ${o1} L${i1} A${r},${r} 0 ${large} 0 ${i0} Z`;
}

/** Donut with the total in the middle; every slice is labelled outside with a tidy leader line. */
function Donut({ data, totalLabel = "Total" }) {
  if (!data.length) return <div className="py-16 text-center text-sm text-slate-400">No data yet</div>;
  const total = data.reduce((t, d) => t + Number(d.value || 0), 0);
  if (total <= 0) return <div className="py-16 text-center text-sm text-slate-400">No data yet</div>;
  // tiny slices would overlap their labels: join the ones under 3% into "Other"
  const small = data.filter((d) => d.value / total < 0.03);
  if (small.length >= 2) {
    data = [...data.filter((d) => !small.includes(d)), { name: "Other", value: small.reduce((t, d) => t + Number(d.value), 0), color: "#94a3b8" }];
  }

  const W = 380, H = 290, cx = W / 2, cy = H / 2, R = 82, r = 56, GAP = 28;
  let angle = 0;
  const slices = data.map((d, i) => {
    const frac = Number(d.value) / total;
    const a0 = angle, a1 = angle + frac * Math.PI * 2;
    angle = a1;
    const mid = (a0 + a1) / 2;
    return {
      ...d, frac, a0, a1, mid, color: d.color || PALETTE[i % PALETTE.length],
      right: Math.sin(mid) >= 0,
      edge: [cx + (R + 2) * Math.sin(mid), cy - (R + 2) * Math.cos(mid)],
      elbow: [cx + (R + 14) * Math.sin(mid), cy - (R + 14) * Math.cos(mid)],
      ly: cy - (R + 14) * Math.cos(mid),
    };
  });
  // push labels apart on each side so two lines of text never overlap
  for (const right of [true, false]) {
    const side = slices.filter((s) => s.right === right).sort((a, b) => a.ly - b.ly);
    for (let k = 0; k < side.length; k++) {
      side[k].ly = Math.max(side[k].ly, k === 0 ? 16 : side[k - 1].ly + GAP);
    }
    for (let k = side.length - 1; k >= 0; k--) {
      side[k].ly = Math.min(side[k].ly, k === side.length - 1 ? H - 16 : side[k + 1].ly - GAP);
    }
  }

  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img">
      {slices.map((s) => (
        <path key={s.name} d={ringPath(cx, cy, R, r, s.a0, s.a1)} fill={s.color} stroke="#fff" strokeWidth="1.5">
          <title>{`${s.name}: ${idr(s.value)} (${(s.frac * 100).toFixed(1)}%)`}</title>
        </path>
      ))}
      {slices.map((s) => {
        const lx = s.right ? cx + R + 34 : cx - R - 34;
        const text = s.name.length > 16 ? `${s.name.slice(0, 15)}…` : s.name;
        const pctText = `(${(s.frac * 100).toFixed(s.frac < 0.1 ? 1 : 0)}%)`;
        return (
          <g key={`l-${s.name}`}>
            <polyline
              points={`${s.edge} ${s.elbow[0]},${s.ly} ${lx + (s.right ? -4 : 4)},${s.ly}`}
              fill="none" stroke="#94a3b8" strokeWidth="1" strokeLinejoin="round"
            />
            <circle cx={s.edge[0]} cy={s.edge[1]} r="1.8" fill="#64748b" />
            <text x={lx} y={s.ly - 2} textAnchor={s.right ? "start" : "end"} fontSize="11" fill="#334155">{text}</text>
            <text x={lx} y={s.ly + 11} textAnchor={s.right ? "start" : "end"} fontSize="11" fill="#64748b">{pctText}</text>
          </g>
        );
      })}
      <text x={cx} y={cy - 4} textAnchor="middle" fontSize="12" fontWeight="600" fill="#334155">{totalLabel}:</text>
      <text x={cx} y={cy + 14} textAnchor="middle" fontSize="15" fontWeight="700" fill="#0f172a">{compact(total)}</text>
    </svg>
  );
}

/** Expenses of the period per main category; press + to see its subcategories. */
function CategoryBreakdown({ data }) {
  const [open, setOpen] = useState(() => new Set());
  const toggle = (id) => setOpen((prev) => {
    const next = new Set(prev);
    if (next.has(id)) next.delete(id); else next.add(id);
    return next;
  });
  const allOpen = data.items.length > 0 && open.size === data.items.filter((c) => c.children.length > 0).length;
  const toggleAll = () => setOpen(allOpen ? new Set() : new Set(data.items.filter((c) => c.children.length > 0).map((c) => c.category_id)));

  return (
    <CollapsibleCard
      storageKey="dash-categories"
      className="mt-4"
      title="Expenses by category"
      subtitle="Main categories with their subcategories for the selected period"
      actions={data.items.some((c) => c.children.length > 0) && (
        <button type="button" onClick={toggleAll} className="text-xs text-indigo-600 hover:underline">{allOpen ? "Collapse all" : "Expand all"}</button>
      )}
    >
      {data.items.length === 0 ? (
        <p className="p-4 text-sm text-slate-400">No expenses in this period.</p>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[420px] text-sm">
            <thead className="border-b border-slate-200 bg-slate-50 text-left text-xs uppercase text-slate-500">
              <tr>
                <th className="px-4 py-2">Category</th>
                <th className="px-2 py-2 text-right">Amount</th>
                <th className="px-4 py-2 text-right">Share</th>
              </tr>
            </thead>
            <tbody>
              {data.items.map((c, i) => {
                const expanded = open.has(c.category_id);
                const hasKids = c.children.length > 0;
                return (
                  <FragmentRows key={c.category_id}>
                    <tr className="border-b border-slate-100">
                      <td className="px-4 py-2">
                        <div className="flex items-center gap-2">
                          {hasKids ? (
                            <button type="button" onClick={() => toggle(c.category_id)} aria-expanded={expanded} aria-label={expanded ? "Hide subcategories" : "Show subcategories"}
                              className="flex h-5 w-5 shrink-0 items-center justify-center rounded border border-slate-300 text-xs leading-none text-slate-600 hover:bg-slate-50">
                              {expanded ? "−" : "+"}
                            </button>
                          ) : <span className="w-5 shrink-0" />}
                          <span className="h-2.5 w-2.5 shrink-0 rounded-full" style={{ background: colorOf(c, i) }} />
                          <span className="font-medium">{c.name}</span>
                        </div>
                      </td>
                      <td className="tabular px-2 py-2 text-right font-semibold">{idr(c.total)}</td>
                      <td className="px-4 py-2">
                        <div className="flex items-center justify-end gap-2">
                          <div className="hidden h-1.5 w-20 overflow-hidden rounded-full bg-slate-100 sm:block">
                            <div className="h-full rounded-full" style={{ width: `${Math.min(100, Number(c.percent))}%`, background: colorOf(c, i) }} />
                          </div>
                          <span className="tabular w-12 text-right text-slate-600">{pct(c.percent, 1)}</span>
                        </div>
                      </td>
                    </tr>
                    {expanded && c.direct > 0 && (
                      <tr className="border-b border-slate-50 bg-slate-50/60 text-slate-500">
                        <td className="py-1.5 pl-16 pr-2 italic">No subcategory</td>
                        <td className="tabular px-2 py-1.5 text-right">{idr(c.direct)}</td>
                        <td className="tabular px-4 py-1.5 text-right">{pct((c.direct / c.total) * 100, 0)} of {c.name}</td>
                      </tr>
                    )}
                    {expanded && c.children.map((s) => (
                      <tr key={s.category_id} className="border-b border-slate-50 bg-slate-50/60">
                        <td className="py-1.5 pl-16 pr-2">{s.name}</td>
                        <td className="tabular px-2 py-1.5 text-right">{idr(s.total)}</td>
                        <td className="tabular px-4 py-1.5 text-right text-slate-500">{pct((s.total / c.total) * 100, 0)} of {c.name}</td>
                      </tr>
                    ))}
                  </FragmentRows>
                );
              })}
            </tbody>
            <tfoot className="border-t-2 border-slate-200 bg-slate-50 font-semibold">
              <tr>
                <td className="px-4 py-2">Total</td>
                <td className="tabular px-2 py-2 text-right">{idr(data.total)}</td>
                <td className="px-4 py-2 text-right">100%</td>
              </tr>
            </tfoot>
          </table>
        </div>
      )}
    </CollapsibleCard>
  );
}

const OUTLOOK_KINDS = {
  card: ["Credit card bills", "indigo"],
  loan: ["Debt installments", "amber"],
  fixed: ["Recurring expenses", "slate"],
  transfer: ["Planned transfers (lending etc.)", "blue"],
};

/* every payment of one month, grouped by kind with a subtotal for each group */
function PayList({ items, emptyText }) {
  if (items.length === 0) return <p className="py-2 text-sm text-slate-400">{emptyText}</p>;
  return (
    <div className="space-y-3">
      {Object.entries(OUTLOOK_KINDS).map(([kind, [label, tone]]) => {
        const rows = items.filter((i) => i.kind === kind);
        if (rows.length === 0) return null;
        return (
          <div key={kind}>
            <div className="mb-1 flex items-center justify-between text-xs">
              <Badge tone={tone}>{label}</Badge>
              <span className="tabular font-semibold text-slate-700">{idr(rows.reduce((t, r) => t + r.amount, 0))}</span>
            </div>
            <table className="w-full text-sm">
              <tbody>
                {rows.map((i, k) => (
                  <tr key={k} className="border-t border-slate-100">
                    <td className="w-28 py-1 whitespace-nowrap text-slate-500">{fmtDate(i.due_date)}</td>
                    <td>{i.label} {i.overdue && <Badge tone="red">overdue</Badge>}</td>
                    <td className="tabular text-right font-medium">{idr(i.amount)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        );
      })}
    </div>
  );
}

function CashOutlook({ o }) {
  if (!o) return null;
  const over = o.is_over;
  const nx = o.next_month;
  const line = (label, value, sign) => (
    <div className="flex justify-between gap-4 text-sm">
      <span className="text-slate-600">{label}</span>
      <span className="tabular font-medium">{sign}{idr(value)}</span>
    </div>
  );
  const box = (isOver, label, value) => (
    <div className={`rounded-lg p-4 ${isOver ? "bg-red-50" : "bg-emerald-50"}`}>
      <div className={`text-xs font-medium uppercase ${isOver ? "text-red-700" : "text-emerald-700"}`}>{isOver ? "Over by" : label}</div>
      <div className={`tabular text-2xl font-bold ${isOver ? "text-red-600" : "text-emerald-600"}`}>{idr(Math.abs(value))}</div>
    </div>
  );
  return (
    <CollapsibleCard
      storageKey="dash-outlook"
      className="mt-4"
      title={<>Cash outlook <span className="font-normal text-slate-400">({o.month_label} and {nx.label})</span></>}
      subtitle="Follows the month of the end date in the filter"
    >
      {o.liquid && (
        <div className="border-b border-slate-100 p-4">
          <div className="grid gap-4 lg:grid-cols-[1fr_320px]">
            <div>
              <div className="mb-1 flex justify-between text-sm font-semibold text-slate-700">
                <span>Bank &amp; cash accounts</span>
                <span className="tabular">{idr(o.liquid.total)}</span>
              </div>
              {o.liquid.accounts.length === 0 ? (
                <p className="text-xs text-slate-400">No bank or cash accounts.</p>
              ) : (
                <ul className="grid gap-x-6 sm:grid-cols-2">
                  {o.liquid.accounts.map((a) => (
                    <li key={a.id} className="flex justify-between gap-3 border-t border-slate-100 py-1 text-sm">
                      <span className="truncate text-slate-600">{a.name} <span className="text-xs text-slate-400">{a.type}</span></span>
                      <span className="tabular font-medium">{money(a.balance, a.currency)}</span>
                    </li>
                  ))}
                </ul>
              )}
            </div>
            <div className="space-y-1 text-sm">
              <div className="flex justify-between gap-4"><span className="text-slate-600">After {o.month_label} payments</span>
                <span className={`tabular font-semibold ${o.liquid.after_this_month < 0 ? "text-red-600" : "text-emerald-600"}`}>{idr(o.liquid.after_this_month)}</span></div>
              <div className="flex justify-between gap-4"><span className="text-slate-600">After {nx.label} (with salary)</span>
                <span className={`tabular font-semibold ${o.liquid.after_next_month < 0 ? "text-red-600" : "text-emerald-600"}`}>{idr(o.liquid.after_next_month)}</span></div>
              <div className="flex justify-between gap-4"><span className="text-slate-600">…also minus everyday spending</span>
                <span className={`tabular font-semibold ${o.liquid.after_this_month_forecast < 0 ? "text-red-600" : "text-emerald-600"}`}>{idr(o.liquid.after_this_month_forecast)}</span></div>
              <p className="text-xs text-slate-400">Bank and cash balance minus the payments listed below.</p>
            </div>
          </div>
        </div>
      )}
      <div className="grid gap-6 p-4 lg:grid-cols-2">
        <div>
          <h3 className="mb-2 text-sm font-semibold text-slate-700">{o.month_label}: still to pay</h3>
          {box(over, "Left this month", o.remaining)}
          <div className="mt-3 space-y-1">
            {line(o.income_received >= o.salary ? "Income received" : "Salary (expected)", o.income, "")}
            {line("Spent so far (cash, excl. card purchases)", o.cash_spent, "− ")}
            {line("Paid to cards / debts / lent", o.committed_paid, "− ")}
            {line("Still to pay (total below)", o.upcoming_total, "− ")}
          </div>
          {o.forecast && (
            <div className="mt-3 rounded-lg border border-dashed border-slate-300 p-3 text-sm">
              <div className="flex justify-between gap-4">
                <span className="text-slate-600">Everyday spending forecast <span className="text-xs text-slate-400">({o.forecast.days_left} days × {idr(o.forecast.daily_average)}/day)</span></span>
                <span className="tabular font-medium">− {idr(o.forecast.amount)}</span>
              </div>
              <div className="mt-1 flex justify-between gap-4">
                <span className="font-medium text-slate-700">{o.forecast.is_over ? "Over by (with forecast)" : "Left (with forecast)"}</span>
                <span className={`tabular font-semibold ${o.forecast.is_over ? "text-red-600" : "text-emerald-600"}`}>{idr(Math.abs(o.forecast.remaining_after))}</span>
              </div>
              <p className="mt-1 text-xs text-slate-400">
                Average cash spent per day on everyday things over the last {o.forecast.basis_days || 0} days, without card purchases, recurring items and debt interest.
              </p>
            </div>
          )}
          <div className="mt-4">
            <PayList items={o.upcoming} emptyText="Nothing left to pay this month." />
          </div>
        </div>
        <div>
          <h3 className="mb-2 text-sm font-semibold text-slate-700">{nx.label}: estimated payments</h3>
          {box(nx.is_over, "Left (estimate)", nx.remaining)}
          <div className="mt-3 space-y-1">
            {line("Expected salary", nx.income, "")}
            {line("Payments below", nx.total, "− ")}
          </div>
          <div className="mt-3 rounded-lg border border-dashed border-slate-300 p-3 text-sm">
            <div className="flex justify-between gap-4">
              <span className="text-slate-600">Everyday spending forecast</span>
              <span className="tabular font-medium">− {idr(nx.forecast)}</span>
            </div>
            <div className="mt-1 flex justify-between gap-4">
              <span className="font-medium text-slate-700">{nx.is_over_after ? "Over by (with forecast)" : "Left (with forecast)"}</span>
              <span className={`tabular font-semibold ${nx.is_over_after ? "text-red-600" : "text-emerald-600"}`}>{idr(Math.abs(nx.remaining_after))}</span>
            </div>
          </div>
          <div className="mt-4">
            <PayList items={nx.items} emptyText="No recurring expenses, card bills or installments found for that month." />
          </div>
        </div>
      </div>
      <p className="px-4 pb-4 text-xs text-slate-400">
        Card purchases count when the card bill is paid, so nothing is counted twice. Next month is an estimate; the everyday spending forecast is an average of your recent cash spending, not a promise.
      </p>
    </CollapsibleCard>
  );
}

export default function Dashboard() {
  const now = new Date();
  const [first, last] = monthRange(now.getFullYear(), now.getMonth() + 1);
  const [period, setPeriod] = useState({ start: first, end: last });
  const { data, loading, error } = useFetch(
    () => api.get("/reports/dashboard", { params: period }).then((r) => r.data),
    [period.start, period.end]
  );

  const header = (
    <PageHeader
      title="Dashboard"
      subtitle="Everything below follows the date filter (balances and debts are as of the end date)"
      actions={<PeriodPicker period={period} onChange={setPeriod} />}
    />
  );
  if (loading && !data) return <>{header}<Spinner /></>;
  if (error) return <>{header}<ErrorBox message={error} /></>;

  const { summary, previous, by_category: cat, by_group: groups, trend, net_worth: nw, net_worth_trend: nwTrend, budget, upcoming } = data;
  const cards = data.cards || [];
  const loans = (data.loans || []).filter((l) => !l.is_closed);
  const expenseDelta = previous.expense > 0 ? ((summary.expense - previous.expense) / previous.expense) * 100 : null;
  const catData = cat.items.map((c, i) => ({ name: c.name, value: c.total, color: colorOf(c, i), percent: c.percent }));
  const groupTotal = groups.reduce((s, g) => s + g.total, 0);
  const trendData = trend.map((t) => ({ ...t, name: shortMonth(t.label) }));
  const nwData = nwTrend.map((t) => ({ ...t, name: shortMonth(t.label) }));
  const allocation = nw.allocation.map((a, i) => ({ name: a.label, value: a.value, color: PALETTE[i % PALETTE.length] }));

  return (
    <>
      {header}

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <StatCard label="Income" value={idr(summary.income)} tone="green" />
        <StatCard
          label="Expense"
          value={idr(summary.expense)}
          tone="red"
          sub={expenseDelta === null ? null : `${expenseDelta >= 0 ? "▲" : "▼"} ${Math.abs(expenseDelta).toFixed(0)}% vs previous period`}
        />
        <StatCard
          label="Saved in period"
          value={idr(summary.net)}
          tone={summary.net >= 0 ? "indigo" : "red"}
          sub={summary.savings_rate === null ? null : `Savings rate ${pct(summary.savings_rate)}`}
        />
        <StatCard label="Net worth" value={idr(nw.net_worth)} sub={`Accounts ${compact(nw.cash_total)} · Assets ${compact(nw.assets_total)}`} />
      </div>

      <CashOutlook o={data.outlook} />

      {cards.length > 0 && (
        <Card className="mt-4">
          <div className="mb-3 flex items-center justify-between">
            <h2 className="text-sm font-semibold text-slate-700">Credit cards <span className="font-normal text-slate-400">(as of {fmtDate(data.end)})</span></h2>
            <Link to="/cards" className="text-xs text-indigo-600 hover:underline">Manage</Link>
          </div>
          <div className="grid gap-5 md:grid-cols-2">
            {cards.map((c) => {
              const util = Number(c.utilization_percent);
              return (
                <div key={c.id}>
                  <div className="mb-1 flex justify-between text-sm">
                    <span className="font-medium">{c.name}</span>
                    <span className="tabular text-slate-500">{idr(c.used)} / {idr(c.credit_limit)}</span>
                  </div>
                  <ProgressBar value={util} status={util >= 100 ? "over" : util >= 80 ? "warn" : "ok"} />
                  <div className="mt-1 flex items-center justify-between text-xs text-slate-500">
                    <span>To pay this month: <strong className="tabular text-slate-700">{idr(c.statement.amount_due)}</strong></span>
                    <span>
                      {c.statement.status === "overdue" && <Badge tone="red">overdue</Badge>}
                      {c.statement.status === "due_soon" && <Badge tone="amber">due {fmtDate(c.statement.due_date)}</Badge>}
                      {(c.statement.status === "upcoming" || c.statement.status === "open") && `due ${fmtDate(c.statement.due_date)}`}
                      {c.statement.status === "paid" && <Badge tone="green">paid</Badge>}
                    </span>
                  </div>
                </div>
              );
            })}
          </div>
        </Card>
      )}

      {loans.length > 0 && (
        <Card className="mt-4">
          <div className="mb-3 flex items-center justify-between">
            <h2 className="text-sm font-semibold text-slate-700">Debts <span className="font-normal text-slate-400">(as of {fmtDate(data.end)})</span></h2>
            <Link to="/debts" className="text-xs text-indigo-600 hover:underline">Manage</Link>
          </div>
          <div className="grid gap-5 md:grid-cols-2">
            {loans.map((l) => (
              <div key={l.id}>
                <div className="mb-1 flex justify-between text-sm">
                  <span className="font-medium">{l.name}</span>
                  <span className="tabular text-slate-500">owe {idr(l.owed)} of {idr(l.original_amount)}</span>
                </div>
                <ProgressBar value={Number(l.progress_percent)} status="ok" />
                <div className="mt-1 flex justify-between text-xs text-slate-500">
                  <span>Installment: <strong className="tabular text-slate-700">{idr(l.monthly_payment)}</strong></span>
                  <span>{l.paid_this_month ? <Badge tone="green">paid this month</Badge> : l.next_due_date ? `next ${fmtDate(l.next_due_date)}` : ""}</span>
                </div>
              </div>
            ))}
          </div>
        </Card>
      )}

      <div className="mt-4 grid gap-4 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <h2 className="mb-2 text-sm font-semibold text-slate-700">Income vs expense by month <span className="font-normal text-slate-400">({trendData[0]?.name} – {trendData[trendData.length - 1]?.name})</span></h2>
          <ResponsiveContainer width="100%" height={260}>
            <BarChart data={trendData}>
              <CartesianGrid strokeDasharray="3 3" vertical={false} />
              <XAxis dataKey="name" fontSize={11} />
              <YAxis tickFormatter={compact} fontSize={11} width={48} />
              <Tooltip formatter={(v) => idr(v)} />
              <Legend />
              <Bar dataKey="income" name="Income" fill="#22c55e" radius={[3, 3, 0, 0]} />
              <Bar dataKey="expense" name="Expense" fill="#ef4444" radius={[3, 3, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </Card>

        <Card>
          <h2 className="mb-1 text-sm font-semibold text-slate-700">Expense by category</h2>
          <Donut data={catData} />
          <ul className="mt-1 space-y-1 text-sm">
            {catData.slice(0, 6).map((c) => (
              <li key={c.name} className="flex items-center justify-between gap-2">
                <span className="flex items-center gap-2 truncate">
                  <span className="h-2.5 w-2.5 shrink-0 rounded-full" style={{ background: c.color }} />
                  {c.name}
                </span>
                <span className="tabular text-slate-500">{pct(c.percent)}</span>
              </li>
            ))}
          </ul>
        </Card>
      </div>

      <div className="mt-4 grid gap-4 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <h2 className="mb-2 text-sm font-semibold text-slate-700">Net worth trend <span className="font-normal text-slate-400">(12 months to {nwData[nwData.length - 1]?.name})</span></h2>
          <ResponsiveContainer width="100%" height={240}>
            <AreaChart data={nwData}>
              <CartesianGrid strokeDasharray="3 3" vertical={false} />
              <XAxis dataKey="name" fontSize={11} />
              <YAxis tickFormatter={compact} fontSize={11} width={48} />
              <Tooltip formatter={(v) => idr(v)} />
              <Legend />
              <Area type="monotone" dataKey="cash" name="Accounts" stackId="1" stroke="#6366f1" fill="#c7d2fe" />
              <Area type="monotone" dataKey="assets" name="Assets" stackId="1" stroke="#f59e0b" fill="#fde68a" />
            </AreaChart>
          </ResponsiveContainer>
        </Card>

        <Card>
          <h2 className="mb-1 text-sm font-semibold text-slate-700">Where your money is</h2>
          <Donut data={allocation} />
          <ul className="mt-1 space-y-1 text-sm">
            {allocation.map((a) => (
              <li key={a.name} className="flex items-center justify-between gap-2">
                <span className="flex items-center gap-2 truncate">
                  <span className="h-2.5 w-2.5 shrink-0 rounded-full" style={{ background: a.color }} />
                  {a.name}
                </span>
                <span className="tabular text-slate-500">{compact(a.value)}</span>
              </li>
            ))}
          </ul>
        </Card>
      </div>

      {data.goals?.items?.length > 0 && (
        <CollapsibleCard
          storageKey="dash-goals"
          className="mt-4"
          title="Savings goals"
          actions={<Link to="/goals" className="text-xs text-indigo-600 hover:underline">Open goals</Link>}
        >
          <div className="grid gap-4 p-4 md:grid-cols-2 lg:grid-cols-3">
            {data.goals.items.map((g) => (
              <div key={g.id}>
                <div className="mb-1 text-sm font-medium text-slate-700">{g.name}</div>
                <GoalProgress g={g} />
                {g.monthly_needed != null && g.status !== "done" && <div className="mt-1 text-xs text-slate-500">Save {idr(g.monthly_needed)} / month</div>}
              </div>
            ))}
          </div>
        </CollapsibleCard>
      )}

      <CollapsibleCard
        storageKey="dash-budget"
        className="mt-4"
        title={<>Budget usage <span className="font-normal text-slate-400">({data.budget_month})</span></>}
        actions={<Link to="/budget" className="text-xs text-indigo-600 hover:underline">Open budget</Link>}
      >
        <div className="p-4">
        {budget.rows.length === 0 ? (
          <p className="py-4 text-sm text-slate-400">No budget applied for {data.budget_month} yet. Open Budget and press “Apply suggestions”.</p>
        ) : (
          <>
            <div className="mb-4 rounded-lg bg-slate-50 p-3">
              <div className="mb-1 flex flex-wrap justify-between gap-x-4 text-sm">
                <span className="font-medium">All budgets</span>
                <span className="tabular text-slate-600">
                  {idr(budget.totals.spent)} of {idr(budget.totals.budget)}
                  {budget.totals.budget > 0 && <strong className="ml-2">{pct((budget.totals.spent / budget.totals.budget) * 100, 0)}</strong>}
                </span>
              </div>
              <ProgressBar value={budget.totals.budget > 0 ? (budget.totals.spent / budget.totals.budget) * 100 : 0} status={budget.totals.spent > budget.totals.budget ? "over" : "ok"} />
            </div>
            <ul className="grid gap-x-8 gap-y-4 md:grid-cols-2">
              {budget.rows.map((r) => (
                <li key={r.category_id}>
                  <div className="mb-1 flex items-baseline justify-between gap-2 text-sm">
                    <span className="truncate font-medium">{r.name}</span>
                    <span className={`tabular shrink-0 font-semibold ${r.status === "over" ? "text-red-600" : r.status === "warn" ? "text-amber-600" : "text-slate-700"}`}>
                      {r.used_percent === null ? "-" : pct(r.used_percent, 0)}
                    </span>
                  </div>
                  <ProgressBar value={r.used_percent} status={r.status} />
                  <div className="mt-1 flex justify-between text-xs text-slate-500">
                    <span className="tabular">{idr(r.spent)} of {idr(r.amount)}</span>
                    <span className={`tabular ${r.remaining < 0 ? "text-red-600" : ""}`}>
                      {r.remaining < 0 ? `over by ${idr(-r.remaining)}` : `${idr(r.remaining)} left`}
                    </span>
                  </div>
                </li>
              ))}
            </ul>
          </>
        )}
        </div>
      </CollapsibleCard>

      <CategoryBreakdown data={cat} />

      <div className="mt-4 grid gap-4 lg:grid-cols-2">

        <Card>
          <div className="mb-2 flex items-center justify-between">
            <h2 className="text-sm font-semibold text-slate-700">Upcoming fixed expenses <span className="font-normal text-slate-400">(30 days from {fmtDate(data.end)})</span></h2>
            <Link to="/fixed" className="text-xs text-indigo-600 hover:underline">Manage</Link>
          </div>
          {upcoming.length === 0 ? (
            <p className="py-4 text-sm text-slate-400">Nothing due in the next 30 days.</p>
          ) : (
            <ul className="space-y-2 text-sm">
              {upcoming.slice(0, 6).map((u) => (
                <li key={u.id} className="flex items-center justify-between gap-2">
                  <span className="truncate">
                    {u.name}
                    <span className="block text-xs text-slate-400">{fmtDate(u.next_due_date)}</span>
                  </span>
                  <span className="text-right">
                    <span className="tabular block">{idr(u.amount)}</span>
                    {u.status === "overdue" && <Badge tone="red">overdue</Badge>}
                    {u.status === "due_soon" && <Badge tone="amber">in {u.days_left}d</Badge>}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </Card>

        <Card>
          <h2 className="mb-2 text-sm font-semibold text-slate-700">Needs / wants split</h2>
          {groupTotal === 0 ? (
            <p className="py-4 text-sm text-slate-400">No expenses in this period.</p>
          ) : (
            <>
              <div className="flex h-3 overflow-hidden rounded-full bg-slate-100">
                {groups.map((g) => (
                  <div key={g.group} style={{ width: `${(g.total / groupTotal) * 100}%`, background: GROUP_COLOR[g.group] }} />
                ))}
              </div>
              <ul className="mt-3 space-y-1 text-sm">
                {groups.map((g) => (
                  <li key={g.group} className="flex justify-between">
                    <span className="flex items-center gap-2">
                      <span className="h-2.5 w-2.5 rounded-full" style={{ background: GROUP_COLOR[g.group] }} />
                      {GROUP_LABEL[g.group] || g.group}
                    </span>
                    <span className="tabular text-slate-500">{pct((g.total / groupTotal) * 100)} · {compact(g.total)}</span>
                  </li>
                ))}
              </ul>
            </>
          )}
          <h3 className="mb-1 mt-5 text-sm font-semibold text-slate-700">Accounts</h3>
          <ul className="space-y-1 text-sm">
            {nw.accounts.map((a) => (
              <li key={a.id} className="flex justify-between">
                <span>{a.name}</span>
                <span className="tabular text-slate-600">{money(a.balance, a.currency)}</span>
              </li>
            ))}
          </ul>
        </Card>
      </div>
    </>
  );
}
