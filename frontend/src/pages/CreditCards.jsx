import { useEffect, useState } from "react";
import { Badge, Button, Card, EmptyState, ErrorBox, Field, Modal, PageHeader, ProgressBar, ShowHidden, Spinner, StatCard, inputCls, useToast } from "../components/ui.jsx";
import { api, errMsg } from "../lib/api";
import { fmtDate, idr, money, pct, todayISO } from "../lib/format";
import { useFetch } from "../lib/hooks";

const STATUS = {
  open: ["slate", "Statement still open"],
  paid: ["green", "Nothing to pay"],
  upcoming: ["blue", "Upcoming"],
  due_soon: ["amber", "Due soon"],
  overdue: ["red", "Overdue"],
};
const utilStatus = (p) => (p >= 100 ? "over" : p >= 80 ? "warn" : "ok");

/* ------------------------------------------------------------ add / edit a card */
function CardForm({ dialog, onClose, onSaved }) {
  const toast = useToast();
  const item = dialog?.item;
  const [form, setForm] = useState({});
  const [error, setError] = useState(null);

  useEffect(() => {
    if (!dialog) return;
    setError(null);
    setForm(
      item
        ? {
            name: item.name, credit_limit: item.credit_limit, statement_day: item.statement_day,
            due_day: item.due_day, min_payment_percent: item.min_payment_percent, opening_debt: item.opening_debt,
          }
        : { name: "", credit_limit: "", statement_day: 25, due_day: 10, min_payment_percent: 10, opening_debt: 0 }
    );
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [dialog]);
  const set = (patch) => setForm((f) => ({ ...f, ...patch }));

  const save = async () => {
    try {
      const body = {
        name: form.name, credit_limit: Number(form.credit_limit), statement_day: Number(form.statement_day),
        due_day: Number(form.due_day), min_payment_percent: Number(form.min_payment_percent),
        opening_debt: Number(form.opening_debt || 0),
      };
      if (item) await api.put(`/cards/${item.id}`, body);
      else await api.post("/cards/", body);
      toast("Credit card saved");
      onSaved();
      onClose();
    } catch (e) {
      setError(errMsg(e));
    }
  };

  return (
    <Modal open={!!dialog} onClose={onClose} title={item ? "Edit credit card" : "New credit card"}
      footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button onClick={save}>Save</Button></>}>
      <div className="space-y-4">
        <ErrorBox message={error} />
        <Field label="Card name"><input className={inputCls} value={form.name || ""} maxLength={100} autoFocus onChange={(e) => set({ name: e.target.value })} placeholder="e.g. BCA Visa" /></Field>
        <Field label="Credit limit"><input type="number" min="0" step="any" className={inputCls} value={form.credit_limit ?? ""} onChange={(e) => set({ credit_limit: e.target.value })} /></Field>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Statement day" hint="The day the bank closes your bill each month">
            <input type="number" min="1" max="31" className={inputCls} value={form.statement_day ?? ""} onChange={(e) => set({ statement_day: e.target.value })} />
          </Field>
          <Field label="Due day" hint="The day your payment must be made">
            <input type="number" min="1" max="31" className={inputCls} value={form.due_day ?? ""} onChange={(e) => set({ due_day: e.target.value })} />
          </Field>
        </div>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Minimum payment (%)"><input type="number" min="0" max="100" step="0.5" className={inputCls} value={form.min_payment_percent ?? ""} onChange={(e) => set({ min_payment_percent: e.target.value })} /></Field>
          <Field label="Amount you owe now" hint="Enter it as a positive number. It is what you owed BEFORE the first transaction you record here.">
            <input type="number" min="0" step="any" className={inputCls} value={form.opening_debt ?? ""} onChange={(e) => set({ opening_debt: e.target.value })} />
          </Field>
        </div>
      </div>
    </Modal>
  );
}

