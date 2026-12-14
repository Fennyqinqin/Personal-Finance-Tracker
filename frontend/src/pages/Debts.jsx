import { useEffect, useState } from "react";
import { Badge, Button, Card, EmptyState, ErrorBox, Field, Modal, PageHeader, ProgressBar, ShowHidden, Spinner, StatCard, inputCls, useToast } from "../components/ui.jsx";
import { api, errMsg } from "../lib/api";
import { fmtDate, idr, pct, todayISO } from "../lib/format";
import { useFetch } from "../lib/hooks";

const num = (v) => (v === "" || v === null || v === undefined ? null : Number(v));

/* ------------------------------------------------------------ add / edit a debt */
function LoanForm({ dialog, onClose, onSaved, accounts, assets }) {
  const toast = useToast();
  const item = dialog?.item;
  const [form, setForm] = useState({});
  const [mode, setMode] = useState("new"); // new = money arrives now; existing = you already owe it
  const [error, setError] = useState(null);
  const isAsset = form.debt_type === "asset";

  useEffect(() => {
    if (!dialog) return;
    setError(null);
    setMode("new");
    setForm(
      item
        ? { debt_type: item.debt_type || "cash", asset_id: item.asset_id ?? "", name: item.name, lender: item.lender || "", monthly_payment: item.monthly_payment, due_day: item.due_day, interest_percent: item.interest_percent, term_months: item.term_months ?? "", note: item.note || "" }
        : { debt_type: "cash", asset_id: assets[0]?.id ?? "", quantity: "", price_per_unit: "", down_payment: "", down_payment_account_id: accounts[0]?.id ?? "", name: "", lender: "", original_amount: "", remaining: "", monthly_payment: "", due_day: 1, interest_percent: 0, term_months: "", start_date: todayISO(), received_account_id: accounts[0]?.id ?? "", note: "" }
    );
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [dialog]);
  const set = (patch) => setForm((f) => ({ ...f, ...patch }));

  const save = async () => {
    try {
      const body = {
        ...form,
        monthly_payment: Number(form.monthly_payment || 0), due_day: Number(form.due_day || 1),
        interest_percent: Number(form.interest_percent || 0), term_months: num(form.term_months),
      };
      if (isAsset) body.asset_id = form.asset_id ? Number(form.asset_id) : null;
      if (item) await api.put(`/loans/${item.id}`, { ...body, debt_type: form.debt_type, asset_id: isAsset ? body.asset_id : null });
      else if (isAsset) {
        body.record_purchase = mode === "new";
        if (mode === "new") {
          body.quantity = Number(form.quantity);
          body.price_per_unit = Number(form.price_per_unit);
          body.down_payment = Number(form.down_payment || 0);
          body.down_payment_account_id = body.down_payment > 0 && form.down_payment_account_id ? Number(form.down_payment_account_id) : null;
        } else {
          body.original_amount = Number(form.original_amount);
          body.remaining = Number(form.remaining || form.original_amount);
        }
        await api.post("/loans/", body);
      } else {
        body.original_amount = Number(form.original_amount);
        if (mode === "new") { body.remaining = null; body.received_account_id = form.received_account_id ? Number(form.received_account_id) : null; }
        else { body.remaining = Number(form.remaining || form.original_amount); body.received_account_id = null; }
        await api.post("/loans/", body);
      }
      toast("Debt saved");
      onSaved();
      onClose();
    } catch (e) {
      setError(errMsg(e));
    }
  };

  return (
    <Modal open={!!dialog} onClose={onClose} title={item ? "Edit debt" : "New debt"}
      footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button onClick={save}>Save</Button></>}>
      <div className="space-y-4">
        <ErrorBox message={error} />
        {!item && (
          <div className="grid grid-cols-2 gap-1 rounded-lg bg-slate-100 p-1 text-sm font-medium">
            {[["new", "I just borrowed it"], ["existing", "I already owe it"]].map(([k, label]) => (
              <button key={k} type="button" onClick={() => setMode(k)} className={`rounded-md py-1.5 ${mode === k ? "bg-white text-indigo-700 shadow" : "text-slate-600"}`}>{label}</button>
            ))}
          </div>
        )}
        <Field label="Type of debt">
          <div className="grid grid-cols-2 gap-1 rounded-lg bg-slate-100 p-1 text-sm font-medium">
            {[["cash", "Cash loan → account"], ["asset", "Bought an asset → asset"]].map(([k, label]) => (
              <button key={k} type="button" onClick={() => set({ debt_type: k })} className={`rounded-md py-1.5 ${form.debt_type === k ? "bg-white text-indigo-700 shadow" : "text-slate-600"}`}>{label}</button>
            ))}
          </div>
        </Field>
        {isAsset && (
          <Field label="Asset bought with this debt" hint={assets.length === 0 ? "Create the asset first on the Assets page (+ Add asset), then come back." : "Linked to the asset; the purchase is recorded on it."}>
            <select className={inputCls} value={form.asset_id ?? ""} onChange={(e) => set({ asset_id: e.target.value })}>
              {assets.length === 0 && <option value="">No asset available</option>}
              {assets.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}
            </select>
          </Field>
        )}
        <Field label="Debt name (this becomes the debt account)"><input className={inputCls} value={form.name ?? ""} maxLength={100} placeholder="e.g. Motorbike loan" onChange={(e) => set({ name: e.target.value })} /></Field>
        <Field label="Lender (optional)"><input className={inputCls} value={form.lender ?? ""} maxLength={100} placeholder="Bank, person, company…" onChange={(e) => set({ lender: e.target.value })} /></Field>
        {!item && isAsset && mode === "new" && (
          <>
            <div className="grid grid-cols-2 gap-3">
              <Field label="Quantity"><input type="number" min="0" step="any" className={inputCls} value={form.quantity ?? ""} onChange={(e) => set({ quantity: e.target.value })} /></Field>
              <Field label="Price per unit"><input type="number" min="0" step="any" className={inputCls} value={form.price_per_unit ?? ""} onChange={(e) => set({ price_per_unit: e.target.value })} /></Field>
              <Field label="Down payment (optional)"><input type="number" min="0" step="any" className={inputCls} value={form.down_payment ?? ""} onChange={(e) => set({ down_payment: e.target.value })} /></Field>
              <Field label="Date of purchase"><input type="date" className={inputCls} value={form.start_date ?? ""} onChange={(e) => set({ start_date: e.target.value })} /></Field>
            </div>
            {Number(form.down_payment) > 0 && (
              <Field label="Down payment paid from account">
                <select className={inputCls} value={form.down_payment_account_id ?? ""} onChange={(e) => set({ down_payment_account_id: e.target.value })}>
                  {accounts.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}
                </select>
              </Field>
            )}
            <div className="rounded-lg bg-slate-50 px-3 py-2 text-sm">
              Price {idr(Number(form.quantity || 0) * Number(form.price_per_unit || 0))} · Debt after down payment{" "}
              <strong>{idr(Math.max(0, Number(form.quantity || 0) * Number(form.price_per_unit || 0) - Number(form.down_payment || 0)))}</strong>
            </div>
          </>
        )}
        {!item && !(isAsset && mode === "new") && (
          <div className="grid grid-cols-2 gap-3">
            <Field label="Amount borrowed"><input type="number" min="0" step="any" className={inputCls} value={form.original_amount ?? ""} onChange={(e) => set({ original_amount: e.target.value })} /></Field>
            {mode === "existing"
              ? <Field label="Still owed now" hint="Leave empty if nothing was paid yet"><input type="number" min="0" step="any" className={inputCls} value={form.remaining ?? ""} onChange={(e) => set({ remaining: e.target.value })} /></Field>
              : <Field label="Date received"><input type="date" className={inputCls} value={form.start_date ?? ""} onChange={(e) => set({ start_date: e.target.value })} /></Field>}
          </div>
        )}
        {!item && mode === "new" && !isAsset && (
          <Field label="Money was paid into account" hint="The balance of this account goes up; your debt goes up by the same amount.">
            <select className={inputCls} value={form.received_account_id ?? ""} onChange={(e) => set({ received_account_id: e.target.value })}>
              <option value="">Don't record the cash (debt only)</option>
              {accounts.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}
            </select>
          </Field>
        )}
        {!item && mode === "existing" && (
          <Field label="Start date"><input type="date" className={inputCls} value={form.start_date ?? ""} onChange={(e) => set({ start_date: e.target.value })} /></Field>
        )}
        <div className="grid grid-cols-2 gap-3">
          <Field label="Monthly installment"><input type="number" min="0" step="any" className={inputCls} value={form.monthly_payment ?? ""} onChange={(e) => set({ monthly_payment: e.target.value })} /></Field>
          <Field label="Due day (1–31)"><input type="number" min="1" max="31" className={inputCls} value={form.due_day ?? ""} onChange={(e) => set({ due_day: e.target.value })} /></Field>
          <Field label="Interest % per year (info)"><input type="number" min="0" step="any" className={inputCls} value={form.interest_percent ?? ""} onChange={(e) => set({ interest_percent: e.target.value })} /></Field>
          <Field label="Term in months (optional)"><input type="number" min="1" className={inputCls} value={form.term_months ?? ""} onChange={(e) => set({ term_months: e.target.value })} /></Field>
        </div>
        <Field label="Note (optional)"><input className={inputCls} value={form.note ?? ""} maxLength={255} onChange={(e) => set({ note: e.target.value })} /></Field>
      </div>
    </Modal>
  );
}

