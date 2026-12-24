import { useCallback, useEffect, useState } from "react";
import { api } from "../api.js";
import { ROLE_LABEL } from "../auth.jsx";

function Details({ u }) {
  const d = u.details || {};
  if (u.role === "student") return <>Reg no {d.reg_no} · {d.batch} · {d.mobile}</>;
  return <>{d.company} · {d.designation} · {d.sector} · {d.phone}</>;
}

export default function Approvals() {
  const [rows, setRows] = useState(null);
  const [error, setError] = useState("");
  const [msg, setMsg] = useState("");
  const [busyId, setBusyId] = useState(null);

  const load = useCallback(() => {
    api("/coordinator/pending-users").then(setRows).catch((e) => setError(e.message));
  }, []);
  useEffect(load, [load]);

  async function decide(u, action) {
    setError("");
    setMsg("");
    setBusyId(u.user_id);
    try {
      const r = await api(`/coordinator/users/${u.user_id}/${action}`, { method: "POST" });
      setMsg(r.message);
      load();
    } catch (e) {
      setError(e.message);
      load();
    } finally {
      setBusyId(null);
    }
  }

  return (
    <div>
      <h1>Sign-up approvals</h1>
      <p className="muted">Students and industry partners cannot log in until you approve them.</p>
      {msg && <div className="alert ok">{msg}</div>}
      {error && <div className="alert error" role="alert">{error}</div>}
      {rows === null ? (
        <p>Loading...</p>
      ) : rows.length === 0 ? (
        <div className="empty">No sign-ups are waiting.</div>
      ) : (
        <table>
          <thead><tr><th>Name</th><th>Email</th><th>Type</th><th>Details</th><th></th></tr></thead>
          <tbody>
            {rows.map((u) => (
              <tr key={u.user_id}>
                <td>{u.full_name}</td>
                <td>{u.email}</td>
                <td>{ROLE_LABEL[u.role]}</td>
                <td className="muted"><Details u={u} /></td>
                <td className="actions">
                  <button className="btn small" disabled={busyId === u.user_id} onClick={() => decide(u, "approve")}>Approve</button>
                  <button className="btn small danger" disabled={busyId === u.user_id} onClick={() => decide(u, "reject")}>Reject</button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
