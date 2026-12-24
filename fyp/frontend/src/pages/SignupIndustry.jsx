import { useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api.js";
import AuthCard from "../components/AuthCard.jsx";
import Field from "../components/Field.jsx";

export default function SignupIndustry() {
  const [f, setF] = useState({ full_name: "", email: "", password: "", confirm: "", company_name: "", designation: "", sector: "", contact_phone: "" });
  const [error, setError] = useState("");
  const [done, setDone] = useState("");
  const [busy, setBusy] = useState(false);
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });

  async function onSubmit(e) {
    e.preventDefault();
    setError("");
    if (f.password !== f.confirm) return setError("The two passwords do not match");
    setBusy(true);
    try {
      const { confirm, ...rest } = f;
      const r = await api("/auth/signup/industry", { method: "POST", body: rest });
      setDone(r.message);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  if (done)
    return (
      <AuthCard title="Thank you">
        <div className="alert ok">{done}</div>
        <p className="links"><Link to="/login">Back to log in</Link></p>
      </AuthCard>
    );

  return (
    <AuthCard title="Industry partner sign-up" subtitle="Submit project ideas for student groups. The coordinator approves new partners.">
      <form onSubmit={onSubmit}>
        <Field label="Your full name"><input value={f.full_name} onChange={set("full_name")} required minLength={2} /></Field>
        <Field label="Email"><input type="email" value={f.email} onChange={set("email")} required /></Field>
        <Field label="Company"><input value={f.company_name} onChange={set("company_name")} required minLength={2} /></Field>
        <Field label="Your designation"><input value={f.designation} onChange={set("designation")} required minLength={2} /></Field>
        <Field label="Sector" hint="For example Software, Healthcare, Telecom"><input value={f.sector} onChange={set("sector")} required minLength={2} /></Field>
        <Field label="Contact phone"><input value={f.contact_phone} onChange={set("contact_phone")} required minLength={7} maxLength={20} /></Field>
        <Field label="Password" hint="At least 8 characters"><input type="password" value={f.password} onChange={set("password")} required minLength={8} maxLength={72} autoComplete="new-password" /></Field>
        <Field label="Confirm password"><input type="password" value={f.confirm} onChange={set("confirm")} required autoComplete="new-password" /></Field>
        {error && <div className="alert error" role="alert">{error}</div>}
        <button className="btn" disabled={busy}>{busy ? "Sending..." : "Sign up"}</button>
      </form>
      <p className="links">Already have an account? <Link to="/login">Log in</Link></p>
    </AuthCard>
  );
}