/* ------------------------------------------------------------ pay installment */
function PayModal({ dialog, onClose, onSaved, accounts }) {
  const toast = useToast();
  const loan = dialog?.loan;
  const [form, setForm] = useState({});
  const [error, setError] = useState(null);
  useEffect(() => {
    if (!dialog) return;
    setError(null);
    setForm({ account_id: accounts[0]?.id ?? "", principal: loan.monthly_payment || "", interest: 0, date: todayISO(), note: "" });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [dialog]);
  const set = (patch) => setForm((f) => ({ ...f, ...patch }));
  const total = Number(form.principal || 0) + Number(form.interest || 0);

  const save = async () => {
    try {
      await api.post(`/loans/${loan.id}/pay`, {
        account_id: Number(form.account_id), principal: Number(form.principal || 0),
        interest: Number(form.interest || 0), date: form.date, note: form.note,
      });
      toast("Payment recorded");
      onSaved();
      onClose();
    } catch (e) {
      setError(errMsg(e));
    }
  };

  return (
    <Modal open={!!dialog} onClose={onClose} title={loan ? `Pay ${loan.name}` : ""}
      footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button onClick={save}>Record payment</Button></>}>
      {loan && (
        <div className="space-y-4">
          <ErrorBox message={error} />
          <p className="text-sm text-slate-500">
            Your installment has two parts. The <strong>principal</strong> lowers the debt. The <strong>interest</strong> is a real cost, so it is recorded as an expense (category “Loan Interest”).
          </p>
          <Field label="Pay from account">
            <select className={inputCls} value={form.account_id ?? ""} onChange={(e) => set({ account_id: e.target.value })}>
              <option value="">Choose an account</option>
              {accounts.map((a) => <option key={a.id} value={a.id}>{a.name} ({idr(a.balance)})</option>)}
            </select>
          </Field>
          <div className="grid grid-cols-2 gap-3">
            <Field label="Principal (reduces debt)" hint={`Still owed ${idr(loan.owed)}`}><input type="number" min="0" step="any" className={inputCls} value={form.principal ?? ""} onChange={(e) => set({ principal: e.target.value })} /></Field>
            <Field label="Interest / fees"><input type="number" min="0" step="any" className={inputCls} value={form.interest ?? ""} onChange={(e) => set({ interest: e.target.value })} /></Field>
            <Field label="Date"><input type="date" className={inputCls} value={form.date ?? ""} onChange={(e) => set({ date: e.target.value })} /></Field>
            <Field label="Total leaving your account"><div className="tabular rounded-lg bg-slate-50 px-3 py-2 text-sm font-semibold">{idr(total)}</div></Field>
          </div>
          <Field label="Note (optional)"><input className={inputCls} value={form.note ?? ""} maxLength={255} onChange={(e) => set({ note: e.target.value })} /></Field>
        </div>
      )}
    </Modal>
  );
}

