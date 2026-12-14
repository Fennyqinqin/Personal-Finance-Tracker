import { useEffect, useState } from "react";
import { Badge, Button, Card, EmptyState, ErrorBox, Field, Modal, PageHeader, ProgressBar, ShowHidden, Spinner, inputCls, useToast } from "../components/ui.jsx";
import { api, errMsg } from "../lib/api";
import { fmtDate, idr, todayISO } from "../lib/format";
import { useFetch } from "../lib/hooks";

export const GOAL_STATUS = {
  done: ["Reached", "green"],
  on_track: ["On track", "green"],
  behind: ["Behind plan", "amber"],
  overdue: ["Past target date", "red"],
  open: ["No target date", "slate"],
};

export function GoalProgress({ g }) {
  const [label, tone] = GOAL_STATUS[g.status] || GOAL_STATUS.open;
  const bar = g.status === "done" || g.status === "on_track" ? "ok" : g.status === "behind" ? "warn" : g.status === "overdue" ? "over" : "ok";
  return (
    <>
      <div className="mb-1 flex items-center justify-between text-sm">
        <span className="tabular font-semibold">{idr(g.saved)} <span className="font-normal text-slate-400">of {idr(g.target_amount)}</span></span>
        <Badge tone={tone}>{label}</Badge>
      </div>
      <ProgressBar value={g.percent} status={bar} />
      <div className="mt-1 text-xs text-slate-500">
        {g.percent.toFixed(g.percent < 10 ? 1 : 0)}% · {g.status === "done" ? "target reached" : `${idr(g.remaining)} to go`}
        {g.target_date && g.status !== "done" && ` · by ${fmtDate(g.target_date)}`}
      </div>
    </>
  );
}

function GoalForm({ dialog, onClose, onSaved, accounts, assets }) {
  const item = dialog?.item;
  const [form, setForm] = useState({});
  const [error, setError] = useState(null);
  const set = (patch) => setForm((f) => ({ ...f, ...patch }));

  useEffect(() => {
    if (!dialog) return;
    setError(null);
    setForm(item
      ? { name: item.name, target_amount: item.target_amount, target_date: item.target_date || "", account_id: item.account_id ?? "", asset_id: item.asset_id ?? "", saved_manual: item.saved_manual, note: item.note || "" }
      : { name: "", target_amount: "", target_date: "", account_id: "", asset_id: "", saved_manual: "", note: "", start_date: todayISO() });
  }, [dialog]);

  const save = async () => {
    setError(null);
    const body = {
      name: form.name, target_amount: Number(form.target_amount), target_date: form.target_date || null,
      account_id: form.account_id ? Number(form.account_id) : null, asset_id: form.asset_id ? Number(form.asset_id) : null,
      saved_manual: Number(form.saved_manual || 0), note: form.note,
    };
    try {
      if (item) await api.put(`/goals/${item.id}`, body);
      else await api.post("/goals/", { ...body, start_date: form.start_date });
      onSaved();
      onClose();
    } catch (e) {
      setError(errMsg(e));
    }
  };

  return (
    <Modal open={!!dialog} onClose={onClose} title={item ? "Edit goal" : "New savings goal"}
      footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button onClick={save}>Save</Button></>}>
      <div className="space-y-4">
        <ErrorBox message={error} />
        <Field label="Goal name"><input className={inputCls} value={form.name ?? ""} onChange={(e) => set({ name: e.target.value })} placeholder="Emergency fund, Hajj, New motorbike…" /></Field>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Target amount"><input type="number" min="0" step="any" className={inputCls} value={form.target_amount ?? ""} onChange={(e) => set({ target_amount: e.target.value })} /></Field>
          <Field label="Target date (optional)"><input type="date" className={inputCls} value={form.target_date ?? ""} onChange={(e) => set({ target_date: e.target.value })} /></Field>
        </div>
        <Field label="Saved by hand so far" hint="Money you set aside outside the app. Use “Add savings” later to increase it.">
          <input type="number" min="0" step="any" className={inputCls} value={form.saved_manual ?? ""} onChange={(e) => set({ saved_manual: e.target.value })} />
        </Field>
        <Field label="Count the balance of this account (optional)" hint="Only pick an account that is kept just for this goal.">
          <select className={inputCls} value={form.account_id ?? ""} onChange={(e) => set({ account_id: e.target.value })}>
            <option value="">None</option>
            {accounts.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}
          </select>
        </Field>
        <Field label="Count the value of this asset (optional)" hint="For example gold or a mutual fund you hold for this goal.">
          <select className={inputCls} value={form.asset_id ?? ""} onChange={(e) => set({ asset_id: e.target.value })}>
            <option value="">None</option>
            {assets.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}
          </select>
        </Field>
        <Field label="Note"><input className={inputCls} value={form.note ?? ""} onChange={(e) => set({ note: e.target.value })} /></Field>
      </div>
    </Modal>
  );
}

