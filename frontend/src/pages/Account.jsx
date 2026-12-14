import { useState } from "react";
import { Button, Card, ErrorBox, Field, PageHeader, inputCls, useToast } from "../components/ui.jsx";
import { api, errMsg } from "../lib/api";
import { setToken, signOut } from "../lib/auth";

export default function Account({ user, onUser }) {
  const toast = useToast();
  const [profile, setProfile] = useState({ name: user?.name || "", email: user?.email || "" });
  const [pw, setPw] = useState({ current_password: "", new_password: "", again: "" });
  const [error, setError] = useState(null);

  const saveProfile = async () => {
    setError(null);
    try {
      const { data } = await api.put("/auth/profile", profile);
      onUser(data);
      toast("Profile saved");
    } catch (e) {
      setError(errMsg(e));
    }
  };

  const changePassword = async () => {
    setError(null);
    if (pw.new_password !== pw.again) return setError("The two new passwords are not the same");
    try {
      const { data } = await api.post("/auth/change-password", { current_password: pw.current_password, new_password: pw.new_password });
      setToken(data.token);
      onUser(data.user);
      setPw({ current_password: "", new_password: "", again: "" });
      toast("Password changed");
    } catch (e) {
      setError(errMsg(e));
    }
  };

  return (
    <>
      <PageHeader title="Account" subtitle="Your sign-in details" />
      <ErrorBox message={error} />
      <div className="mt-4 grid gap-4 lg:grid-cols-2">
        <Card className="space-y-3">
          <h2 className="text-sm font-semibold text-slate-700">Profile</h2>
          <Field label="Name"><input className={inputCls} value={profile.name} onChange={(e) => setProfile({ ...profile, name: e.target.value })} /></Field>
          <Field label="Email (used to sign in)"><input className={inputCls} value={profile.email} onChange={(e) => setProfile({ ...profile, email: e.target.value })} /></Field>
          <Button onClick={saveProfile}>Save profile</Button>
        </Card>
        <Card className="space-y-3">
          <h2 className="text-sm font-semibold text-slate-700">Change password</h2>
          <Field label="Current password"><input type="password" className={inputCls} autoComplete="current-password" value={pw.current_password} onChange={(e) => setPw({ ...pw, current_password: e.target.value })} /></Field>
          <Field label="New password (at least 8 characters)"><input type="password" className={inputCls} autoComplete="new-password" value={pw.new_password} onChange={(e) => setPw({ ...pw, new_password: e.target.value })} /></Field>
          <Field label="New password again"><input type="password" className={inputCls} autoComplete="new-password" value={pw.again} onChange={(e) => setPw({ ...pw, again: e.target.value })} /></Field>
          <Button onClick={changePassword} disabled={!pw.current_password || !pw.new_password}>Change password</Button>
        </Card>
      </div>
      <div className="mt-4">
        <Button variant="secondary" onClick={signOut}>Sign out</Button>
      </div>
    </>
  );
}
