import { useState } from "react";
import AutoUpdate from "../components/AutoUpdate.jsx";
import { Badge, Button, Card, CollapsibleCard, EmptyState, ErrorBox, Field, Modal, PageHeader, ShowHidden, Spinner, StatCard, inputCls, useToast } from "../components/ui.jsx";
import { api, errMsg } from "../lib/api";
import { fmtDate, idr, money, num, pct, todayISO } from "../lib/format";
import { useFetch } from "../lib/hooks";

const plTone = (n) => (n > 0 ? "text-emerald-600" : n < 0 ? "text-red-600" : "text-slate-500");
const signed = (n, cur) => `${n > 0 ? "+" : ""}${cur ? money(n, cur) : idr(n)}`;
const fa = (a, n) => money(n, a.currency); // an amount in the asset's own currency

/* ------------------------------------------------------------ add / edit an asset */
function AssetForm({ dialog, onClose, onSaved, types, base = "IDR" }) {
  const toast = useToast();
  const item = dialog?.item;
  const [form, setForm] = useState({});
  const [error, setError] = useState(null);
  const [lastKey, setLastKey] = useState(null);
  const key = dialog ? `a${item?.id ?? "new"}` : null;
  if (key !== lastKey) {
    setLastKey(key);
    if (dialog) {
      setError(null);
      setForm(item
        ? { name: item.name, asset_type_id: item.asset_type_id, symbol: item.symbol || "", unit: item.unit, note: item.note || "", currency: item.currency }
        : { name: "", asset_type_id: types[0]?.id ?? "", symbol: "", unit: "unit", note: "", currency: base });
    }
  }
  const set = (patch) => setForm((f) => ({ ...f, ...patch }));

  const save = async () => {
    try {
      const body = { ...form, currency: (form.currency || base).toUpperCase(), asset_type_id: Number(form.asset_type_id) };
      if (item) await api.put(`/assets/${item.id}`, body);
      else await api.post("/assets/", body);
      toast("Asset saved");
      onSaved();
      onClose();
    } catch (e) {
      setError(errMsg(e));
    }
  };

  return (
    <Modal open={!!dialog} onClose={onClose} title={item ? "Edit asset" : "New asset"}
      footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button onClick={save}>Save</Button></>}>
      <div className="space-y-4">
        <ErrorBox message={error} />
        <Field label="Name"><input className={inputCls} value={form.name || ""} maxLength={100} autoFocus onChange={(e) => set({ name: e.target.value })} placeholder="e.g. Antam gold, BBCA shares" /></Field>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Type">
            <select className={inputCls} value={form.asset_type_id || ""} onChange={(e) => set({ asset_type_id: e.target.value })}>
              {types.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
            </select>
          </Field>
          <Field label="Unit">
            <input className={inputCls} list="asset-units" value={form.unit || ""} maxLength={20} onChange={(e) => set({ unit: e.target.value })} />
            <datalist id="asset-units">{["gram", "lot", "share", "unit", "coin", "m²"].map((u) => <option key={u} value={u} />)}</datalist>
          </Field>
        </div>
        <Field label="Currency" hint={item ? "Cannot be changed after the first trade." : `The currency of its price, e.g. USD for a US stock. You pay for it from an account in the same currency. Add its exchange rate on the Currencies page.`}>
          <input className={inputCls} list="asset-currencies" maxLength={3} value={form.currency || ""} onChange={(e) => set({ currency: e.target.value.toUpperCase() })} />
          <datalist id="asset-currencies">{[base, "USD", "SGD", "EUR", "JPY", "AUD", "HKD", "MYR"].map((c) => <option key={c} value={c} />)}</datalist>
        </Field>
        <Field label="Symbol / code (optional)" hint="For automatic prices: shares AAPL or BBCA (Indonesian), crypto BTC or bitcoin. Gold and funds: enter prices by hand."><input className={inputCls} value={form.symbol || ""} maxLength={20} onChange={(e) => set({ symbol: e.target.value })} /></Field>
        <Field label="Note (optional)"><input className={inputCls} value={form.note || ""} maxLength={255} onChange={(e) => set({ note: e.target.value })} /></Field>
      </div>
    </Modal>
  );
}

