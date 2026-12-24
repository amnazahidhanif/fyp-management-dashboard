import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useAuth } from "../auth.jsx";
import AuthCard from "../components/AuthCard.jsx";
import Field from "../components/Field.jsx";

export default function Login() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function onSubmit(e) {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      await login(email.trim(), password);
      navigate("/home");
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthCard title="Log in" subtitle="Final Year Project portal">
      <form onSubmit={onSubmit}>
        <Field label="Email">
          <input type="text" value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="username" required />
        </Field>
        <Field label="Password">
          <input type="password" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="current-password" required />
        </Field>
        {error && <div className="alert error" role="alert">{error}</div>}
        <button className="btn" disabled={busy}>{busy ? "Logging in..." : "Log in"}</button>
      </form>
      <p className="links">
        New here? <Link to="/signup/student">Student sign-up</Link> · <Link to="/signup/industry">Industry partner sign-up</Link>
      </p>
      <p className="muted small">Supervisors and panel members receive an invite link from the coordinator.</p>
    </AuthCard>
  );
}
