import { useState } from "react";
import { Link } from "react-router-dom";
import { Badge, Button, Card, EmptyState, ErrorBox, Field, Modal, PageHeader, ShowHidden, Spinner, StatCard, inputCls, useToast } from "../components/ui.jsx";
import { api, errMsg } from "../lib/api";
import { idr, money } from "../lib/format";
import { useFetch } from "../lib/hooks";

const TYPES = [
  { value: "cash", label: "Cash" },
  { value: "bank", label: "Bank" },
  { value: "savings", label: "Savings" },
  { value: "ewallet", label: "E-wallet" },
  { value: "receivable", label: "Money I lent (receivable)" },
];
const TYPE_TONE = { cash: "slate", bank: "indigo", savings: "green", ewallet: "amber", credit_card: "red", loan: "red", receivable: "indigo" };

export default function Accounts() {
  const toast = useToast();
  const { data, loading, error, reload } = useFetch(() => api.get("/accounts/", { params: { include_inactive: 1 } }).then((r) => r.data), []);
  const [showHidden, setShowHidden] = useState(false);
  const [dialog, setDialog] = useState(null); // {item?}
  const [form, setForm] = useState({ name: "", type: "bank", opening_balance: 0, currency: "IDR" });
  const [formError, setFormError] = useState(null);

  const open = (item) => {
    setDialog({ item });
    setFormError(null);
    setForm(item ? { name: item.name, type: item.type, opening_balance: item.opening_balance, currency: item.currency } : { name: "", type: "bank", opening_balance: 0, currency: data?.base_currency || "IDR" });
  };

  const save = async () => {
    try {
      const body = { ...form, currency: (form.currency || "").toUpperCase(), opening_balance: Number(form.opening_balance || 0) };
      if (dialog.item) await api.put(`/accounts/${dialog.item.id}`, body);
      else await api.post("/accounts/", body);
      toast("Account saved");
      setDialog(null);
      reload();
    } catch (e) {
      setFormError(errMsg(e));
    }
  };

  const unhide = async (a) => {
    try {
      await api.post(`/accounts/${a.id}/restore`);
      toast("Account is visible again");
      reload();
    } catch (e) {
      toast(errMsg(e), "error");
    }
  };

  const hiddenCount = data ? data.items.filter((a) => !a.is_active).length : 0;
  const shown = data ? data.items.filter((a) => a.is_active || showHidden) : [];

  const remove = async (a) => {
    if (!window.confirm(`Hide "${a.name}"? Its transactions are kept.`)) return;
    try {
      await api.delete(`/accounts/${a.id}`);
      toast("Account hidden");
      reload();
    } catch (e) {
      toast(errMsg(e), "error");
    }
  };

  return (
    <>
      <PageHeader title="Accounts" subtitle="Cash, banks, savings and e-wallets" actions={<><ShowHidden checked={showHidden} onChange={setShowHidden} count={hiddenCount} /><Button onClick={() => open(null)}>+ Add account</Button></>} />
      <ErrorBox message={error} />
      {loading && !data ? <Spinner /> : data && (
        <>
          <div className="mb-4 grid grid-cols-2 gap-3 sm:grid-cols-3">
            <StatCard label="Total in accounts" value={idr(data.total_balance)} tone="indigo" sub={`Foreign accounts converted to ${data.base_currency}`} />
          </div>
          {shown.length === 0 ? <Card><EmptyState>No accounts yet.</EmptyState></Card> : (
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {shown.map((a) => (
                <Card key={a.id} className={a.is_active ? "" : "opacity-60"}>
                  <div className="flex items-start justify-between">
                    <div>
                      <div className="font-semibold">{a.name}{!a.is_active && <span className="ml-2 text-xs font-normal text-slate-400">(hidden)</span>}</div>
                      <Badge tone={TYPE_TONE[a.type]}>{a.type === "credit_card" ? "Credit card" : a.type === "loan" ? "Loan" : TYPES.find((t) => t.value === a.type)?.label}</Badge>
                    </div>
                    {!a.is_active ? (
                      <Button size="sm" variant="secondary" onClick={() => unhide(a)}>Unhide</Button>
                    ) : a.type === "credit_card" || a.type === "loan" ? (
                      <Link to={a.type === "loan" ? "/debts" : "/cards"} className="text-sm font-medium text-indigo-600 hover:underline">Manage</Link>
                    ) : (
                      <div className="flex gap-1">
                        <Button size="sm" variant="ghost" onClick={() => open(a)}>Edit</Button>
                        <Button size="sm" variant="ghost" className="text-red-600" onClick={() => remove(a)}>Hide</Button>
                      </div>
                    )}
                  </div>
                  <div className={`tabular mt-3 text-xl font-bold ${a.balance < 0 ? "text-red-600" : "text-slate-900"}`}>{money(a.balance, a.currency)}</div>
                  {a.currency !== data.base_currency && <div className="tabular text-xs text-slate-500">≈ {idr(a.balance_base)} at the latest rate</div>}
                  <div className="text-xs text-slate-400">Opening balance {money(a.opening_balance, a.currency)}</div>
                </Card>
              ))}
            </div>
          )}
        </>
      )}

      <Modal
        open={!!dialog}
        onClose={() => setDialog(null)}
        title={dialog?.item ? "Edit account" : "New account"}
        footer={<><Button variant="secondary" onClick={() => setDialog(null)}>Cancel</Button><Button onClick={save}>Save</Button></>}
      >
        <div className="space-y-4">
          <ErrorBox message={formError} />
          <Field label="Name"><input className={inputCls} value={form.name} autoFocus maxLength={100} onChange={(e) => setForm({ ...form, name: e.target.value })} /></Field>
          <Field label="Type">
            <select className={inputCls} value={form.type} onChange={(e) => setForm({ ...form, type: e.target.value })}>
              {TYPES.map((t) => <option key={t.value} value={t.value}>{t.label}</option>)}
            </select>
          </Field>
          <Field label="Currency" hint={dialog?.item ? "Cannot be changed once the account has transactions." : "3-letter code, e.g. IDR, USD, SGD. Add its exchange rate on the Currencies page."}>
            <input className={inputCls} list="currency-codes" value={form.currency} maxLength={3} onChange={(e) => setForm({ ...form, currency: e.target.value.toUpperCase() })} />
            <datalist id="currency-codes">{["IDR", "USD", "SGD", "MYR", "EUR", "JPY", "AUD", "GBP", "SAR", "CNY", "HKD", "THB"].map((c) => <option key={c} value={c} />)}</datalist>
          </Field>
          <Field label="Opening balance" hint="The balance BEFORE the first transaction you record. The current balance is calculated from your transactions.">
            <input type="number" step="any" className={inputCls} value={form.opening_balance} onChange={(e) => setForm({ ...form, opening_balance: e.target.value })} />
          </Field>
        </div>
      </Modal>
    </>
  );
}
