import { useState } from "react";
import { Link } from "react-router-dom";
import {
  Area, AreaChart, Bar, BarChart, CartesianGrid, Cell, Legend, Pie, PieChart,
  ResponsiveContainer, Tooltip, XAxis, YAxis,
} from "recharts";
import { Badge, Card, ErrorBox, MonthPicker, PageHeader, ProgressBar, Spinner, StatCard } from "../components/ui.jsx";
import { api } from "../lib/api";
import { PALETTE, colorOf, compact, fmtDate, idr, pct, shortMonth } from "../lib/format";
import { useFetch } from "../lib/hooks";

const GROUP_LABEL = { need: "Needs", want: "Wants", saving: "Saving", untagged: "Untagged" };
const GROUP_COLOR = { need: "#6366f1", want: "#f97316", saving: "#22c55e", untagged: "#94a3b8" };

function Donut({ data }) {
  if (!data.length) return <div className="py-16 text-center text-sm text-slate-400">No data yet</div>;
  return (
    <ResponsiveContainer width="100%" height={220}>
      <PieChart>
        <Pie data={data} dataKey="value" nameKey="name" innerRadius={55} outerRadius={90} paddingAngle={2}>
          {data.map((d, i) => (
            <Cell key={d.name} fill={d.color || PALETTE[i % PALETTE.length]} />
          ))}
        </Pie>
        <Tooltip formatter={(v) => idr(v)} />
      </PieChart>
    </ResponsiveContainer>
  );
}

export default function Dashboard() {
  const now = new Date();
  const [period, setPeriod] = useState({ year: now.getFullYear(), month: now.getMonth() + 1 });
  const { data, loading, error } = useFetch(
    () => api.get("/reports/dashboard", { params: period }).then((r) => r.data),
    [period.year, period.month]
  );

  const header = (
    <PageHeader
      title="Dashboard"
      subtitle="Your money at a glance"
      actions={<MonthPicker year={period.year} month={period.month} onChange={(year, month) => setPeriod({ year, month })} />}
    />
  );
  if (loading && !data) return <>{header}<Spinner /></>;
  if (error) return <>{header}<ErrorBox message={error} /></>;

  const { summary, previous, by_category: cat, by_group: groups, trend, net_worth: nw, net_worth_trend: nwTrend, budget, upcoming } = data;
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
          sub={expenseDelta === null ? null : `${expenseDelta >= 0 ? "▲" : "▼"} ${Math.abs(expenseDelta).toFixed(0)}% vs last month`}
        />
        <StatCard
          label="Saved this month"
          value={idr(summary.net)}
          tone={summary.net >= 0 ? "indigo" : "red"}
          sub={summary.savings_rate === null ? null : `Savings rate ${pct(summary.savings_rate)}`}
        />
        <StatCard label="Net worth" value={idr(nw.net_worth)} sub={`Accounts ${compact(nw.cash_total)} · Assets ${compact(nw.assets_total)}`} />
      </div>

      <div className="mt-4 grid gap-4 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <h2 className="mb-2 text-sm font-semibold text-slate-700">Income vs expense (12 months)</h2>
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
          <h2 className="mb-2 text-sm font-semibold text-slate-700">Net worth trend</h2>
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

      <div className="mt-4 grid gap-4 lg:grid-cols-3">
        <Card>
          <div className="mb-2 flex items-center justify-between">
            <h2 className="text-sm font-semibold text-slate-700">Budget alerts</h2>
            <Link to="/budget" className="text-xs text-indigo-600 hover:underline">Open budget</Link>
          </div>
          {budget.alerts.length === 0 ? (
            <p className="py-4 text-sm text-slate-400">
              {budget.totals.budget > 0 ? "All categories are within budget." : "No budget applied for this month yet."}
            </p>
          ) : (
            <ul className="space-y-3">
              {budget.alerts.map((r) => (
                <li key={r.category_id}>
                  <div className="mb-1 flex justify-between text-sm">
                    <span className="font-medium">{r.name}</span>
                    <span className="tabular text-slate-500">{idr(r.spent)} / {idr(r.amount)}</span>
                  </div>
                  <ProgressBar value={r.used_percent} status={r.status} />
                </li>
              ))}
            </ul>
          )}
        </Card>

        <Card>
          <div className="mb-2 flex items-center justify-between">
            <h2 className="text-sm font-semibold text-slate-700">Upcoming fixed expenses</h2>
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
            <p className="py-4 text-sm text-slate-400">No expenses this month.</p>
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
                <span className="tabular text-slate-600">{idr(a.balance)}</span>
              </li>
            ))}
          </ul>
        </Card>
      </div>
    </>
  );
}