/* ------------------------------------------------------------ borrow more */
function BorrowModal({ dialog, onClose, onSaved, accounts }) {
  const toast = useToast();
  const loan = dialog?.loan;
  const [form, setForm] = useState({});
  const [error, setError] = useState(null);
  useEffect(() => {
    if (!dialog) return;
    setError(null);
    setForm({ account_id: accounts[0]?.id ?? "", amount: "", date: todayISO(), note: "" });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [dialog]);
  const set = (patch) => setForm((f) => ({ ...f, ...patch }));
  const save = async () => {
    try {
      await api.post(`/loans/${loan.id}/borrow`, { account_id: Number(form.account_id), amount: Number(form.amount), date: form.date, note: form.note });
      toast("Recorded");
      onSaved();
      onClose();
    } catch (e) {
      setError(errMsg(e));
    }
  };
  return (
    <Modal open={!!dialog} onClose={onClose} title={loan ? `Borrow more: ${loan.name}` : ""}
      footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button onClick={save}>Save</Button></>}>
      {loan && (
        <div className="space-y-4">
          <ErrorBox message={error} />
          <Field label="Money arrived in account">
            <select className={inputCls} value={form.account_id ?? ""} onChange={(e) => set({ account_id: e.target.value })}>
              <option value="">Choose an account</option>
              {accounts.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}
            </select>
          </Field>
          <div className="grid grid-cols-2 gap-3">
            <Field label="Amount"><input type="number" min="0" step="any" className={inputCls} value={form.amount ?? ""} onChange={(e) => set({ amount: e.target.value })} /></Field>
            <Field label="Date"><input type="date" className={inputCls} value={form.date ?? ""} onChange={(e) => set({ date: e.target.value })} /></Field>
          </div>
          <Field label="Note (optional)"><input className={inputCls} value={form.note ?? ""} maxLength={255} onChange={(e) => set({ note: e.target.value })} /></Field>
        </div>
      )}
    </Modal>
  );
}

