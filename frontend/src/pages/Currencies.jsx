import { useState } from "react";
import AutoUpdate from "../components/AutoUpdate.jsx";
import { Badge, Button, Card, EmptyState, ErrorBox, Field, PageHeader, Spinner, inputCls, useToast } from "../components/ui.jsx";
import { api, errMsg } from "../lib/api";
import { fmtDate, todayISO } from "../lib/format";
import { useFetch } from "../lib/hooks";

const fmtRate = (n) => Number(n).toLocaleString("id-ID", { maximumFractionDigits: 6 });
const COMMON = ["USD", "SGD", "MYR", "EUR", "JPY", "AUD", "GBP", "SAR", "CNY", "HKD", "THB"];

export default function Currencies() {
  const toast = useToast();
  const { data, loading, error, reload } = useFetch(() => api.get("/currencies/").then((r) => r.data), []);
  const [form, setForm] = useState({ currency_code: "USD", rate: "", rate_date: todayISO() });
  const [formError, setFormError] = useState(null);

  const save = async () => {
    setFormError(null);
    try {
      await api.post("/currencies/", { ...form, currency_code: form.currency_code.toUpperCase(), rate: Number(form.rate) });
      toast("Rate saved");
      setForm({ ...form, rate: "" });
      reload();
    } catch (e) {
      setFormError(errMsg(e));
    }
  };

  const remove = async (r) => {
    if (!window.confirm(`Delete the ${r.currency_code} rate of ${fmtDate(r.rate_date)}?`)) return;
    try {
      await api.delete(`/currencies/${r.id}`);
      reload();
    } catch (e) {
      toast(errMsg(e), "error");
    }
  };

  const base = data?.base;
  return (
    <>
      <PageHeader
        title="Currencies"
        subtitle={base ? `Your base currency is ${base}. Totals, budgets and charts are shown in ${base}.` : ""}
        actions={<AutoUpdate label="Update rates automatically" url="/currencies/auto-update" onDone={reload} nameKey="currency" valueText={(r) => `1 = ${fmtRate(r.rate)} ${base}`} />}
      />
      <ErrorBox message={error} />
      {loading && !data ? <Spinner /> : data && (
        <>
          {data.missing.length > 0 && (
            <div className="mb-4 rounded-lg border border-amber-300 bg-amber-50 px-4 py-3 text-sm text-amber-800">
              You have accounts in <strong>{data.missing.join(", ")}</strong> but no exchange rate yet. Add one below, otherwise they are counted 1:1.
            </div>
          )}

          <Card className="mb-4">
            <h2 className="mb-1 text-sm font-semibold text-slate-700">Add an exchange rate</h2>
            <p className="mb-3 text-xs text-slate-500">
              Type how many {base} one unit of the currency is worth, e.g. <em>1 USD = 16,000 {base}</em>. Add a new rate whenever it changes.
              A transaction uses the newest rate on or before its own date and keeps it, so old months never change.
            </p>
            <ErrorBox message={formError} />
            <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
              <Field label="Currency">
                <input className={inputCls} list="fx-codes" maxLength={3} value={form.currency_code} onChange={(e) => setForm({ ...form, currency_code: e.target.value.toUpperCase() })} />
                <datalist id="fx-codes">{[...new Set([...data.currencies, ...COMMON])].map((c) => <option key={c} value={c} />)}</datalist>
              </Field>
              <Field label={`1 ${form.currency_code || "…"} = ? ${base}`}>
                <input type="number" min="0" step="any" className={inputCls} value={form.rate} onChange={(e) => setForm({ ...form, rate: e.target.value })} />
              </Field>
              <Field label="Date"><input type="date" className={inputCls} value={form.rate_date} onChange={(e) => setForm({ ...form, rate_date: e.target.value })} /></Field>
              <div className="flex items-end"><Button onClick={save} disabled={!form.rate}>Save rate</Button></div>
            </div>
          </Card>

          <div className="grid gap-4 lg:grid-cols-2">
            <Card className="p-0">
              <div className="border-b border-slate-100 px-4 py-3 text-sm font-semibold text-slate-700">Latest rates</div>
              {data.latest.length === 0 ? <EmptyState>No rates yet.</EmptyState> : (
                <ul className="divide-y divide-slate-100 text-sm">
                  {data.latest.map((r) => (
                    <li key={r.currency_code} className="flex items-center justify-between px-4 py-2.5">
                      <span className="font-medium">1 {r.currency_code}</span>
                      <span className="tabular">{fmtRate(r.rate)} {base} <span className="ml-2 text-xs text-slate-400">{fmtDate(r.rate_date)}</span></span>
                    </li>
                  ))}
                </ul>
              )}
            </Card>
            <Card className="p-0">
              <div className="border-b border-slate-100 px-4 py-3 text-sm font-semibold text-slate-700">History</div>
              {data.history.length === 0 ? <EmptyState>Nothing yet.</EmptyState> : (
                <ul className="max-h-80 divide-y divide-slate-100 overflow-y-auto text-sm">
                  {data.history.map((r) => (
                    <li key={r.id} className="flex items-center justify-between px-4 py-2">
                      <span><Badge tone="slate">{r.currency_code}</Badge> <span className="ml-2 text-xs text-slate-500">{fmtDate(r.rate_date)}</span></span>
                      <span className="flex items-center gap-2">
                        <span className="tabular">{fmtRate(r.rate)} {base}</span>
                        <Button size="sm" variant="ghost" className="text-red-600" onClick={() => remove(r)}>Delete</Button>
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </Card>
          </div>
        </>
      )}
    </>
  );
}
