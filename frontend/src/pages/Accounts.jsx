import { useState } from "react";
import { Badge, Button, Card, EmptyState, ErrorBox, Field, Modal, PageHeader, Spinner, StatCard, inputCls, useToast } from "../components/ui.jsx";
import { api, errMsg } from "../lib/api";
import { idr } from "../lib/format";
import { useFetch } from "../lib/hooks";

const TYPES = [
  { value: "cash", label: "Cash" },
  { value: "bank", label: "Bank" },
  { value: "savings", label: "Savings" },
  { value: "ewallet", label: "E-wallet" },
];
const TYPE_TONE = { cash: "slate", bank: "indigo", savings: "green", ewallet: "amber" };

export default function Accounts() {
  const toast = useToast();
  const { data, loading, error, reload } = useFetch(() => api.get("/accounts/").then((r) => r.data), []);
  const [dialog, setDialog] = useState(null); // {item?}
  const [form, setForm] = useState({ name: "", type: "bank", opening_balance: 0 });
  const [formError, setFormError] = useState(null);

  const open = (item) => {
    setDialog({ item });
    setFormError(null);
    setForm(item ? { name: item.name, type: item.type, opening_balance: item.opening_balance } : { name: "", type: "bank", opening_balance: 0 });
  };

  const save = async () => {
    try {
      const body = { ...form, opening_balance: Number(form.opening_balance || 0) };
      if (dialog.item) await api.put(`/accounts/${dialog.item.id}`, body);
      else await api.post("/accounts/", body);
      toast("Account saved");
      setDialog(null);
      reload();
    } catch (e) {
      setFormError(errMsg(e));
    }
  };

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
      <PageHeader title="Accounts" subtitle="Cash, banks, savings and e-wallets" actions={<Button onClick={() => open(null)}>+ Add account</Button>} />
      <ErrorBox message={error} />
      {loading && !data ? <Spinner /> : data && (
        <>
          <div className="mb-4 grid grid-cols-2 gap-3 sm:grid-cols-3">
            <StatCard label="Total in accounts" value={idr(data.total_balance)} tone="indigo" />
          </div>
          {data.items.length === 0 ? <Card><EmptyState>No accounts yet.</EmptyState></Card> : (
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {data.items.map((a) => (
                <Card key={a.id}>
                  <div className="flex items-start justify-between">
                    <div>
                      <div className="font-semibold">{a.name}</div>
                      <Badge tone={TYPE_TONE[a.type]}>{TYPES.find((t) => t.value === a.type)?.label}</Badge>
                    </div>
                    <div className="flex gap-1">
                      <Button size="sm" variant="ghost" onClick={() => open(a)}>Edit</Button>
                      <Button size="sm" variant="ghost" className="text-red-600" onClick={() => remove(a)}>Hide</Button>
                    </div>
                  </div>
                  <div className={`tabular mt-3 text-xl font-bold ${a.balance < 0 ? "text-red-600" : "text-slate-900"}`}>{idr(a.balance)}</div>
                  <div className="text-xs text-slate-400">Opening balance {idr(a.opening_balance)}</div>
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
          <Field label="Opening balance" hint="The balance BEFORE the first transaction you record. The current balance is calculated from your transactions.">
            <input type="number" step="any" className={inputCls} value={form.opening_balance} onChange={(e) => setForm({ ...form, opening_balance: e.target.value })} />
          </Field>
        </div>
      </Modal>
    </>
  );
}
