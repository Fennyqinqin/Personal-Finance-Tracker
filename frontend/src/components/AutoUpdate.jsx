import { useState } from "react";
import { api, errMsg } from "../lib/api";
import { Button, ErrorBox } from "./ui.jsx";

/** A button that asks the backend to fetch fresh rates / prices, then lists what worked and what did not. */
export default function AutoUpdate({ label, url, onDone, nameKey, valueText }) {
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState(null);
  const [error, setError] = useState(null);

  const run = async () => {
    setBusy(true);
    setError(null);
    try {
      const { data } = await api.post(url, {}, { timeout: 120000 });
      setResult(data);
      onDone?.(data);
    } catch (e) {
      setError(errMsg(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <Button variant="secondary" onClick={run} disabled={busy}>{busy ? "Updating…" : label}</Button>
      {(result || error) && (
        <div className="fixed inset-x-4 bottom-4 z-40 mx-auto max-w-lg rounded-xl border border-slate-200 bg-white p-4 text-sm shadow-lg">
          <div className="mb-2 flex items-center justify-between">
            <strong className="text-slate-800">{error ? "Update failed" : `${result.updated.length} updated, ${result.failed.length} failed`}</strong>
            <button type="button" className="text-slate-400 hover:text-slate-600" onClick={() => { setResult(null); setError(null); }}>✕</button>
          </div>
          <ErrorBox message={error} />
          {result && (
            <ul className="max-h-56 space-y-1 overflow-auto">
              {result.updated.map((r, i) => (
                <li key={`u${i}`} className="text-emerald-700">✓ {r[nameKey]}: {valueText(r)} <span className="text-xs text-slate-400">{r.source}</span></li>
              ))}
              {result.failed.map((r, i) => (
                <li key={`f${i}`} className="text-red-600">✗ {r[nameKey]}: {r.reason}</li>
              ))}
              {(result.skipped || []).length > 0 && (
                <li className="pt-1 text-xs text-slate-400">Skipped (no symbol): {result.skipped.map((r) => r.asset).join(", ")}</li>
              )}
              {result.updated.length === 0 && result.failed.length === 0 && <li className="text-slate-500">Nothing to update.</li>}
            </ul>
          )}
          {result?.failed.length > 0 && <p className="mt-2 text-xs text-slate-400">Check that this computer is online. Anything that failed can be entered by hand.</p>}
        </div>
      )}
    </>
  );
}
