import { useRef, useState } from "react";
import { Badge, Button, Card, ErrorBox, PageHeader, useToast } from "../components/ui.jsx";
import { api, download, errMsg } from "../lib/api";
import { fmtDate, idr } from "../lib/format";

export default function ImportExport() {
  const toast = useToast();
  const fileInput = useRef(null);
  const [file, setFile] = useState(null);
  const [createMissing, setCreateMissing] = useState(true);
  const [result, setResult] = useState(null);
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);

  const downloadFile = async (url, name) => {
    try {
      await download(url, name);
    } catch (e) {
      toast(errMsg(e), "error");
    }
  };

  const send = async (dryRun) => {
    if (!file) return;
    setBusy(true);
    setError(null);
    try {
      const body = new FormData();
      body.append("file", file);
      body.append("dry_run", dryRun ? "1" : "0");
      body.append("create_missing", createMissing ? "1" : "0");
      const res = await api.post("/excel/import", body);
      setResult(res.data);
      if (!dryRun) {
        toast(`${res.data.imported} transaction(s) imported`);
        setFile(null);
        if (fileInput.current) fileInput.current.value = "";
      }
    } catch (e) {
      setError(errMsg(e));
      setResult(null);
    } finally {
      setBusy(false);
    }
  };

  const pick = (e) => {
    setFile(e.target.files[0] || null);
    setResult(null);
    setError(null);
  };

  return (
    <>
      <PageHeader title="Import / Export" subtitle="Bring in data from your old app, or take a copy of everything" />

      <div className="grid gap-4 md:grid-cols-2">
        <Card>
          <h2 className="mb-1 font-semibold">Export</h2>
          <p className="mb-3 text-sm text-slate-500">One Excel file with your transactions, accounts, categories and asset trades.</p>
          <Button onClick={() => downloadFile("/excel/export", "finance_export.xlsx")}>Download Excel (.xlsx)</Button>
        </Card>

        <Card>
          <h2 className="mb-1 font-semibold">Template</h2>
          <p className="mb-3 text-sm text-slate-500">
            Columns: date, type, category, subcategory, account, to_account, amount, note. Copy your old data into the
            <em> Transactions </em> sheet.
          </p>
          <Button variant="secondary" onClick={() => downloadFile("/excel/template", "import_template.xlsx")}>Download template</Button>
        </Card>
      </div>

      <Card className="mt-4">
        <h2 className="mb-1 font-semibold">Import transactions</h2>
        <p className="mb-4 text-sm text-slate-500">
          Step 1: choose the file and press <strong>Preview</strong> (nothing is saved). Step 2: if it looks right, press <strong>Import</strong>.
          Importing the same file twice is safe: rows already imported are skipped.
        </p>

        <div className="flex flex-wrap items-center gap-3">
          <input ref={fileInput} type="file" accept=".xlsx,.csv" onChange={pick} className="text-sm file:mr-3 file:rounded-lg file:border-0 file:bg-slate-100 file:px-3 file:py-2 file:text-sm file:font-medium hover:file:bg-slate-200" />
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" checked={createMissing} onChange={(e) => setCreateMissing(e.target.checked)} />
            Create missing accounts and categories
          </label>
        </div>

        <div className="mt-4 flex gap-2">
          <Button variant="secondary" disabled={!file || busy} onClick={() => send(true)}>{busy ? "Working…" : "Preview"}</Button>
          <Button disabled={!file || busy || !result || !result.dry_run || result.imported === 0} onClick={() => send(false)}>Import</Button>
        </div>

        <div className="mt-4 space-y-3">
          <ErrorBox message={error} />
          {result && (
            <div className="space-y-3">
              <div className="flex flex-wrap gap-2 text-sm">
                <Badge tone="slate">{result.total_rows} rows in file</Badge>
                <Badge tone="green">{result.imported} {result.dry_run ? "will be imported" : "imported"}</Badge>
                {result.duplicates > 0 && <Badge tone="amber">{result.duplicates} already imported (skipped)</Badge>}
                {result.error_count > 0 && <Badge tone="red">{result.error_count} with errors (skipped)</Badge>}
              </div>

              {result.created_accounts.length > 0 && (
                <p className="text-sm text-slate-600">New accounts: <strong>{result.created_accounts.join(", ")}</strong>. They are created as "bank"; set their opening balance on the Accounts page.</p>
              )}
              {result.created_categories.length > 0 && (
                <p className="text-sm text-slate-600">New categories: <strong>{result.created_categories.slice(0, 15).join(", ")}</strong>{result.created_categories.length > 15 ? " …" : ""}</p>
              )}

              {result.error_count > 0 && (
                <div className="max-h-48 overflow-auto rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">
                  {result.errors.map((e) => <div key={e.row}>Row {e.row}: {e.error}</div>)}
                </div>
              )}

              {result.sample.length > 0 && (
                <div className="overflow-x-auto">
                  <p className="mb-1 text-xs font-medium uppercase text-slate-500">First rows</p>
                  <table className="w-full min-w-[560px] text-sm">
                    <tbody className="divide-y divide-slate-100">
                      {result.sample.map((r) => (
                        <tr key={r.row}>
                          <td className="py-1.5 pr-3 text-slate-500">{fmtDate(r.date)}</td>
                          <td className="pr-3">{r.type}</td>
                          <td className="pr-3">{r.type === "transfer" ? `${r.account} → ${r.to_account}` : `${r.category || ""} · ${r.account}`}</td>
                          <td className="tabular pr-3 text-right">{idr(r.amount)}</td>
                          <td className="text-slate-500">{r.note}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          )}
        </div>
      </Card>
    </>
  );
}
