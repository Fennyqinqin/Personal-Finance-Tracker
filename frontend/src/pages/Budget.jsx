import { useEffect, useState } from "react";
import { Badge, Button, Card, ErrorBox, Field, MonthPicker, PageHeader, ProgressBar, Spinner, inputCls, useToast } from "../components/ui.jsx";
import { api, errMsg } from "../lib/api";
import { fmtDate, idr, pct } from "../lib/format";
import { useFetch } from "../lib/hooks";

const STATUS_TEXT = { ok: ["green", "On track"], warn: ["amber", "Almost used"], over: ["red", "Over budget"], none: ["slate", "Not applied"] };

export default function Budget() {
  const toast = useToast();
  const now = new Date();
  const [period, setPeriod] = useState({ year: now.getFullYear(), month: now.getMonth() + 1 });
  const { data, loading, error, reload } = useFetch(
    () => api.get("/budgets/", { params: period }).then((r) => r.data),
    [period.year, period.month]
  );

  const [salary, setSalary] = useState("");
  const [percents, setPercents] = useState({});
  const [amounts, setAmounts] = useState({});

  useEffect(() => {
    if (!data) return;
    setSalary(String(data.salary));
    setPercents(Object.fromEntries(data.rows.map((r) => [r.category_id, String(r.percent)])));
    setAmounts(Object.fromEntries(data.rows.map((r) => [r.category_id, r.amount ?? ""])));
  }, [data]);

  const run = async (fn, okMessage) => {
    try {
      await fn();
      if (okMessage) toast(okMessage);
      reload();
    } catch (e) {
      toast(errMsg(e), "error");
    }
  };

  const saveSalary = () => run(() => api.put("/budgets/salary", { amount: Number(salary || 0) }), "Salary saved");
  const savePercents = () =>
    run(
      () => api.put("/budgets/templates", { items: data.rows.map((r) => ({ category_id: r.category_id, percent: Number(percents[r.category_id] || 0) })) }),
      "Percentages saved"
    );
  const applyAll = (overwrite) => {
    if (overwrite && !window.confirm("Replace ALL budget amounts of this month with the suggestions? Your edits will be lost.")) return;
    run(async () => {
      const r = await api.post("/budgets/apply", { ...period, overwrite });
      toast(r.data.applied ? `${r.data.applied} budget(s) applied` : "Nothing to apply (amounts already set)");
    });
  };
  const applyRow = (r) => run(() => api.post("/budgets/apply", { ...period, category_ids: [r.category_id], overwrite: true }));
  const saveAmount = (r) => {
    const value = amounts[r.category_id];
    if (String(value) === String(r.amount ?? "")) return;
    run(() => api.put("/budgets/item", { ...period, category_id: r.category_id, amount: value === "" ? null : Number(value) }));
  };

  const header = (
    <PageHeader
      title="Budget"
      subtitle="Percentages of your salary are only suggestions. Apply them, or type your own amount."
      actions={<MonthPicker year={period.year} month={period.month} onChange={(year, month) => setPeriod({ year, month })} />}
    />
  );
  if (loading && !data) return <>{header}<Spinner /></>;
  if (error) return <>{header}<ErrorBox message={error} /></>;

  const typedTotal = Object.values(percents).reduce((s, v) => s + (Number(v) || 0), 0);
  const percentsDirty = data.rows.some((r) => Number(percents[r.category_id] || 0) !== Number(r.percent));
  const left = 100 - typedTotal;

  return (
    <>
      {header}

      <div className="grid gap-4 lg:grid-cols-3">
        <Card>
          <h2 className="mb-2 text-sm font-semibold text-slate-700">1. Your monthly salary</h2>
          <Field label="Salary (used to calculate suggestions)" hint={data.salary_effective_from ? `Current setting since ${fmtDate(data.salary_effective_from)}` : "Not set yet"}>
            <input type="number" min="0" step="any" className={inputCls} value={salary} onChange={(e) => setSalary(e.target.value)} />
          </Field>
          <Button className="mt-3" onClick={saveSalary}>Save salary</Button>
        </Card>

        <Card className="lg:col-span-2">
          <h2 className="mb-2 text-sm font-semibold text-slate-700">2. Apply the suggestions for this month</h2>
          <p className="mb-3 text-sm text-slate-500">
            Suggested total: <strong>{idr(data.totals.suggested)}</strong>. Budget applied: <strong>{idr(data.totals.budget)}</strong>. Spent: <strong>{idr(data.totals.spent)}</strong>.
          </p>
          <div className="flex flex-wrap gap-2">
            <Button onClick={() => applyAll(false)}>Apply suggestions (keep my edits)</Button>
            <Button variant="secondary" onClick={() => applyAll(true)}>Overwrite all with suggestions</Button>
          </div>
          <p className="mt-3 text-xs text-slate-400">
            Not allocated to any category: <strong>{pct(left, 1)}</strong> of salary ({idr((Number(salary || 0) * left) / 100)}). Treat it as your savings / investment target.
          </p>
        </Card>
      </div>

      <Card className="mt-4 overflow-x-auto p-0">
        <table className="w-full min-w-[760px] text-sm">
          <thead className="border-b border-slate-200 bg-slate-50 text-left text-xs uppercase text-slate-500">
            <tr>
              <th className="px-4 py-2">Category</th>
              <th className="px-2 py-2">% of salary</th>
              <th className="px-2 py-2 text-right">Suggested</th>
              <th className="px-2 py-2">Budget (editable)</th>
              <th className="px-2 py-2 text-right">Spent</th>
              <th className="w-48 px-4 py-2">Used</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {data.rows.map((r) => {
              const [tone, text] = STATUS_TEXT[r.status];
              const differs = r.applied && Math.round(r.amount) !== Math.round(r.suggested);
              return (
                <tr key={r.category_id}>
                  <td className="px-4 py-2">
                    <div className="flex items-center gap-2 font-medium">
                      <span className="h-2.5 w-2.5 rounded-full" style={{ background: r.color || "#94a3b8" }} />
                      {r.name}
                    </div>
                  </td>
                  <td className="px-2 py-2">
                    <div className="flex items-center gap-1">
                      <input
                        type="number" min="0" max="100" step="0.5" className={`${inputCls} w-20`}
                        value={percents[r.category_id] ?? ""}
                        onChange={(e) => setPercents({ ...percents, [r.category_id]: e.target.value })}
                      />
                      %
                    </div>
                  </td>
                  <td className="tabular px-2 py-2 text-right">
                    {idr(r.suggested)}
                    {(!r.applied || differs) && r.percent > 0 && (
                      <button type="button" className="ml-2 text-xs text-indigo-600 hover:underline" onClick={() => applyRow(r)}>use</button>
                    )}
                  </td>
                  <td className="px-2 py-2">
                    <input
                      type="number" min="0" step="any" className={`${inputCls} w-36`} placeholder="not applied"
                      value={amounts[r.category_id] ?? ""}
                      onChange={(e) => setAmounts({ ...amounts, [r.category_id]: e.target.value })}
                      onBlur={() => saveAmount(r)}
                      onKeyDown={(e) => e.key === "Enter" && e.currentTarget.blur()}
                    />
                  </td>
                  <td className="tabular px-2 py-2 text-right">{idr(r.spent)}</td>
                  <td className="px-4 py-2">
                    {r.applied ? (
                      <>
                        <ProgressBar value={r.used_percent} status={r.status} />
                        <div className="mt-1 flex items-center justify-between text-xs text-slate-500">
                          <span>{pct(r.used_percent)}</span>
                          <Badge tone={tone}>{text}</Badge>
                        </div>
                      </>
                    ) : (
                      <span className="text-xs text-slate-400">Apply or type a budget</span>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
          <tfoot className="border-t border-slate-200 bg-slate-50 text-sm font-semibold">
            <tr>
              <td className="px-4 py-2">Total</td>
              <td className={`px-2 py-2 ${typedTotal > 100 ? "text-red-600" : ""}`}>{pct(typedTotal, 1)}</td>
              <td className="tabular px-2 py-2 text-right">{idr(data.totals.suggested)}</td>
              <td className="tabular px-2 py-2">{idr(data.totals.budget)}</td>
              <td className="tabular px-2 py-2 text-right">{idr(data.totals.spent)}</td>
              <td />
            </tr>
          </tfoot>
        </table>
      </Card>

      <div className="mt-3 flex flex-wrap items-center gap-3">
        <Button onClick={savePercents} disabled={!percentsDirty || typedTotal > 100}>Save percentages</Button>
        {typedTotal > 100 && <span className="text-sm text-red-600">The percentages add up to more than 100%.</span>}
        {percentsDirty && typedTotal <= 100 && <span className="text-sm text-slate-500">You have unsaved percentage changes.</span>}
      </div>
    </>
  );
}
