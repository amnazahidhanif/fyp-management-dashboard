import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api } from "../api.js";
import { ROLE_LABEL } from "../auth.jsx";
import AuthCard from "../components/AuthCard.jsx";
import Field from "../components/Field.jsx";

export default function AcceptInvite() {
  const [params] = useSearchParams();
  const token = params.get("token") || "";
  const [info, setInfo] = useState(null);
  const [loadError, setLoadError] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [error, setError] = useState("");
  const [done, setDone] = useState(false);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!token) return setLoadError("This invite link is incomplete.");
    api(`/auth/invite/${encodeURIComponent(token)}`).then(setInfo).catch((e) => setLoadError(e.message));
  }, [token]);

  async function onSubmit(e) {
    e.preventDefault();
    setError("");
    if (password !== confirm) return setError("The two passwords do not match");
    setBusy(true);
    try {
      await api("/auth/accept-invite", { method: "POST", body: { token, password } });
      setDone(true);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  if (loadError)
    return (
      <AuthCard title="Invite problem">
        <div className="alert error">{loadError}</div>
        <p className="links"><Link to="/login">Go to log in</Link></p>
      </AuthCard>
    );
  if (!info) return <AuthCard title="Checking your invite..." />;
  if (done)
    return (
      <AuthCard title="All set">
        <div className="alert ok">Your password is saved. You can log in now.</div>
        <p className="links"><Link className="btn inline" to="/login">Log in</Link></p>
      </AuthCard>
    );

  return (
    <AuthCard title={`Welcome, ${info.full_name}`} subtitle={`You were invited as ${ROLE_LABEL[info.role] || info.role}. Choose a password for ${info.email}.`}>
      <form onSubmit={onSubmit}>
        <Field label="New password" hint="At least 8 characters"><input type="password" value={password} onChange={(e) => setPassword(e.target.value)} required minLength={8} maxLength={72} autoComplete="new-password" /></Field>
        <Field label="Confirm password"><input type="password" value={confirm} onChange={(e) => setConfirm(e.target.value)} required autoComplete="new-password" /></Field>
        {error && <div className="alert error" role="alert">{error}</div>}
        <button className="btn" disabled={busy}>{busy ? "Saving..." : "Set password"}</button>
      </form>
    </AuthCard>
  );
}