/* ------------------------------------------------------------ payment history */
function HistoryModal({ loan, onClose, onChanged }) {
  const toast = useToast();
  const { data, loading, reload } = useFetch(() => (loan ? api.get(`/loans/${loan.id}/payments`).then((r) => r.data) : Promise.resolve(null)), [loan?.id]);
  const remove = async (p) => {
    if (!window.confirm(`Delete the payment of ${idr(p.total)} on ${fmtDate(p.pay_date)}? The debt goes back up.`)) return;
    try {
      await api.delete(`/loans/payments/${p.id}`);
      toast("Payment deleted");
      reload();
      onChanged();
    } catch (e) {
      toast(errMsg(e), "error");
    }
  };
  return (
    <Modal open={!!loan} onClose={onClose} title={loan ? `Payments: ${loan.name}` : ""} footer={<Button variant="secondary" onClick={onClose}>Close</Button>}>
      {loading && !data ? <Spinner /> : data && (data.items.length === 0 ? <EmptyState>No payments yet.</EmptyState> : (
        <ul className="divide-y divide-slate-100 text-sm">
          {data.items.map((p) => (
            <li key={p.id} className="flex items-center justify-between py-2">
              <div>
                <div className="font-medium">{fmtDate(p.pay_date)}</div>
                <div className="text-xs text-slate-500">Principal {idr(p.principal)} · Interest {idr(p.interest)}</div>
              </div>
              <div className="flex items-center gap-2">
                <span className="tabular font-semibold">{idr(p.total)}</span>
                <Button size="sm" variant="ghost" className="text-red-600" onClick={() => remove(p)}>Delete</Button>
              </div>
            </li>
          ))}
        </ul>
      ))}
    </Modal>
  );
}