/* ------------------------------------------------------------ buy / sell / dividend / price */
const MODE_TITLE = { buy: "Buy", sell: "Sell", dividend: "Record dividend / interest for", price: "Update price of" };

function TradeModal({ dialog, onClose, onSaved, accounts: allAccounts }) {
  const toast = useToast();
  const asset = dialog?.asset;
  const idr = (n) => money(n, asset?.currency || "IDR"); // amounts here are in the asset's currency
  const accounts = allAccounts.filter((a) => !asset || a.currency === asset.currency);
  const mode = dialog?.mode;
  const [form, setForm] = useState({});
  const [error, setError] = useState(null);
  const [lastKey, setLastKey] = useState(null);
  const key = dialog ? `${mode}${asset.id}` : null;

  if (key !== lastKey) {
    setLastKey(key);
    if (dialog) {
      setError(null);
      // savings accounts first: assets are bought from savings
      const preferred = accounts.find((a) => a.type === "savings") || accounts[0];
      setForm({
        account_id: preferred?.id ?? "", quantity: "", price_per_unit: mode === "price" || mode === "sell" ? asset.last_price ?? "" : "",
        fee: 0, amount: "", trx_date: todayISO(), note: "",
      });
    }
  }
  const set = (patch) => setForm((f) => ({ ...f, ...patch }));

  const total = (Number(form.quantity) || 0) * (Number(form.price_per_unit) || 0) + (mode === "buy" ? 1 : -1) * (Number(form.fee) || 0);
  const sortedAccounts = [...accounts].sort((a, b) => (a.type === "savings" ? -1 : 0) - (b.type === "savings" ? -1 : 0));

  const save = async () => {
    try {
      if (mode === "price") {
        await api.post(`/assets/${asset.id}/valuation`, { val_date: form.trx_date, price_per_unit: Number(form.price_per_unit) });
      } else if (mode === "dividend") {
        await api.post(`/assets/${asset.id}/dividend`, { account_id: Number(form.account_id), amount: Number(form.amount), trx_date: form.trx_date, note: form.note });
      } else {
        await api.post(`/assets/${asset.id}/${mode}`, {
          account_id: Number(form.account_id), quantity: Number(form.quantity), price_per_unit: Number(form.price_per_unit),
          fee: Number(form.fee || 0), trx_date: form.trx_date, note: form.note,
        });
      }
      toast("Saved");
      onSaved();
      onClose();
    } catch (e) {
      setError(errMsg(e));
    }
  };

  return (
    <Modal open={!!dialog} onClose={onClose} title={asset ? `${MODE_TITLE[mode]} ${asset.name}` : ""}
      footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button onClick={save}>Save</Button></>}>
      {asset && (
        <div className="space-y-4">
          <ErrorBox message={error} />
          {(mode === "buy" || mode === "sell" || mode === "dividend") && (
            <Field label={mode === "buy" ? "Pay from account" : "Money goes to account"} hint={mode === "buy" ? `Only accounts in ${asset.currency} are listed. The balance goes down; it is not counted as an expense.` : `Only accounts in ${asset.currency} are listed.`}>
              <select className={inputCls} value={form.account_id} onChange={(e) => set({ account_id: e.target.value })}>
                <option value="">{accounts.length ? "Choose an account" : `No ${asset.currency} account: create one on Accounts`}</option>
                {sortedAccounts.map((a) => <option key={a.id} value={a.id}>{a.name} ({idr(a.balance)})</option>)}
              </select>
            </Field>
          )}
          {(mode === "buy" || mode === "sell") && (
            <div className="grid grid-cols-2 gap-3">
              <Field label={`Quantity (${asset.unit})`} hint={mode === "sell" ? `You hold ${num(asset.quantity)}` : undefined}>
                <input type="number" min="0" step="any" className={inputCls} value={form.quantity} onChange={(e) => set({ quantity: e.target.value })} autoFocus />
              </Field>
              <Field label={`Price per ${asset.unit}`}>
                <input type="number" min="0" step="any" className={inputCls} value={form.price_per_unit} onChange={(e) => set({ price_per_unit: e.target.value })} />
              </Field>
              <Field label="Fee (optional)"><input type="number" min="0" step="any" className={inputCls} value={form.fee} onChange={(e) => set({ fee: e.target.value })} /></Field>
              <Field label="Date"><input type="date" className={inputCls} value={form.trx_date} onChange={(e) => set({ trx_date: e.target.value })} /></Field>
            </div>
          )}
          {mode === "dividend" && (
            <div className="grid grid-cols-2 gap-3">
              <Field label="Amount received"><input type="number" min="0" step="any" className={inputCls} value={form.amount} onChange={(e) => set({ amount: e.target.value })} autoFocus /></Field>
              <Field label="Date"><input type="date" className={inputCls} value={form.trx_date} onChange={(e) => set({ trx_date: e.target.value })} /></Field>
            </div>
          )}
          {mode === "price" && (
            <div className="grid grid-cols-2 gap-3">
              <Field label={`Market price per ${asset.unit}`}><input type="number" min="0" step="any" className={inputCls} value={form.price_per_unit} onChange={(e) => set({ price_per_unit: e.target.value })} autoFocus /></Field>
              <Field label="Price date"><input type="date" className={inputCls} value={form.trx_date} onChange={(e) => set({ trx_date: e.target.value })} /></Field>
            </div>
          )}
          {(mode === "buy" || mode === "sell") && total > 0 && (
            <div className="rounded-lg bg-slate-50 p-3 text-sm">
              {mode === "buy" ? "Total to pay" : "You receive"}: <strong className="tabular">{idr(total)}</strong>
            </div>
          )}
          {mode !== "price" && <Field label="Note (optional)"><input className={inputCls} value={form.note} maxLength={255} onChange={(e) => set({ note: e.target.value })} /></Field>}
        </div>
      )}
    </Modal>
  );
}