function AddSavingModal({ dialog, onClose, onSaved }) {
  const goal = dialog?.goal;
  const [amount, setAmount] = useState("");
  const [error, setError] = useState(null);
  useEffect(() => { setAmount(""); setError(null); }, [dialog]);
  const save = async () => {
    try {
      await api.post(`/goals/${goal.id}/add`, { amount: Number(amount) });
      onSaved();
      onClose();
    } catch (e) {
      setError(errMsg(e));
    }
  };
  return (
    <Modal open={!!dialog} onClose={onClose} title={goal ? `Add savings: ${goal.name}` : ""}
      footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button onClick={save} disabled={!amount}>Save</Button></>}>
      <div className="space-y-4">
        <ErrorBox message={error} />
        <p className="text-sm text-slate-500">This adds to the amount saved by hand. It does not move money between accounts. Use a negative number to take some out.</p>
        <Field label="Amount"><input type="number" step="any" autoFocus className={inputCls} value={amount} onChange={(e) => setAmount(e.target.value)} /></Field>
      </div>
    </Modal>
  );
}

export default function Goals() {
  const toast = useToast();
  const [showHidden, setShowHidden] = useState(false);
  const list = useFetch(() => api.get("/goals/", { params: { include_hidden: showHidden ? 1 : 0 } }).then((r) => r.data), [showHidden]);
  const accountsReq = useFetch(() => api.get("/accounts/").then((r) => r.data.items.filter((a) => !["credit_card", "loan"].includes(a.type) && a.currency === r.data.base_currency)), []);
  const assetsReq = useFetch(() => api.get("/assets/").then((r) => (r.data.items || []).filter((a) => a.currency === r.data.base_currency)), []);
  const [formDlg, setFormDlg] = useState(null);
  const [addDlg, setAddDlg] = useState(null);

  const act = async (fn, msg) => {
    try { await fn(); toast(msg); list.reload(); } catch (e) { toast(errMsg(e), "error"); }
  };

  const data = list.data;
  const items = data?.items || [];
  const hiddenCount = items.filter((g) => !g.is_active).length;
  return (
    <>
      <PageHeader title="Savings goals" subtitle="Set a target, see your progress and how much to save each month"
        actions={<Button onClick={() => setFormDlg({})}>+ New goal</Button>} />
      <ErrorBox message={list.error} />
      {list.loading && !data ? <Spinner /> : data && (
        <>
          {items.some((g) => g.is_active) && (
            <div className="mb-4 grid gap-3 sm:grid-cols-3">
              <Card><div className="text-xs text-slate-500">Saved for goals</div><div className="tabular text-lg font-bold">{idr(data.totals.saved)}</div></Card>
              <Card><div className="text-xs text-slate-500">Total target</div><div className="tabular text-lg font-bold">{idr(data.totals.target)}</div></Card>
              <Card><div className="text-xs text-slate-500">To save per month (all goals with a date)</div><div className="tabular text-lg font-bold">{idr(data.totals.monthly_needed)}</div></Card>
            </div>
          )}
          <div className="mb-3"><ShowHidden checked={showHidden} onChange={setShowHidden} count={hiddenCount} /></div>
          {items.length === 0 ? <EmptyState>No goals yet. Press “+ New goal”.</EmptyState> : (
            <div className="grid gap-4 md:grid-cols-2">
              {items.map((g) => (
                <Card key={g.id} className={g.is_active ? "" : "opacity-60"}>
                  <div className="mb-2 flex items-start justify-between gap-2">
                    <div>
                      <div className="font-semibold text-slate-800">{g.name} {!g.is_active && <Badge>hidden</Badge>}</div>
                      <div className="text-xs text-slate-500">
                        {[g.account_name && `Account: ${g.account_name}`, g.asset_name && `Asset: ${g.asset_name}`, g.saved_manual > 0 && `By hand: ${idr(g.saved_manual)}`].filter(Boolean).join(" · ") || g.note || "Saved by hand"}
                      </div>
                    </div>
                  </div>
                  <GoalProgress g={g} />
                  {g.monthly_needed != null && g.status !== "done" && (
                    <div className="mt-2 rounded-lg bg-slate-50 px-3 py-2 text-sm">
                      Save <strong>{idr(g.monthly_needed)}</strong> per month for {g.months_left} month{g.months_left > 1 ? "s" : ""} to reach it.
                    </div>
                  )}
                  <div className="mt-3 flex flex-wrap gap-2">
                    {g.is_active ? (
                      <>
                        <Button size="sm" variant="secondary" onClick={() => setAddDlg({ goal: g })}>Add savings</Button>
                        <Button size="sm" variant="secondary" onClick={() => setFormDlg({ item: g })}>Edit</Button>
                        <Button size="sm" variant="ghost" onClick={() => window.confirm(`Hide the goal "${g.name}"?`) && act(() => api.delete(`/goals/${g.id}`), "Goal hidden")}>Hide</Button>
                      </>
                    ) : (
                      <Button size="sm" variant="secondary" onClick={() => act(() => api.post(`/goals/${g.id}/restore`), "Goal restored")}>Unhide</Button>
                    )}
                  </div>
                </Card>
              ))}
            </div>
          )}
        </>
      )}
      <GoalForm dialog={formDlg} onClose={() => setFormDlg(null)} onSaved={list.reload} accounts={accountsReq.data || []} assets={assetsReq.data || []} />
      <AddSavingModal dialog={addDlg} onClose={() => setAddDlg(null)} onSaved={list.reload} />
    </>
  );
}
