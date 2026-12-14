import { useState } from "react";
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Badge, Button, Card, ErrorBox, PageHeader, ProgressBar, Spinner, StatCard, useToast } from "../components/ui.jsx";
import { api, download, errMsg } from "../lib/api";
import { compact, idr, pct } from "../lib/format";
import { useFetch } from "../lib/hooks";

const change = (v, goodWhenDown) => {
  if (v === null || v === undefined) return <span className="text-slate-400">–</span>;
  const good = goodWhenDown ? v <= 0 : v >= 0;
  return <span className={good ? "text-emerald-600" : "text-red-600"}>{v > 0 ? "+" : ""}{v.toFixed(0)}%</span>;
};

function CategoryTable({ title, items, total, months, showChange, prevYear }) {
  return (
    <Card>
      <h2 className="mb-2 text-sm font-semibold text-slate-700">{title}</h2>
      {items.length === 0 ? <p className="py-6 text-center text-sm text-slate-400">No data</p> : (
        <table className="w-full text-sm">
          <thead>
            <tr className="text-left text-xs text-slate-500">
              <th className="py-1 font-medium">Category</th>
              <th className="text-right font-medium">Total</th>
              <th className="hidden text-right font-medium sm:table-cell">/ month</th>
              {showChange && <th className="text-right font-medium">vs {prevYear}</th>}
            </tr>
          </thead>
          <tbody>
            {items.map((g) => (
              <tr key={g.category_id} className="border-t border-slate-100 align-top">
                <td className="py-1.5">
                  <div className="flex items-center gap-2"><span className="h-2.5 w-2.5 rounded-full" style={{ background: g.color || "#94a3b8" }} />{g.name}</div>
                  <div className="mt-1 w-40 max-w-full"><ProgressBar value={g.percent} status="none" /></div>
                </td>
                <td className="tabular text-right font-medium">{idr(g.total)}<div className="text-xs font-normal text-slate-400">{pct(g.percent)}</div></td>
                <td className="tabular hidden text-right text-slate-500 sm:table-cell">{compact(g.monthly_average)}</td>
                {showChange && <td className="tabular text-right">{change(g.change_percent, true)}</td>}
              </tr>
            ))}
            <tr className="border-t-2 border-slate-200 font-semibold">
              <td className="py-1.5">Total</td>
              <td className="tabular text-right">{idr(total)}</td>
              <td className="hidden sm:table-cell" />
              {showChange && <td />}
            </tr>
          </tbody>
        </table>
      )}
    </Card>
  );
}