/* ------------------------------------------------------------ history */
function HistoryModal({ asset, onClose, onChanged }) {
  const toast = useToast();
  const { data, loading, error, reload } = useFetch(
    () => (asset ? api.get(`/assets/${asset.id}`).then((r) => r.data) : Promise.resolve(null)),
    [asset?.id]
  );

  const idr = (n) => money(n, data?.position?.currency || "IDR");
  const remove = async (url, text) => {
    if (!window.confirm(text)) return;
    try {
      await api.delete(url);
      toast("Deleted");
      reload();
      onChanged();
    } catch (e) {
      toast(errMsg(e), "error");
    }
  };
  const label = { buy: ["blue", "Buy"], sell: ["amber", "Sell"], dividend: ["green", "Dividend"] };

  return (
    <Modal open={!!asset} onClose={onClose} wide title={asset ? `${asset.name}: history` : ""}>
      <ErrorBox message={error} />
      {loading && !data ? <Spinner /> : data && (
        <div className="space-y-6">
          <div>
            <h3 className="mb-2 text-sm font-semibold">Trades</h3>
            {data.trades.length === 0 ? <EmptyState>No trades yet.</EmptyState> : (
              <ul className="divide-y divide-slate-100 text-sm">
                {data.trades.map((t) => (
                  <li key={t.id} className="flex flex-wrap items-center justify-between gap-2 py-2">
                    <div>
                      <Badge tone={label[t.type][0]}>{label[t.type][1]}</Badge>{" "}
                      <span className="text-slate-500">{fmtDate(t.trx_date)} · {t.account_name}</span>
                      {t.type !== "dividend" && (
                        <div className="tabular text-xs text-slate-500">{num(t.quantity)} × {idr(t.price_per_unit)}{t.fee > 0 ? ` + fee ${idr(t.fee)}` : ""}</div>
                      )}
                    </div>
                    <div className="flex items-center gap-2">
                      <span className="tabular font-medium">{idr(t.type === "dividend" ? t.price_per_unit : t.quantity * t.price_per_unit)}</span>
                      <Button size="sm" variant="ghost" className="text-red-600" onClick={() => remove(`/assets/trades/${t.id}`, "Delete this entry and the money movement it created?")}>Delete</Button>
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </div>
          <div>
            <h3 className="mb-2 text-sm font-semibold">Saved market prices</h3>
            {data.valuations.length === 0 ? <p className="text-sm text-slate-400">None yet. The price of your last trade is used.</p> : (
              <ul className="divide-y divide-slate-100 text-sm">
                {data.valuations.map((v) => (
                  <li key={v.id} className="flex items-center justify-between py-1.5">
                    <span className="text-slate-500">{fmtDate(v.val_date)}</span>
                    <span className="flex items-center gap-2">
                      <span className="tabular">{idr(v.price_per_unit)}</span>
                      <Button size="sm" variant="ghost" className="text-red-600" onClick={() => remove(`/assets/valuations/${v.id}`, "Delete this price?")}>Delete</Button>
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </div>
      )}
    </Modal>
  );
}

/* ------------------------------------------------------------ page */
export default function Assets() {
  const toast = useToast();
  const [showHidden, setShowHidden] = useState(false);
  const list = useFetch(() => api.get("/assets/", { params: showHidden ? { include_hidden: 1 } : {} }).then((r) => r.data), [showHidden]);
  const lookups = useFetch(async () => {
    const [types, accounts] = await Promise.all([api.get("/assets/types"), api.get("/accounts/")]);
    // assets are bought from your own money, not on credit
    return { types: types.data, accounts: accounts.data.items.filter((a) => a.type !== "credit_card" && a.type !== "loan") };
  }, []);

  const [assetDialog, setAssetDialog] = useState(null);
  const [tradeDialog, setTradeDialog] = useState(null);
  const [history, setHistory] = useState(null);

  const L = lookups.data;
  const data = list.data;
  const refresh = () => { list.reload(); lookups.reload(); }; // accounts balances change after a trade

  const hide = async (a) => {
    if (!window.confirm(`Hide "${a.name}"? Its history is kept.`)) return;
    try {
      await api.delete(`/assets/${a.id}`);
      toast("Asset hidden");
      list.reload();
    } catch (e) {
      toast(errMsg(e), "error");
    }
  };

  const unhide = async (a) => {
    try {
      await api.post(`/assets/${a.id}/restore`);
      toast("Asset is visible again");
      list.reload();
    } catch (e) {
      toast(errMsg(e), "error");
    }
  };

  return (
    <>
      <PageHeader
        title="Assets"
        subtitle="Gold, shares, funds… bought from your savings account. Buying an asset is not an expense."
        actions={
          <>
            <ShowHidden checked={showHidden} onChange={setShowHidden} count={data?.hidden_count} />
            <AutoUpdate label="Update prices" url="/assets/auto-prices" onDone={() => list.reload()} nameKey="asset" valueText={(r) => `${money(r.price, r.currency)}`} />
            <Button onClick={() => setAssetDialog({})} disabled={!L}>+ Add asset</Button>
          </>
        }
      />
      <ErrorBox message={list.error} />
      {list.loading && !data ? <Spinner /> : data && (
        <>
          <div className="mb-4 grid grid-cols-2 gap-3 lg:grid-cols-5">
            <StatCard label="Market value" value={idr(data.totals.market_value)} tone="indigo" />
            <StatCard label="Invested (cost)" value={idr(data.totals.cost_basis)} />
            <StatCard label="Unrealized profit" value={signed(data.totals.unrealized_pl)} tone={data.totals.unrealized_pl >= 0 ? "green" : "red"}
              sub={data.totals.cost_basis > 0 ? pct((data.totals.unrealized_pl / data.totals.cost_basis) * 100, 1) : null} />
            <StatCard label="Total return" value={signed(data.totals.total_return)} tone={data.totals.total_return >= 0 ? "green" : "red"}
              sub={`${data.totals.return_pct === null ? "-" : pct(data.totals.return_pct, 2)} on deposit ${idr(data.totals.deposit)}`} />
            <StatCard label="Realized + dividends" value={signed(data.totals.realized_pl + data.totals.dividends)} tone={data.totals.realized_pl + data.totals.dividends >= 0 ? "green" : "red"}
              sub={`Sales ${signed(data.totals.realized_pl)} · Dividends ${idr(data.totals.dividends)}`} />
          </div>

          {data.items.length > 0 && (
            <CollapsibleCard
              storageKey="assets-return-summary"
              className="mb-4"
              title="Return summary"
              subtitle={`Total deposit = everything you paid in (purchases + fees). Total return = profit on price (sold + still held) + dividends. Each asset is shown in its own currency; the Total row and the cards above are in ${data.base_currency}.`}
            >
              <div className="overflow-x-auto">
              <table className="w-full min-w-[760px] text-sm">
                <thead className="border-b border-slate-200 bg-slate-50 text-left text-xs uppercase text-slate-500">
                  <tr>
                    <th className="px-4 py-2">Asset</th>
                    <th className="px-2 py-2 text-right">Total deposit</th>
                    <th className="px-2 py-2 text-right">Value now</th>
                    <th className="px-2 py-2 text-right">Profit (price)</th>
                    <th className="px-2 py-2 text-right">Dividend</th>
                    <th className="px-2 py-2 text-right">Total return</th>
                    <th className="px-4 py-2 text-right">Return %</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {data.items.map((a) => (
                    <tr key={a.id}>
                      <td className="px-4 py-2 font-medium">{a.name}{a.currency !== data.base_currency && <Badge tone="indigo"> {a.currency}</Badge>}</td>
                      <td className="tabular px-2 py-2 text-right">{fa(a, a.invested)}</td>
                      <td className="tabular px-2 py-2 text-right">{a.quantity > 0 ? fa(a, a.market_value) : <span className="text-slate-400">sold</span>}</td>
                      <td className={`tabular px-2 py-2 text-right ${plTone(a.capital_gain)}`}>{signed(a.capital_gain, a.currency)}</td>
                      <td className="tabular px-2 py-2 text-right">{fa(a, a.dividends)}</td>
                      <td className={`tabular px-2 py-2 text-right font-medium ${plTone(a.total_return)}`}>{signed(a.total_return, a.currency)}</td>
                      <td className={`tabular px-4 py-2 text-right font-medium ${plTone(a.total_return)}`}>{a.return_pct === null ? "-" : pct(a.return_pct, 2)}</td>
                    </tr>
                  ))}
                </tbody>
                <tfoot className="border-t-2 border-slate-200 bg-slate-50 font-semibold">
                  <tr>
                    <td className="px-4 py-2">Total</td>
                    <td className="tabular px-2 py-2 text-right">{idr(data.totals.deposit)}</td>
                    <td className="tabular px-2 py-2 text-right">{idr(data.totals.market_value)}</td>
                    <td className={`tabular px-2 py-2 text-right ${plTone(data.totals.capital_gain)}`}>{signed(data.totals.capital_gain)}</td>
                    <td className="tabular px-2 py-2 text-right">{idr(data.totals.dividends)}</td>
                    <td className={`tabular px-2 py-2 text-right ${plTone(data.totals.total_return)}`}>{signed(data.totals.total_return)}</td>
                    <td className={`tabular px-4 py-2 text-right ${plTone(data.totals.total_return)}`}>{data.totals.return_pct === null ? "-" : pct(data.totals.return_pct, 2)}</td>
                  </tr>
                </tfoot>
              </table>
              </div>
            </CollapsibleCard>
          )}

          <Card className="overflow-x-auto p-0">
            {data.items.length === 0 ? <EmptyState>No assets yet. Add one, then record your first purchase.</EmptyState> : (
              <table className="w-full min-w-[920px] text-sm">
                <thead className="border-b border-slate-200 bg-slate-50 text-left text-xs uppercase text-slate-500">
                  <tr>
                    <th className="px-4 py-2">Asset</th>
                    <th className="px-2 py-2 text-right">Quantity</th>
                    <th className="px-2 py-2 text-right">Avg cost</th>
                    <th className="px-2 py-2 text-right">Buy value</th>
                    <th className="px-2 py-2 text-right">Last price</th>
                    <th className="px-2 py-2 text-right">Value</th>
                    <th className="px-2 py-2 text-right">Profit / loss</th>
                    <th className="px-4 py-2" />
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {data.items.map((a) => (
                    <tr key={a.id} className={a.is_active ? "" : "opacity-60"}>
                      <td className="px-4 py-3">
                        <div className="font-medium">{a.name}{!a.is_active && <span className="ml-2 text-xs font-normal text-slate-400">(hidden)</span>}</div>
                        <div className="text-xs text-slate-500"><Badge tone="slate">{a.asset_type}</Badge>{a.symbol ? ` ${a.symbol}` : ""}</div>
                      </td>
                      <td className="tabular px-2 py-3 text-right">{num(a.quantity)} <span className="text-xs text-slate-400">{a.unit}</span></td>
                      <td className="tabular px-2 py-3 text-right">{a.avg_cost === null ? "-" : fa(a, a.avg_cost)}</td>
                      <td className="tabular px-2 py-3 text-right">{a.quantity > 0 ? fa(a, a.cost_basis) : <span className="text-slate-400">-</span>}</td>
                      <td className="tabular px-2 py-3 text-right">{a.last_price === null ? "-" : fa(a, a.last_price)}</td>
                      <td className="tabular px-2 py-3 text-right font-medium">{fa(a, a.market_value)}</td>
                      <td className={`tabular px-2 py-3 text-right ${plTone(a.unrealized_pl)}`}>
                        {a.quantity > 0 ? <>{signed(a.unrealized_pl, a.currency)}<div className="text-xs">{a.unrealized_pct === null ? "" : pct(a.unrealized_pct, 1)}</div></> : <span className="text-slate-400">sold</span>}
                      </td>
                      <td className="px-4 py-3">
                        <div className="flex flex-wrap justify-end gap-1">
                          <Button size="sm" onClick={() => setTradeDialog({ mode: "buy", asset: a })}>Buy</Button>
                          <Button size="sm" variant="secondary" disabled={a.quantity <= 0} onClick={() => setTradeDialog({ mode: "sell", asset: a })}>Sell</Button>
                          <Button size="sm" variant="secondary" onClick={() => setTradeDialog({ mode: "price", asset: a })}>Price</Button>
                          <Button size="sm" variant="ghost" onClick={() => setTradeDialog({ mode: "dividend", asset: a })}>Dividend</Button>
                          <Button size="sm" variant="ghost" onClick={() => setHistory(a)}>History</Button>
                          <Button size="sm" variant="ghost" onClick={() => setAssetDialog({ item: a })}>Edit</Button>
                          {a.quantity <= 0 && a.is_active && <Button size="sm" variant="ghost" className="text-red-600" onClick={() => hide(a)}>Hide</Button>}
                          {!a.is_active && <Button size="sm" variant="secondary" onClick={() => unhide(a)}>Unhide</Button>}
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </Card>
        </>
      )}

      {L && <AssetForm base={data?.base_currency || "IDR"} dialog={assetDialog} onClose={() => setAssetDialog(null)} onSaved={refresh} types={L.types} />}
      {L && <TradeModal dialog={tradeDialog} onClose={() => setTradeDialog(null)} onSaved={refresh} accounts={L.accounts} />}
      <HistoryModal asset={history} onClose={() => setHistory(null)} onChanged={refresh} />
    </>
  );
}
