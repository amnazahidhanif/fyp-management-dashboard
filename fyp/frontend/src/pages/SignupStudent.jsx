import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api.js";
import AuthCard from "../components/AuthCard.jsx";
import Field from "../components/Field.jsx";

export default function SignupStudent() {
  const [batches, setBatches] = useState([]);
  const [f, setF] = useState({ full_name: "", email: "", password: "", confirm: "", batch_id: "", reg_no: "", mobile: "" });
  const [error, setError] = useState("");
  const [done, setDone] = useState("");
  const [busy, setBusy] = useState(false);
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });

  useEffect(() => {
    api("/public/batches").then(setBatches).catch((e) => setError(e.message));
  }, []);

  async function onSubmit(e) {
    e.preventDefault();
    setError("");
    if (f.password !== f.confirm) return setError("The two passwords do not match");
    setBusy(true);
    try {
      const { confirm, batch_id, ...rest } = f;
      const r = await api("/auth/signup/student", { method: "POST", body: { ...rest, batch_id: Number(batch_id) } });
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
    <AuthCard title="Student sign-up" subtitle="Your account is activated after the coordinator approves it.">
      <form onSubmit={onSubmit}>
        <Field label="Full name"><input value={f.full_name} onChange={set("full_name")} required minLength={2} /></Field>
        <Field label="Email"><input type="email" value={f.email} onChange={set("email")} required /></Field>
        <Field label="Batch">
          <select value={f.batch_id} onChange={set("batch_id")} required>
            <option value="">Choose your batch</option>
            {batches.map((b) => <option key={b.batch_id} value={b.batch_id}>{b.batch_name} ({b.status})</option>)}
          </select>
        </Field>
        <Field label="Registration number" hint="For example FA23-BSE-041"><input value={f.reg_no} onChange={set("reg_no")} required minLength={3} /></Field>
        <Field label="Mobile"><input value={f.mobile} onChange={set("mobile")} required minLength={7} maxLength={20} /></Field>
        <Field label="Password" hint="At least 8 characters"><input type="password" value={f.password} onChange={set("password")} required minLength={8} maxLength={72} autoComplete="new-password" /></Field>
        <Field label="Confirm password"><input type="password" value={f.confirm} onChange={set("confirm")} required autoComplete="new-password" /></Field>
        {error && <div className="alert error" role="alert">{error}</div>}
        <button className="btn" disabled={busy}>{busy ? "Sending..." : "Sign up"}</button>
      </form>
      <p className="links">Already have an account? <Link to="/login">Log in</Link></p>
    </AuthCard>
  );
}