export default function Yearly() {
  const toast = useToast();
  const [year, setYear] = useState(new Date().getFullYear());
  const { data: d, loading, error } = useFetch(() => api.get("/reports/yearly", { params: { year } }).then((r) => r.data), [year]);

  const exportXlsx = async () => {
    try {
      await download(`/reports/yearly/export?year=${year}`, `yearly_summary_${year}.xlsx`);
    } catch (e) {
      toast(errMsg(e), "error");
    }
  };

  return (
    <>
      <PageHeader
        title="Yearly summary"
        subtitle="Your whole year in one place"
        actions={
          <>
            <div className="flex items-center gap-1">
              <Button variant="secondary" onClick={() => setYear(year - 1)}>‹</Button>
              <span className="w-16 text-center text-sm font-semibold">{year}</span>
              <Button variant="secondary" onClick={() => setYear(year + 1)}>›</Button>
            </div>
            <Button variant="secondary" onClick={exportXlsx}>Export to Excel</Button>
          </>
        }
      />
      <ErrorBox message={error} />
      {loading && !d ? <Spinner /> : d && (
        <>
          <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
            <StatCard label="Income" value={idr(d.totals.income)} tone="green" sub={<>vs {d.previous.year}: {change(d.previous.income_change, false)}</>} />
            <StatCard label="Expenses" value={idr(d.totals.expense)} tone="red" sub={<>vs {d.previous.year}: {change(d.previous.expense_change, true)}</>} />
            <StatCard label="Saved" value={idr(d.totals.net)} tone={d.totals.net >= 0 ? "indigo" : "red"} sub={d.totals.savings_rate == null ? "No income" : `${d.totals.savings_rate.toFixed(0)}% of income`} />
            <StatCard label="Average per month" value={idr(d.totals.avg_monthly_expense)} sub={`spent, over ${d.months_counted} month${d.months_counted === 1 ? "" : "s"}`} />
          </div>

          <div className="mt-3 grid grid-cols-2 gap-3 lg:grid-cols-4">
            <StatCard label="Net worth change" value={d.net_worth.change == null ? "–" : idr(d.net_worth.change)} tone={d.net_worth.change < 0 ? "red" : "slate"}
              sub={d.net_worth.start == null ? "No start value" : `${compact(d.net_worth.start)} → ${compact(d.net_worth.end)}`} />
            <StatCard label="Dividends received" value={idr(d.dividends)} />
            <StatCard label="Loan interest & card fees" value={idr(d.interest_and_fees)} sub="a cost of borrowing" />
            <StatCard label="Put into assets" value={idr(d.totals.asset_invested)} sub="buys minus sells" />
          </div>

          <Card className="mt-4">
            <h2 className="mb-2 text-sm font-semibold text-slate-700">Income vs expense by month</h2>
            <ResponsiveContainer width="100%" height={240}>
              <BarChart data={d.months}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} />
                <XAxis dataKey="name" fontSize={11} />
                <YAxis fontSize={11} tickFormatter={compact} width={48} />
                <Tooltip formatter={(v) => idr(v)} />
                <Legend />
                <Bar dataKey="income" name="Income" fill="#22c55e" radius={[3, 3, 0, 0]} />
                <Bar dataKey="expense" name="Expense" fill="#ef4444" radius={[3, 3, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
            <div className="mt-3 overflow-x-auto">
              <table className="w-full min-w-[520px] text-sm">
                <thead>
                  <tr className="text-left text-xs text-slate-500">
                    <th className="py-1 font-medium">Month</th>
                    <th className="text-right font-medium">Income</th>
                    <th className="text-right font-medium">Expenses</th>
                    <th className="text-right font-medium">Saved</th>
                    <th className="text-right font-medium">Rate</th>
                  </tr>
                </thead>
                <tbody>
                  {d.months.map((m) => (
                    <tr key={m.name} className={`border-t border-slate-100 ${m.is_future ? "text-slate-300" : ""}`}>
                      <td className="py-1">{m.name} {d.biggest_expense_month?.name === m.name && <Badge tone="amber">highest spending</Badge>}</td>
                      <td className="tabular text-right">{idr(m.income)}</td>
                      <td className="tabular text-right">{idr(m.expense)}</td>
                      <td className={`tabular text-right ${!m.is_future && m.net < 0 ? "text-red-600" : ""}`}>{idr(m.net)}</td>
                      <td className="tabular text-right">{m.savings_rate == null ? "–" : `${m.savings_rate.toFixed(0)}%`}</td>
                    </tr>
                  ))}
                  <tr className="border-t-2 border-slate-200 font-semibold">
                    <td className="py-1">Year</td>
                    <td className="tabular text-right">{idr(d.totals.income)}</td>
                    <td className="tabular text-right">{idr(d.totals.expense)}</td>
                    <td className="tabular text-right">{idr(d.totals.net)}</td>
                    <td className="tabular text-right">{d.totals.savings_rate == null ? "–" : `${d.totals.savings_rate.toFixed(0)}%`}</td>
                  </tr>
                </tbody>
              </table>
            </div>
          </Card>

          <div className="mt-4 grid gap-4 lg:grid-cols-2">
            <CategoryTable title="Where the money went" items={d.expense_categories} total={d.expense_total} months={d.months_counted} showChange prevYear={d.previous.year} />
            <CategoryTable title="Where the money came from" items={d.income_categories} total={d.income_total} months={d.months_counted} prevYear={d.previous.year} />
          </div>
        </>
      )}
    </>
  );
}