/* ------------------------------------------------------------ page */
export default function Debts() {
  const toast = useToast();
  const list = useFetch(() => api.get("/loans/", { params: { include_hidden: 1 } }).then((r) => r.data), []);
  const [showHidden, setShowHidden] = useState(false);
  const accountsReq = useFetch(() => api.get("/accounts/").then((r) => r.data.items.filter((a) => !["credit_card", "loan"].includes(a.type) && a.currency === r.data.base_currency)), []);
  const assetsReq = useFetch(() => api.get("/assets/").then((r) => (r.data.items || []).filter((a) => a.currency === r.data.base_currency)), []);
  const [formDlg, setFormDlg] = useState(null);
  const [payDlg, setPayDlg] = useState(null);
  const [borrowDlg, setBorrowDlg] = useState(null);
  const [history, setHistory] = useState(null);
  const accounts = accountsReq.data || [];
  const data = list.data;
  const refresh = () => { list.reload(); accountsReq.reload(); assetsReq.reload(); };

  const unhide = async (l) => {
    try {
      await api.post(`/loans/${l.id}/restore`);
      toast("Debt is visible again");
      refresh();
    } catch (e) {
      toast(errMsg(e), "error");
    }
  };
  const hiddenCount = data ? data.items.filter((l) => l.is_hidden).length : 0;
  const shown = data ? data.items.filter((l) => !l.is_hidden || showHidden) : [];

  const hide = async (l) => {
    if (!window.confirm(`Hide "${l.name}"? Its history is kept.`)) return;
    try {
      await api.delete(`/loans/${l.id}`);
      toast("Debt hidden");
      refresh();
    } catch (e) {
      toast(errMsg(e), "error");
    }
  };

  return (
    <>
      <PageHeader
        title="Debts"
        subtitle="Loans and money you owe. Net worth already subtracts what you owe."
        actions={<><ShowHidden checked={showHidden} onChange={setShowHidden} count={hiddenCount} /><Button onClick={() => setFormDlg({})} disabled={!accountsReq.data}>+ Add debt</Button></>}
      />
      <ErrorBox message={list.error} />
      {list.loading && !data ? <Spinner /> : data && (
        <>
          <div className="mb-4 grid grid-cols-2 gap-3 lg:grid-cols-3">
            <StatCard label="Total owed" value={idr(data.totals.owed)} tone="red" />
            <StatCard label="Monthly installments" value={idr(data.totals.monthly)} />
            <StatCard label="Interest paid so far" value={idr(data.totals.interest_paid)} />
          </div>

          {shown.length === 0 ? (
            <Card>
              <EmptyState>
                No debts yet. Press <strong>+ Add debt</strong>. Each debt is its own account; record repayments with <strong>Pay</strong>.
              </EmptyState>
            </Card>
          ) : (
            <div className="grid gap-3 lg:grid-cols-2">
              {shown.map((l) => (
                <Card key={l.id} className={l.is_closed || l.is_hidden ? "opacity-70" : ""}>
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <div className="font-semibold">{l.name}{l.is_hidden && <span className="ml-2 text-xs font-normal text-slate-400">(hidden)</span>}</div>
                      <div className="text-xs text-slate-500">
                        {l.debt_type === "asset" ? <Badge tone="indigo">Asset: {l.asset_name || "—"}</Badge> : <Badge tone="blue">Cash loan</Badge>}{" "}
                        {l.lender || "—"}{l.interest_percent > 0 ? ` · ${pct(l.interest_percent, 2)} / year` : ""}</div>
                    </div>
                    {l.is_closed ? <Badge tone="green">paid off</Badge> : l.paid_this_month ? <Badge tone="green">paid this month</Badge> : l.next_due_date && <Badge tone="amber">next {fmtDate(l.next_due_date)}</Badge>}
                  </div>
                  <div className="mt-3 flex items-end justify-between">
                    <div>
                      <div className="text-xs uppercase text-slate-500">Still owed</div>
                      <div className="tabular text-xl font-bold text-red-600">{idr(l.owed)}</div>
                    </div>
                    <div className="text-right text-xs text-slate-500">
                      Borrowed {idr(l.original_amount)}<br />Installment {idr(l.monthly_payment)} (day {l.due_day})
                    </div>
                  </div>
                  <div className="mt-2"><ProgressBar value={Number(l.progress_percent)} status="ok" /></div>
                  <div className="mt-1 flex justify-between text-xs text-slate-500">
                    <span>{pct(l.progress_percent, 0)} repaid · interest paid {idr(l.interest_paid)}</span>
                    {l.months_left && <span>≈ {l.months_left} installments left</span>}
                  </div>
                  <div className="mt-3 flex flex-wrap gap-1">
                    {l.is_hidden ? <Button size="sm" onClick={() => unhide(l)}>Unhide</Button> : <Button size="sm" disabled={l.is_closed} onClick={() => setPayDlg({ loan: l })}>Pay</Button>}
                    {l.debt_type !== "asset" && <Button size="sm" variant="secondary" onClick={() => setBorrowDlg({ loan: l })}>Borrow more</Button>}
                    <Button size="sm" variant="ghost" onClick={() => setHistory(l)}>Payments ({l.payments_count})</Button>
                    <Button size="sm" variant="ghost" onClick={() => setFormDlg({ item: l })}>Edit</Button>
                    {l.is_closed && !l.is_hidden && <Button size="sm" variant="ghost" className="text-red-600" onClick={() => hide(l)}>Hide</Button>}
                  </div>
                </Card>
              ))}
            </div>
          )}
        </>
      )}

      <LoanForm dialog={formDlg} onClose={() => setFormDlg(null)} onSaved={refresh} accounts={accounts} assets={assetsReq.data || []} />
      <PayModal dialog={payDlg} onClose={() => setPayDlg(null)} onSaved={refresh} accounts={accounts} />
      <BorrowModal dialog={borrowDlg} onClose={() => setBorrowDlg(null)} onSaved={refresh} accounts={accounts} />
      <HistoryModal loan={history} onClose={() => setHistory(null)} onChanged={refresh} />
    </>
  );
}
