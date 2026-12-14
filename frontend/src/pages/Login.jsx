import { useState } from "react";
import { Button, ErrorBox, Field, inputCls } from "../components/ui.jsx";
import { api, errMsg } from "../lib/api";
import { setToken } from "../lib/auth";

export default function Login({ onSignedIn }) {
  const [form, setForm] = useState({ email: "", password: "" });
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);

  const submit = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const { data } = await api.post("/auth/login", form);
      setToken(data.token);
      onSignedIn(data.user);
    } catch (err) {
      setError(errMsg(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-50 p-4">
      <form onSubmit={submit} className="w-full max-w-sm space-y-4 rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
        <div>
          <div className="text-xl font-bold text-indigo-600">Finance Tracker</div>
          <p className="text-sm text-slate-500">Sign in to continue</p>
        </div>
        <ErrorBox message={error} />
        <Field label="Email (optional)">
          <input className={inputCls} type="text" autoComplete="username" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} />
        </Field>
        <Field label="Password">
          <input className={inputCls} type="password" autoComplete="current-password" autoFocus value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} />
        </Field>
        <Button type="submit" className="w-full" disabled={busy || !form.password}>{busy ? "Signing in…" : "Sign in"}</Button>
      </form>
    </div>
  );
}
