import { useState } from "react";
import CategorySelect from "../components/CategorySelect.jsx";
import { Badge, Button, Card, EmptyState, ErrorBox, Field, Modal, PageHeader, Spinner, StatCard, inputCls, useToast } from "../components/ui.jsx";
import { api, errMsg } from "../lib/api";
import { MONTHS, fmtDate, idr, todayISO } from "../lib/format";
import { useFetch } from "../lib/hooks";

const blank = () => ({
  name: "", kind: "expense", category_id: null, account_id: "", to_account_id: "", amount: "", frequency: "monthly",
  day_of_month: 1, month_of_year: 1, start_date: todayISO(), end_date: "", auto_post: false, is_active: true,
});

const STATUS = { overdue: ["red", "Overdue"], due_soon: ["amber", "Due soon"], scheduled: ["slate", "Scheduled"] };

export default function FixedExpenses() {
  const toast = useToast();
  const list = useFetch(() => api.get("/recurring/").then((r) => r.data), []);
  const lookups = useFetch(async () => {
    const [accounts, expense, income] = await Promise.all([
      api.get("/accounts/"), api.get("/categories/", { params: { kind: "expense" } }), api.get("/categories/", { params: { kind: "income" } }),
    ]);
    return { accounts: accounts.data.items, expense: expense.data, income: income.data };
  }, []);

  const [dialog, setDialog] = useState(null); // {item?}
  const [form, setForm] = useState(blank());
  const [formError, setFormError] = useState(null);
  const set = (patch) => setForm((f) => ({ ...f, ...patch }));

  const open = (item) => {
    setDialog({ item });
    setFormError(null);
    setForm(
      item
        ? { ...blank(), ...item, end_date: item.end_date || "", month_of_year: item.month_of_year || 1 }
        : { ...blank(), account_id: lookups.data?.accounts[0]?.id ?? "" }
    );
  };

  const save = async () => {
    try {
      const body = {
        name: form.name, kind: form.kind, category_id: isTransfer ? null : form.category_id, account_id: Number(form.account_id),
        to_account_id: isTransfer ? Number(form.to_account_id) : null,
        amount: Number(form.amount), frequency: form.frequency, day_of_month: Number(form.day_of_month),
        month_of_year: form.frequency === "yearly" ? Number(form.month_of_year) : null,
        start_date: form.start_date, end_date: form.end_date || null, auto_post: form.auto_post,
      };
      if (dialog.item) await api.put(`/recurring/${dialog.item.id}`, { ...body, is_active: form.is_active });
      else await api.post("/recurring/", body);
      toast("Recurring item saved");
      setDialog(null);
      list.reload();
    } catch (e) {
      setFormError(errMsg(e));
    }
  };

  const action = async (fn, message) => {
    try {
      await fn();
      toast(message);
      list.reload();
    } catch (e) {
      toast(errMsg(e), "error");
    }
  };

  const L = lookups.data;
  const data = list.data;
  const isTransfer = form.kind === "transfer";
  const tree = L ? (form.kind === "income" ? L.income : L.expense) : [];
  const active = data?.items.filter((i) => i.is_active) || [];
  const stopped = data?.items.filter((i) => !i.is_active) || [];

  const row = (i) => (
    <li key={i.id} className={`flex flex-wrap items-center justify-between gap-3 px-4 py-3 ${i.is_active ? "" : "opacity-60"}`}>
      <div className="min-w-0">
        <div className="flex flex-wrap items-center gap-2">
          <span className="font-medium">{i.name}</span>
          <Badge tone={i.kind === "income" ? "green" : i.kind === "transfer" ? "indigo" : "slate"}>{i.kind}</Badge>
          {i.is_active && <Badge tone={STATUS[i.status][0]}>{STATUS[i.status][1]}</Badge>}
          {i.auto_post && i.is_active && <Badge tone="indigo">auto-post</Badge>}
        </div>
        <div className="text-xs text-slate-500">
          {i.frequency === "monthly" ? `Every month on day ${i.day_of_month}` : `Every year on ${i.day_of_month} ${MONTHS[i.month_of_year - 1]}`}
          {" · "}{i.kind === "transfer" ? `${i.account_name} → ${i.to_account_name}` : `${i.category_name} · ${i.account_name}`}
          {i.is_active && <> · next {fmtDate(i.next_due_date)}</>}
        </div>
      </div>
      <div className="flex items-center gap-2">
        <span className="tabular font-semibold">{idr(i.amount)}</span>
        {i.is_active && (
          <>
            <Button size="sm" onClick={() => action(() => api.post(`/recurring/${i.id}/post`), `${i.name} recorded`)}>
              {i.kind === "income" ? "Receive" : i.kind === "transfer" ? "Transfer now" : "Pay now"}
            </Button>
            <Button size="sm" variant="secondary" onClick={() => action(() => api.post(`/recurring/${i.id}/skip`), "Skipped to the next date")}>Skip</Button>
          </>
        )}
        {!i.is_active && (
          <Button size="sm" variant="secondary" onClick={() => action(() => api.put(`/recurring/${i.id}`, { is_active: true }), `${i.name} resumed`)}>Resume</Button>
        )}
        <Button size="sm" variant="ghost" onClick={() => open(i)}>Edit</Button>
        {i.is_active && (
          <Button
            size="sm" variant="ghost" className="text-red-600"
            onClick={() => window.confirm(`Stop "${i.name}"? Transactions already posted are kept.`) && action(() => api.delete(`/recurring/${i.id}`), "Stopped")}
          >
            Stop
          </Button>
        )}
      </div>
    </li>
  );

  return (
    <>
      <PageHeader
        title="Recurring"
        subtitle="Monthly and yearly bills, income and fixed transfers (saving, lending, loan payments). Auto-post items are recorded for you when the app is opened on or after the due date."
        actions={<Button onClick={() => open(null)} disabled={!L}>+ Add recurring item</Button>}
      />
      <ErrorBox message={list.error} />
      {list.loading && !data ? <Spinner /> : data && (
        <>
          <div className="mb-4 grid grid-cols-2 gap-3 sm:grid-cols-3">
            <StatCard label="Fixed expenses per month" value={idr(data.monthly_equivalent)} sub="yearly bills spread over 12 months" tone="red" />
            <StatCard label="Fixed expenses per year" value={idr(data.yearly_equivalent)} />
          </div>
          <Card className="p-0">
            {active.length === 0 ? <EmptyState>No fixed items yet. Add your rent, internet, insurance, taxes…</EmptyState> : <ul className="divide-y divide-slate-100">{active.map(row)}</ul>}
          </Card>
          {stopped.length > 0 && (
            <>
              <h2 className="mb-2 mt-6 text-sm font-semibold text-slate-500">Stopped (press Resume to switch back on)</h2>
              <Card className="p-0"><ul className="divide-y divide-slate-100">{stopped.map(row)}</ul></Card>
            </>
          )}
        </>
      )}

      <Modal
        open={!!dialog}
        onClose={() => setDialog(null)}
        title={dialog?.item ? "Edit recurring item" : "New recurring item"}
        footer={<><Button variant="secondary" onClick={() => setDialog(null)}>Cancel</Button><Button onClick={save}>Save</Button></>}
      >
        <div className="space-y-4">
          <ErrorBox message={formError} />
          <div className="grid grid-cols-2 gap-3">
            <Field label="Name"><input className={inputCls} value={form.name} maxLength={100} autoFocus onChange={(e) => set({ name: e.target.value })} /></Field>
            <Field label="Type">
              <select className={inputCls} value={form.kind} onChange={(e) => set({ kind: e.target.value, category_id: null })}>
                <option value="expense">Expense</option>
                <option value="income">Income</option>
                <option value="transfer">Transfer (lending, saving, loan payment…)</option>
              </select>
            </Field>
          </div>
          {!isTransfer && <Field label="Category"><CategorySelect tree={tree} value={form.category_id} onChange={(id) => set({ category_id: id })} /></Field>}
          {isTransfer && (
            <p className="rounded-lg bg-indigo-50 p-3 text-xs text-indigo-800">
              A transfer moves money between your accounts and is <strong>not an expense</strong>. Examples: monthly money to your sister (destination = an account of type
              “Money I lent”), saving to a savings account, a loan installment (destination = the debt account on the Debts page, if you only pay principal).
            </p>
          )}
          <div className="grid grid-cols-2 gap-3">
            <Field label="Amount"><input type="number" min="0" step="any" className={inputCls} value={form.amount} onChange={(e) => set({ amount: e.target.value })} /></Field>
            <Field label={isTransfer ? "From account" : "Account"}>
              <select className={inputCls} value={form.account_id} onChange={(e) => set({ account_id: e.target.value })}>
                <option value="">Choose an account</option>
                {(L?.accounts || []).map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}
              </select>
            </Field>
          </div>
          {isTransfer && (
            <Field label="To account">
              <select className={inputCls} value={form.to_account_id} onChange={(e) => set({ to_account_id: e.target.value })}>
                <option value="">Choose an account</option>
                {(L?.accounts || []).filter((a) => String(a.id) !== String(form.account_id)).map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}
              </select>
            </Field>
          )}
          <div className="grid grid-cols-2 gap-3">
            <Field label="Repeats">
              <select className={inputCls} value={form.frequency} onChange={(e) => set({ frequency: e.target.value })}>
                <option value="monthly">Every month</option>
                <option value="yearly">Every year</option>
              </select>
            </Field>
            <Field label="Day of month" hint="31 becomes the last day in shorter months">
              <input type="number" min="1" max="31" className={inputCls} value={form.day_of_month} onChange={(e) => set({ day_of_month: e.target.value })} />
            </Field>
          </div>
          {form.frequency === "yearly" && (
            <Field label="Month">
              <select className={inputCls} value={form.month_of_year} onChange={(e) => set({ month_of_year: e.target.value })}>
                {MONTHS.map((m, i) => <option key={m} value={i + 1}>{m}</option>)}
              </select>
            </Field>
          )}
          <div className="grid grid-cols-2 gap-3">
            <Field label="Start date" hint="The first due date is this day or later. Old dates are never back-posted.">
              <input type="date" className={inputCls} value={form.start_date} onChange={(e) => set({ start_date: e.target.value })} />
            </Field>
            <Field label="End date (optional)">
              <input type="date" className={inputCls} value={form.end_date} onChange={(e) => set({ end_date: e.target.value })} />
            </Field>
          </div>
          <label className="flex items-start gap-2 text-sm">
            <input type="checkbox" className="mt-1" checked={form.auto_post} onChange={(e) => set({ auto_post: e.target.checked })} />
            <span>Post automatically when due<span className="block text-xs text-slate-400">Off = it only reminds you and you press "Pay now".</span></span>
          </label>
          {dialog?.item && (
            <label className="flex items-center gap-2 text-sm">
              <input type="checkbox" checked={form.is_active} onChange={(e) => set({ is_active: e.target.checked })} /> Active
            </label>
          )}
        </div>
      </Modal>
    </>
  );
}
