import { useEffect, useState } from "react";
import CategorySelect from "../components/CategorySelect.jsx";
import { Badge, Button, Card, EmptyState, ErrorBox, Field, Modal, MultiSelect, PageHeader, Spinner, inputCls, useToast } from "../components/ui.jsx";
import { api, errMsg } from "../lib/api";
import { accountLabel, fmtDate, idr, money, monthRange, todayISO } from "../lib/format";
import { useFetch } from "../lib/hooks";

const TYPES = [
  { value: "expense", label: "Expense" },
  { value: "income", label: "Income" },
  { value: "transfer", label: "Transfer" },
];
const PAGE_SIZE = 25;

function TransactionForm({ open, onClose, onSaved, initial, accounts, expenseTree, incomeTree, cards = [], base = "IDR" }) {
  const toast = useToast();
  const blank = { type: "expense", account_id: "", to_account_id: "", category_id: null, amount: "", trx_date: todayISO(), note: "", rate: "", to_amount: "" };
  const [form, setForm] = useState(blank);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState(null);
  const [lastKey, setLastKey] = useState(null);
  const [rateTouched, setRateTouched] = useState(false);
  const [toTouched, setToTouched] = useState(false);
  const [rateNote, setRateNote] = useState(null);

  // reset the form each time it opens
  const key = open ? (initial ? `e${initial.id}` : "new") : null;
  if (key !== lastKey) {
    setLastKey(key);
    if (open) {
      setError(null);
      setRateTouched(!!initial?.rate);
      setToTouched(!!initial?.to_amount);
      setRateNote(null);
      setForm(
        initial
          ? {
              type: initial.type, account_id: initial.account_id, to_account_id: initial.to_account_id || "",
              category_id: initial.category_id, amount: initial.amount, trx_date: initial.trx_date, note: initial.note || "",
              rate: initial.rate || "", to_amount: initial.to_amount || "",
            }
          : { ...blank, account_id: accounts[0]?.id ?? "" }
      );
    }
  }

  const set = (patch) => setForm((f) => ({ ...f, ...patch }));
  const tree = form.type === "income" ? incomeTree : expenseTree;

  const card = cards.find((c) => String(c.account_id) === String(form.account_id));

  // foreign currency: pre-fill the exchange rate (or the amount that arrives in a cross-currency transfer)
  const srcAcc = accounts.find((a) => String(a.id) === String(form.account_id));
  const dstAcc = accounts.find((a) => String(a.id) === String(form.to_account_id));
  const cur = srcAcc?.currency || base;
  const toCur = dstAcc?.currency || base;
  const foreign = form.type !== "transfer" && cur !== base;
  const crossTransfer = form.type === "transfer" && !!dstAcc && cur !== toCur;
  const rateOf = async (c) => (c === base ? 1 : Number((await api.get("/currencies/rate", { params: { currency: c, date: form.trx_date } })).data.rate));

  useEffect(() => {
    if (!open || !foreign || rateTouched) return undefined;
    let live = true;
    rateOf(cur).then((r) => { if (live) { setForm((f) => ({ ...f, rate: r })); setRateNote(null); } })
      .catch(() => live && setRateNote(`No exchange rate for ${cur} yet. Add one on the Currencies page.`));
    return () => { live = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, foreign, cur, form.trx_date, rateTouched]);

  useEffect(() => {
    if (!open || !crossTransfer || toTouched || !Number(form.amount)) return undefined;
    let live = true;
    Promise.all([rateOf(cur), rateOf(toCur)]).then(([a, b]) => { if (live) { setForm((f) => ({ ...f, to_amount: Math.round((Number(f.amount) * a / b) * 100) / 100 })); setRateNote(null); } })
      .catch(() => live && setRateNote("Add the exchange rates on the Currencies page, or type the amount received yourself."));
    return () => { live = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, crossTransfer, cur, toCur, form.amount, form.trx_date, toTouched]);

  const save = async (confirmOver = false) => {
    setSaving(true);
    setError(null);
    try {
      const body = { ...form, account_id: Number(form.account_id), amount: Number(form.amount), confirm_over_limit: confirmOver };
      body.rate = foreign && form.rate ? Number(form.rate) : undefined;
      body.to_amount = crossTransfer && form.to_amount ? Number(form.to_amount) : undefined;
      if (form.type === "transfer") {
        body.to_account_id = Number(form.to_account_id);
        body.category_id = null;
      } else {
        body.to_account_id = null;
      }
      if (initial) await api.put(`/transactions/${initial.id}`, body);
      else await api.post("/transactions/", body);
      toast(initial ? "Transaction updated" : "Transaction added");
      onSaved();
      onClose();
    } catch (e) {
      if (e.response?.data?.code === "over_limit") {
        setSaving(false);
        if (window.confirm(`${errMsg(e)}\n\nSave it anyway?`)) return save(true);
        setError(errMsg(e));
        return undefined;
      }
      setError(errMsg(e));
    } finally {
      setSaving(false);
    }
    return undefined;
  };

  return (
    <Modal
      open={open}
      onClose={onClose}
      title={initial ? "Edit transaction" : "Add transaction"}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>Cancel</Button>
          <Button onClick={() => save(false)} disabled={saving}>{saving ? "Saving…" : "Save"}</Button>
        </>
      }
    >
      <div className="space-y-4">
        <ErrorBox message={error} />
        <div className="grid grid-cols-3 gap-1 rounded-lg bg-slate-100 p-1">
          {TYPES.map((t) => (
            <button
              key={t.value}
              type="button"
              onClick={() => set({ type: t.value, category_id: null })}
              className={`rounded-md py-1.5 text-sm font-medium ${form.type === t.value ? "bg-white shadow text-indigo-700" : "text-slate-600"}`}
            >
              {t.label}
            </button>
          ))}
        </div>

        <div className="grid grid-cols-2 gap-3">
          <Field label={`Amount${srcAcc ? ` (${cur})` : ""}`}>
            <input type="number" min="0" step="any" inputMode="decimal" className={inputCls} value={form.amount} onChange={(e) => set({ amount: e.target.value })} autoFocus />
          </Field>
          <Field label="Date">
            <input type="date" className={inputCls} value={form.trx_date} onChange={(e) => set({ trx_date: e.target.value })} />
          </Field>
        </div>

        {(foreign || crossTransfer) && (
          <div className="rounded-lg bg-indigo-50 px-3 py-2 text-sm">
            {foreign && (
              <div className="grid grid-cols-2 items-end gap-3">
                <Field label={`Exchange rate: 1 ${cur} = ? ${base}`}>
                  <input type="number" min="0" step="any" className={inputCls} value={form.rate} onChange={(e) => { setRateTouched(true); set({ rate: e.target.value }); }} />
                </Field>
                <div className="pb-2 text-slate-600">≈ <strong className="tabular">{money(Number(form.amount || 0) * Number(form.rate || 0), base)}</strong></div>
              </div>
            )}
            {crossTransfer && (
              <Field label={`Amount received in ${toCur}`} hint={`${cur} → ${toCur}. Suggested from your saved rates; change it to what the bank really gave you.`}>
                <input type="number" min="0" step="any" className={inputCls} value={form.to_amount} onChange={(e) => { setToTouched(true); set({ to_amount: e.target.value }); }} />
              </Field>
            )}
            {rateNote && <div className="mt-1 text-xs font-medium text-red-600">{rateNote}</div>}
          </div>
        )}

        <Field label={form.type === "transfer" ? "From account" : "Account"}>
          <select className={inputCls} value={form.account_id} onChange={(e) => set({ account_id: e.target.value })}>
            <option value="">Choose an account</option>
            {accounts.map((a) => <option key={a.id} value={a.id}>{accountLabel(a, base)}</option>)}
          </select>
          {card && form.type !== "income" && (
            <div className={`mt-1 text-xs ${Number(form.amount) > Number(card.available) ? "font-medium text-red-600" : "text-slate-500"}`}>
              Card limit {idr(card.credit_limit)} · used {idr(card.used)} · available {idr(card.available)}
              {Number(form.amount) > Number(card.available) ? " — this purchase is over the limit" : ""}
            </div>
          )}
        </Field>

        {form.type === "transfer" ? (
          <Field label="To account">
            <select className={inputCls} value={form.to_account_id} onChange={(e) => set({ to_account_id: e.target.value })}>
              <option value="">Choose an account</option>
              {accounts.filter((a) => String(a.id) !== String(form.account_id)).map((a) => (
                <option key={a.id} value={a.id}>{accountLabel(a, base)}</option>
              ))}
            </select>
          </Field>
        ) : (
          <Field label="Category">
            <CategorySelect tree={tree} value={form.category_id} onChange={(id) => set({ category_id: id })} />
          </Field>
        )}

        <Field label="Note (optional)">
          <input className={inputCls} value={form.note} maxLength={255} onChange={(e) => set({ note: e.target.value })} />
        </Field>
      </div>
    </Modal>
  );
}

export default function Transactions() {
  const toast = useToast();
  const now = new Date();
  const [first, last] = monthRange(now.getFullYear(), now.getMonth() + 1);
  const [filters, setFilters] = useState({ start: first, end: last, type: [], account_id: [], category_id: [], q: "" });
  const [page, setPage] = useState(1);
  const [editing, setEditing] = useState(null);
  const [formOpen, setFormOpen] = useState(false);

  const lookups = useFetch(async () => {
    const [accounts, expense, income, cards] = await Promise.all([
      api.get("/accounts/"), api.get("/categories/", { params: { kind: "expense" } }), api.get("/categories/", { params: { kind: "income" } }),
      api.get("/cards/"),
    ]);
    return { accounts: accounts.data.items, expenseTree: expense.data, incomeTree: income.data, cards: cards.data.items };
  }, []);

  const params = { ...filters, page, page_size: PAGE_SIZE };
  ["type", "account_id", "category_id"].forEach((k) => { params[k] = filters[k].join(","); }); // several values -> "a,b,c"
  Object.keys(params).forEach((k) => params[k] === "" && delete params[k]);
  const list = useFetch(() => api.get("/transactions/", { params }).then((r) => r.data), [JSON.stringify(params)]);

  const change = (patch) => { setFilters((f) => ({ ...f, ...patch })); setPage(1); };
  const preset = (kind) => {
    const y = now.getFullYear(), m = now.getMonth() + 1;
    if (kind === "this") change({ start: monthRange(y, m)[0], end: monthRange(y, m)[1] });
    if (kind === "last") { const [s, e] = m === 1 ? monthRange(y - 1, 12) : monthRange(y, m - 1); change({ start: s, end: e }); }
    if (kind === "year") change({ start: `${y}-01-01`, end: `${y}-12-31` });
    if (kind === "all") change({ start: "", end: "" });
  };

  const remove = async (t) => {
    if (!window.confirm(`Delete this ${t.type} of ${money(t.amount, t.currency)}?`)) return;
    try {
      await api.delete(`/transactions/${t.id}`);
      toast("Transaction deleted");
      list.reload();
    } catch (e) {
      toast(errMsg(e), "error");
    }
  };

  const typeOptions = [...TYPES, { value: "asset_buy", label: "Asset buy" }, { value: "asset_sell", label: "Asset sale" }];
  const accountOptions = (lookups.data?.accounts || []).map((a) => ({ value: a.id, label: accountLabel(a) }));
  const categoryOptions = [["Expense", lookups.data?.expenseTree || []], ["Income", lookups.data?.incomeTree || []]].flatMap(([kind, tree]) =>
    tree.flatMap((main) => [
      { value: main.id, label: `${main.name} (${kind.toLowerCase()})` },
      ...main.children.map((sub) => ({ value: sub.id, label: `${main.name} › ${sub.name}`, indent: true })),
    ])
  );

  const data = list.data;
  const pages = data ? Math.max(1, Math.ceil(data.total / PAGE_SIZE)) : 1;
  const L = lookups.data;

  const amountStyle = { income: "text-emerald-600", expense: "text-red-600", transfer: "text-slate-600", asset_buy: "text-sky-600", asset_sell: "text-sky-600" };
  const sign = { income: "+", expense: "−", transfer: "", asset_buy: "−", asset_sell: "+" };
  const typeBadge = { transfer: ["slate", "Transfer"], asset_buy: ["blue", "Asset buy"], asset_sell: ["blue", "Asset sale"] };

  return (
    <>
      <PageHeader
        title="Transactions"
        subtitle="Everything you earned, spent and moved"
        actions={<Button onClick={() => { setEditing(null); setFormOpen(true); }} disabled={!L}>+ Add transaction</Button>}
      />

      <Card className="mb-4">
        <div className="mb-3 flex flex-wrap gap-2">
          {[["this", "This month"], ["last", "Last month"], ["year", "This year"], ["all", "All time"]].map(([k, label]) => (
            <Button key={k} size="sm" variant="secondary" onClick={() => preset(k)}>{label}</Button>
          ))}
        </div>
        <div className="grid grid-cols-2 gap-3 md:grid-cols-6">
          <Field label="From"><input type="date" className={inputCls} value={filters.start} onChange={(e) => change({ start: e.target.value })} /></Field>
          <Field label="To"><input type="date" className={inputCls} value={filters.end} onChange={(e) => change({ end: e.target.value })} /></Field>
          <Field label="Type">
            <MultiSelect options={typeOptions} value={filters.type} onChange={(v) => change({ type: v })} />
          </Field>
          <Field label="Account">
            <MultiSelect options={accountOptions} value={filters.account_id} onChange={(v) => change({ account_id: v })} />
          </Field>
          <Field label="Category">
            <MultiSelect options={categoryOptions} value={filters.category_id} onChange={(v) => change({ category_id: v })} />
          </Field>
          <Field label="Search note"><input className={inputCls} value={filters.q} onChange={(e) => change({ q: e.target.value })} placeholder="e.g. coffee" /></Field>
        </div>
      </Card>

      {list.error && <ErrorBox message={list.error} />}
      {list.loading && !data ? <Spinner /> : data && (
        <Card className="p-0">
          <div className="flex flex-wrap justify-between gap-2 border-b border-slate-100 px-4 py-3 text-sm">
            <span className="text-slate-500">{data.total} transaction(s)</span>
            <span className="tabular">
              <span className="text-emerald-600">+{idr(data.sum_income)}</span>
              {"  "}
              <span className="text-red-600">−{idr(data.sum_expense)}</span>
            </span>
          </div>
          {data.items.length === 0 ? <EmptyState>No transactions for this filter.</EmptyState> : (
            <ul className="divide-y divide-slate-100">
              {data.items.map((t) => (
                <li key={t.id} className="flex items-center justify-between gap-3 px-4 py-3">
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="truncate font-medium">{t.category_label || (t.type === "transfer" ? `${t.account_name} → ${t.to_account_name}` : "—")}</span>
                      {typeBadge[t.type] && <Badge tone={typeBadge[t.type][0]}>{typeBadge[t.type][1]}</Badge>}
                      {t.recurring_rule_id && <Badge tone="indigo">fixed</Badge>}
                      {t.in_installment && <Badge tone="blue">installment</Badge>}
                    </div>
                    <div className="truncate text-xs text-slate-500">
                      {fmtDate(t.trx_date)} · {t.type === "transfer" ? "Transfer" : t.account_name}
                      {t.note ? ` · ${t.note}` : ""}
                    </div>
                  </div>
                  <div className="flex shrink-0 items-center gap-3">
                    <span className={`tabular text-right text-sm font-semibold ${amountStyle[t.type]}`}>
                      {sign[t.type]}{money(t.amount, t.currency)}
                      {t.currency !== data.base_currency && t.type !== "transfer" && <div className="text-xs font-normal text-slate-400">≈ {idr(t.amount_base)}</div>}
                      {t.to_amount && <div className="text-xs font-normal text-slate-400">→ {money(t.to_amount, t.to_currency)}</div>}
                    </span>
                    {t.editable && (
                      <span className="flex gap-1">
                        <Button size="sm" variant="ghost" onClick={() => { setEditing(t); setFormOpen(true); }}>Edit</Button>
                        <Button size="sm" variant="ghost" className="text-red-600" onClick={() => remove(t)}>Delete</Button>
                      </span>
                    )}
                  </div>
                </li>
              ))}
            </ul>
          )}
          <div className="flex items-center justify-between border-t border-slate-100 px-4 py-3 text-sm">
            <Button size="sm" variant="secondary" disabled={page <= 1} onClick={() => setPage(page - 1)}>‹ Previous</Button>
            <span className="text-slate-500">Page {page} of {pages}</span>
            <Button size="sm" variant="secondary" disabled={page >= pages} onClick={() => setPage(page + 1)}>Next ›</Button>
          </div>
        </Card>
      )}

      {L && (
        <TransactionForm
          open={formOpen}
          onClose={() => setFormOpen(false)}
          onSaved={list.reload}
          initial={editing}
          accounts={L.accounts}
          expenseTree={L.expenseTree}
          incomeTree={L.incomeTree}
          cards={L.cards}
          base={data?.base_currency || "IDR"}
        />
      )}
    </>
  );
}