/* ------------------------------------------------------------ pay the card */
function PayModal({ dialog, onClose, onSaved, accounts }) {
  const toast = useToast();
  const card = dialog?.card;
  const [form, setForm] = useState({});
  const [error, setError] = useState(null);

  useEffect(() => {
    if (!dialog) return;
    setError(null);
    setForm({ account_id: accounts[0]?.id ?? "", amount: card.statement.amount_due || "", trx_date: todayISO() });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [dialog]);
  const set = (patch) => setForm((f) => ({ ...f, ...patch }));

  const save = async () => {
    try {
      await api.post("/transactions/", {
        type: "transfer", account_id: Number(form.account_id), to_account_id: card.account_id,
        amount: Number(form.amount), trx_date: form.trx_date, note: `Credit card payment: ${card.name}`,
      });
      toast("Payment recorded");
      onSaved();
      onClose();
    } catch (e) {
      setError(errMsg(e));
    }
  };

  return (
    <Modal open={!!dialog} onClose={onClose} title={card ? `Pay ${card.name}` : ""}
      footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button onClick={save}>Record payment</Button></>}>
      {card && (
        <div className="space-y-4">
          <ErrorBox message={error} />
          <div className="flex flex-wrap gap-2">
            <Button size="sm" variant="secondary" onClick={() => set({ amount: card.statement.amount_due })}>Full: {idr(card.statement.amount_due)}</Button>
            <Button size="sm" variant="secondary" onClick={() => set({ amount: card.statement.minimum_due })}>Minimum: {idr(card.statement.minimum_due)}</Button>
            <Button size="sm" variant="secondary" onClick={() => set({ amount: card.used })}>Everything owed: {idr(card.used)}</Button>
          </div>
          <Field label="Pay from account">
            <select className={inputCls} value={form.account_id ?? ""} onChange={(e) => set({ account_id: e.target.value })}>
              <option value="">Choose an account</option>
              {accounts.map((a) => <option key={a.id} value={a.id}>{a.name} ({money(a.balance, a.currency)})</option>)}
            </select>
          </Field>
          <div className="grid grid-cols-2 gap-3">
            <Field label="Amount"><input type="number" min="0" step="any" className={inputCls} value={form.amount ?? ""} onChange={(e) => set({ amount: e.target.value })} /></Field>
            <Field label="Date"><input type="date" className={inputCls} value={form.trx_date ?? ""} onChange={(e) => set({ trx_date: e.target.value })} /></Field>
          </div>
        </div>
      )}
    </Modal>
  );
}

/* ------------------------------------------------------------ split a purchase into installments */
const MONTH_CHOICES = [3, 6, 9, 12, 18, 24];

function SplitModal({ dialog, cards, onClose, onSaved }) {
  const toast = useToast();
  const [cardId, setCardId] = useState("");
  const [purchases, setPurchases] = useState([]);
  const [selected, setSelected] = useState(null);
  const [form, setForm] = useState({});
  const [preview, setPreview] = useState(null);
  const [previewError, setPreviewError] = useState(null);
  const [error, setError] = useState(null);
  const set = (patch) => setForm((f) => ({ ...f, ...patch }));

  // reset every time the dialog opens
  useEffect(() => {
    if (!dialog) return;
    setCardId(dialog.cardId ?? cards[0]?.id ?? "");
    setSelected(null);
    setPreview(null);
    setPreviewError(null);
    setError(null);
    setForm({ split_amount: "", months: 3, interest_percent: 0, admin_fee: 0, monthly_amount: "", start_date: todayISO(), description: "" });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [dialog]);

  // purchases of the chosen card
  useEffect(() => {
    if (!dialog || !cardId) return;
    setSelected(null);
    api.get("/cards/purchases", { params: { card_id: cardId } }).then((r) => setPurchases(r.data)).catch((e) => setError(errMsg(e)));
  }, [dialog, cardId]);

  const pick = (p) => {
    setSelected(p);
    set({ split_amount: p.amount, description: p.note || p.category_label || "", start_date: todayISO() > p.trx_date ? todayISO() : p.trx_date });
  };

  const body = () => ({
    transaction_id: selected.id, split_amount: Number(form.split_amount), months: Number(form.months),
    interest_percent: Number(form.interest_percent || 0), admin_fee: Number(form.admin_fee || 0),
    monthly_amount: form.monthly_amount === "" ? null : Number(form.monthly_amount),
    start_date: form.start_date, description: form.description,
  });

  // live preview (waits a moment after you stop typing)
  useEffect(() => {
    if (!dialog || !selected || !form.split_amount || Number(form.months) < 2) {
      setPreview(null);
      return undefined;
    }
    let alive = true;
    const timer = setTimeout(() => {
      api.post("/cards/installments/preview", body())
        .then((r) => alive && (setPreview(r.data), setPreviewError(null)))
        .catch((e) => alive && (setPreview(null), setPreviewError(errMsg(e))));
    }, 350);
    return () => { alive = false; clearTimeout(timer); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [dialog, selected, form.split_amount, form.months, form.interest_percent, form.admin_fee, form.monthly_amount, form.start_date]);

  const save = async () => {
    try {
      await api.post("/cards/installments", body());
      toast("Purchase split into installments");
      onSaved();
      onClose();
    } catch (e) {
      setError(errMsg(e));
    }
  };

  const usingQuote = form.monthly_amount !== "" && form.monthly_amount !== undefined;

  return (
    <Modal open={!!dialog} onClose={onClose} wide title="Split a purchase or cash advance into installments"
      footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button onClick={save} disabled={!preview}>Create installments</Button></>}>
      <div className="space-y-4">
        <ErrorBox message={error} />
        {cards.length > 1 && (
          <Field label="Card">
            <select className={inputCls} value={cardId} onChange={(e) => setCardId(Number(e.target.value))}>
              {cards.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
            </select>
          </Field>
        )}

        <div>
          <div className="mb-1 text-xs font-medium text-slate-600">1. Choose the purchase or cash advance</div>
          {purchases.length === 0 ? (
            <p className="rounded-lg bg-slate-50 p-3 text-sm text-slate-500">Nothing to split yet. Record a purchase (Transactions → Expense on this card) or a cash advance (Transactions → Transfer from this card to your bank account) first.</p>
          ) : (
            <ul className="max-h-48 divide-y divide-slate-100 overflow-y-auto rounded-lg border border-slate-200">
              {purchases.map((p) => (
                <li key={p.id}>
                  <button type="button" onClick={() => pick(p)} className={`flex w-full items-center justify-between gap-3 px-3 py-2 text-left text-sm hover:bg-slate-50 ${selected?.id === p.id ? "bg-indigo-50" : ""}`}>
                    <span className="min-w-0">
                      <span className="block truncate font-medium">{p.type === "transfer" && <Badge tone="amber">cash advance</Badge>} {p.note || p.category_label || "Purchase"}</span>
                      <span className="block text-xs text-slate-500">{fmtDate(p.trx_date)}{p.category_label ? ` · ${p.category_label}` : ""}</span>
                    </span>
                    <span className="tabular shrink-0 font-semibold">{idr(p.amount)}</span>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>

        {selected && (
          <>
            <div className="text-xs font-medium text-slate-600">2. How do you want to pay it?</div>
            <div className="grid grid-cols-2 gap-3">
              <Field label="Amount to split" hint={`Up to ${idr(selected.amount)}`}>
                <input type="number" min="0" step="any" className={inputCls} value={form.split_amount} onChange={(e) => set({ split_amount: e.target.value })} />
              </Field>
              <Field label="Split date" hint="The first installment lands on the next statement">
                <input type="date" className={inputCls} value={form.start_date} min={selected.trx_date} onChange={(e) => set({ start_date: e.target.value })} />
              </Field>
            </div>

            <div>
              <div className="mb-1 text-xs font-medium text-slate-600">Months</div>
              <div className="flex flex-wrap items-center gap-2">
                {MONTH_CHOICES.map((m) => (
                  <button key={m} type="button" onClick={() => set({ months: m })}
                    className={`rounded-lg border px-3 py-1.5 text-sm ${Number(form.months) === m ? "border-indigo-600 bg-indigo-600 text-white" : "border-slate-300 bg-white text-slate-700"}`}>
                    {m}x
                  </button>
                ))}
                <input type="number" min="2" max="60" className={`${inputCls} w-20`} value={form.months} onChange={(e) => set({ months: e.target.value })} aria-label="Custom months" />
              </div>
            </div>

            <div className="grid grid-cols-3 gap-3">
              <Field label="Interest % / month"><input type="number" min="0" step="0.01" className={inputCls} disabled={usingQuote} value={form.interest_percent} onChange={(e) => set({ interest_percent: e.target.value })} /></Field>
              <Field label="One-time fee"><input type="number" min="0" step="any" className={inputCls} disabled={usingQuote} value={form.admin_fee} onChange={(e) => set({ admin_fee: e.target.value })} /></Field>
              <Field label="Or: bank's monthly amount" hint="Overrides interest and fee">
                <input type="number" min="0" step="any" className={inputCls} value={form.monthly_amount} onChange={(e) => set({ monthly_amount: e.target.value })} placeholder="optional" />
              </Field>
            </div>

            <ErrorBox message={previewError} />
            {preview && (
              <div className="rounded-lg border border-indigo-100 bg-indigo-50/50 p-3 text-sm">
                <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                  <div><div className="text-xs text-slate-500">Split</div><div className="tabular font-semibold">{idr(preview.principal)}</div></div>
                  <div><div className="text-xs text-slate-500">Interest + fees</div><div className="tabular font-semibold">{idr(preview.fee_total)}</div></div>
                  <div><div className="text-xs text-slate-500">Total to pay</div><div className="tabular font-semibold">{idr(preview.total)}</div></div>
                  <div><div className="text-xs text-slate-500">Per month</div><div className="tabular text-base font-bold text-indigo-700">{idr(preview.monthly)}</div></div>
                </div>
                <table className="mt-3 w-full text-xs">
                  <thead className="text-left text-slate-500"><tr><th className="py-1">#</th><th>Statement closes</th><th>Pay by</th><th className="text-right">Amount</th></tr></thead>
                  <tbody className="divide-y divide-indigo-100">
                    {preview.schedule.map((s) => (
                      <tr key={s.k}><td className="py-1">{s.k}</td><td>{fmtDate(s.closing_date)}</td><td>{fmtDate(s.due_date)}</td><td className="tabular text-right">{idr(s.amount)}</td></tr>
                    ))}
                  </tbody>
                </table>
                {preview.fee_total > 0 && <p className="mt-2 text-xs text-slate-500">The interest and fees are recorded as one expense (category "Credit Card Fees") on the split date.</p>}
              </div>
            )}
            <Field label="Description (optional)"><input className={inputCls} maxLength={255} value={form.description} onChange={(e) => set({ description: e.target.value })} /></Field>
          </>
        )}
      </div>
    </Modal>
  );
}

/* ------------------------------------------------------------ one card */
function CardPanel({ card, onEdit, onPay, onSplit, onHide, onUnhide }) {
  const s = card.statement;
  const [tone, statusText] = STATUS[s.status];
  const util = Number(card.utilization_percent);
  const coming = card.forecast.filter((f) => f.installments > 0);

  return (
    <Card>
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <h2 className="text-lg font-semibold">{card.name}{card.is_hidden && <span className="ml-2 text-xs font-normal text-slate-400">(hidden)</span>}</h2>
          <Badge tone={tone}>{statusText}</Badge>
        </div>
        <div className="flex flex-wrap gap-1">
          {card.is_hidden && <Button size="sm" onClick={onUnhide}>Unhide</Button>}
          {!card.is_hidden && <Button size="sm" onClick={onPay}>Pay</Button>}
          <Button size="sm" variant="secondary" onClick={onSplit}>Split purchase / cash advance</Button>
          <Button size="sm" variant="ghost" onClick={onEdit}>Edit</Button>
          {!card.is_hidden && <Button size="sm" variant="ghost" className="text-red-600" onClick={onHide}>Hide</Button>}
        </div>
      </div>

      <div className="mt-4">
        <div className="mb-1 flex justify-between text-sm">
          <span>Used <strong className="tabular">{idr(card.used)}</strong></span>
          <span className="text-slate-500">Limit {idr(card.credit_limit)}</span>
        </div>
        <ProgressBar value={util} status={utilStatus(util)} />
        <div className="mt-1 flex justify-between text-xs text-slate-500">
          <span>{pct(util, 1)} of the limit</span>
          <span className={card.available < 0 ? "font-medium text-red-600" : ""}>Available {idr(card.available)}</span>
        </div>
      </div>

      <div className="mt-5 grid gap-4 md:grid-cols-2">
        <div className="rounded-lg bg-slate-50 p-4">
          <div className="text-xs font-medium uppercase tracking-wide text-slate-500">Estimated payment this month</div>
          <div className={`tabular mt-1 text-2xl font-bold ${s.amount_due > 0 ? "text-slate-900" : "text-emerald-600"}`}>{idr(s.amount_due)}</div>
          <div className="mt-1 text-xs text-slate-500">
            {s.is_closed ? "Statement closed" : "Statement closes"} {fmtDate(s.closing_date)} · pay by <strong>{fmtDate(s.due_date)}</strong>
            {s.is_closed && s.amount_due > 0 && (s.days_to_due >= 0 ? ` (${s.days_to_due} days left)` : ` (${-s.days_to_due} days late)`)}
          </div>
          <dl className="mt-3 space-y-1 text-sm">
            <div className="flex justify-between"><dt className="text-slate-500">Statement total</dt><dd className="tabular">{idr(s.amount_billed)}</dd></div>
            <div className="flex justify-between"><dt className="pl-3 text-slate-400">of which installments</dt><dd className="tabular text-slate-500">{idr(s.installments)}</dd></div>
            <div className="flex justify-between"><dt className="pl-3 text-slate-400">of which other charges</dt><dd className="tabular text-slate-500">{idr(s.other)}</dd></div>
            <div className="flex justify-between"><dt className="text-slate-500">Already paid</dt><dd className="tabular text-emerald-600">−{idr(s.paid)}</dd></div>
            <div className="flex justify-between border-t border-slate-200 pt-1"><dt className="text-slate-500">Minimum payment ({pct(card.min_payment_percent)})</dt><dd className="tabular">{idr(s.minimum_due)}</dd></div>
          </dl>
          {!s.is_closed && <p className="mt-2 text-xs text-slate-400">This is an estimate from what is recorded so far. Purchases until the closing date are added.</p>}
        </div>

        <div className="rounded-lg bg-slate-50 p-4">
          <div className="text-xs font-medium uppercase tracking-wide text-slate-500">Next statement (estimate)</div>
          <div className="tabular mt-1 text-2xl font-bold">{idr(card.next_statement.estimate)}</div>
          <div className="mt-1 text-xs text-slate-500">Closes {fmtDate(card.next_statement.closing_date)} · pay by {fmtDate(card.next_statement.due_date)}</div>
          <div className="mt-1 text-xs text-slate-500">Includes {idr(card.next_statement.installments)} of installments, plus anything you did not pay yet.</div>

          <div className="mt-4 text-xs font-medium uppercase tracking-wide text-slate-500">Installments coming</div>
          {coming.length === 0 ? (
            <p className="mt-1 text-sm text-slate-400">No installments scheduled.</p>
          ) : (
            <ul className="mt-1 space-y-1 text-sm">
              {coming.map((f) => (
                <li key={f.closing_date} className="flex justify-between">
                  <span className="text-slate-500">Statement {fmtDate(f.closing_date)}</span>
                  <span className="tabular">{idr(f.installments)}</span>
                </li>
              ))}
            </ul>
          )}
          {card.installments_left > 0 && <p className="mt-2 text-xs text-slate-500">Still to be billed: <strong>{idr(card.installments_left)}</strong> in {card.active_plans} plan(s).</p>}
        </div>
      </div>
    </Card>
  );
}

/* ------------------------------------------------------------ page */
export default function CreditCards() {
  const toast = useToast();
  const list = useFetch(() => api.get("/cards/", { params: { include_hidden: 1 } }).then((r) => r.data), []);
  const [showHidden, setShowHidden] = useState(false);
  const plans = useFetch(() => api.get("/cards/installments").then((r) => r.data.items), []);
  const accountsReq = useFetch(() => api.get("/accounts/").then((r) => r.data.items), []);

  const [cardDialog, setCardDialog] = useState(null);
  const [payDialog, setPayDialog] = useState(null);
  const [splitDialog, setSplitDialog] = useState(null);
  const [open, setOpen] = useState(null);

  const refresh = () => { list.reload(); plans.reload(); accountsReq.reload(); };
  const data = list.data;
  const cardCur = (accountsReq.data || []).find((a) => a.type === "credit_card")?.currency;
  const payAccounts = (accountsReq.data || []).filter((a) => a.type !== "credit_card" && a.type !== "loan" && a.currency === cardCur);

  const unhide = async (card) => {
    try {
      await api.post(`/cards/${card.id}/restore`);
      toast("Card is visible again");
      refresh();
    } catch (e) {
      toast(errMsg(e), "error");
    }
  };
  const hiddenCount = data ? data.items.filter((c) => c.is_hidden).length : 0;
  const shown = data ? data.items.filter((c) => !c.is_hidden || showHidden) : [];

  const hide = async (card) => {
    if (!window.confirm(`Hide "${card.name}"? Its history is kept.`)) return;
    try {
      await api.delete(`/cards/${card.id}`);
      toast("Card hidden");
      refresh();
    } catch (e) {
      toast(errMsg(e), "error");
    }
  };

  const removePlan = async (p) => {
    if (!window.confirm(`Delete the installment plan "${p.description}"? The purchase goes back to the statement as one amount.`)) return;
    try {
      await api.delete(`/cards/installments/${p.id}`);
      toast("Installment plan deleted");
      refresh();
    } catch (e) {
      toast(errMsg(e), "error");
    }
  };

  return (
    <>
      <PageHeader
        title="Credit cards"
        subtitle="Limit, what you used, this month's payment and installments (split bills)"
        actions={<><ShowHidden checked={showHidden} onChange={setShowHidden} count={hiddenCount} /><Button onClick={() => setCardDialog({})}>+ Add credit card</Button></>}
      />
      <ErrorBox message={list.error} />
      {list.loading && !data ? <Spinner /> : data && (
        <>
          {shown.length > 0 && (
            <div className="mb-4 grid grid-cols-2 gap-3 lg:grid-cols-4">
              <StatCard label="Total limit" value={idr(data.totals.limit)} />
              <StatCard label="Used" value={idr(data.totals.used)} tone="red" sub={data.totals.limit > 0 ? pct((data.totals.used / data.totals.limit) * 100, 1) : null} />
              <StatCard label="Available" value={idr(data.totals.available)} tone="green" />
              <StatCard label="To pay this month" value={idr(data.totals.estimated_due)} tone="indigo" />
            </div>
          )}

          {shown.length === 0 ? (
            <Card>
              <EmptyState>
                No credit cards yet. Add one with its limit, statement day and due day.
              </EmptyState>
            </Card>
          ) : (
            <div className="space-y-4">
              {shown.map((c) => (
                <CardPanel
                  key={c.id}
                  card={c}
                  onEdit={() => setCardDialog({ item: c })}
                  onPay={() => setPayDialog({ card: c })}
                  onSplit={() => setSplitDialog({ cardId: c.id })}
                  onHide={() => hide(c)}
                  onUnhide={() => unhide(c)}
                />
              ))}
            </div>
          )}

          <h2 className="mb-2 mt-8 text-base font-semibold">Installment plans</h2>
          <Card className="p-0">
            {!plans.data || plans.data.length === 0 ? (
              <EmptyState>No installment plans yet. Use "Split a purchase" on a card.</EmptyState>
            ) : (
              <ul className="divide-y divide-slate-100">
                {plans.data.map((p) => (
                  <li key={p.id} className="px-4 py-3">
                    <div className="flex flex-wrap items-center justify-between gap-3">
                      <div className="min-w-0">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="truncate font-medium">{p.description}</span>
                          <Badge tone={p.finished ? "green" : "indigo"}>{p.finished ? "finished" : `${p.billed_count} of ${p.months} billed`}</Badge>
                        </div>
                        <div className="text-xs text-slate-500">
                          {p.card_name} · split on {fmtDate(p.start_date)} · {p.months}x of {idr(p.monthly)}
                          {p.fee_total > 0 ? ` · incl. ${idr(p.fee_total)} interest/fees` : ""}
                        </div>
                      </div>
                      <div className="flex items-center gap-2">
                        <div className="text-right">
                          <div className="tabular font-semibold">{idr(p.total)}</div>
                          {!p.finished && <div className="text-xs text-slate-500">left to bill {idr(p.remaining_amount)}</div>}
                        </div>
                        <Button size="sm" variant="ghost" onClick={() => setOpen(open === p.id ? null : p.id)}>{open === p.id ? "Hide" : "Schedule"}</Button>
                        <Button size="sm" variant="ghost" className="text-red-600" onClick={() => removePlan(p)}>Delete</Button>
                      </div>
                    </div>
                    {open === p.id && (
                      <table className="mt-3 w-full text-sm">
                        <thead className="text-left text-xs text-slate-500"><tr><th className="py-1">#</th><th>Statement closes</th><th>Pay by</th><th className="text-right">Amount</th><th /></tr></thead>
                        <tbody className="divide-y divide-slate-100">
                          {p.schedule.map((s) => (
                            <tr key={s.k}>
                              <td className="py-1">{s.k}</td>
                              <td>{fmtDate(s.closing_date)}</td>
                              <td>{fmtDate(s.due_date)}</td>
                              <td className="tabular text-right">{idr(s.amount)}</td>
                              <td className="pl-2 text-right">{s.billed ? <Badge tone="slate">billed</Badge> : <Badge tone="blue">upcoming</Badge>}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    )}
                  </li>
                ))}
              </ul>
            )}
          </Card>
        </>
      )}

      <CardForm dialog={cardDialog} onClose={() => setCardDialog(null)} onSaved={refresh} />
      <PayModal dialog={payDialog} onClose={() => setPayDialog(null)} onSaved={refresh} accounts={payAccounts} />
      <SplitModal dialog={splitDialog} cards={data?.items || []} onClose={() => setSplitDialog(null)} onSaved={refresh} />
    </>
  );
}
