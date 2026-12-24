import { useCallback, useEffect, useState } from "react";
import { api } from "../api.js";
import { ROLE_LABEL } from "../auth.jsx";
import Field from "../components/Field.jsx";

function InviteBox({ invite, onClose }) {
  const [copied, setCopied] = useState(false);
  async function copy() {
    try {
      await navigator.clipboard.writeText(invite.invite_url);
      setCopied(true);
    } catch {
      /* the user can still select and copy the text */
    }
  }
  return (
    <div className="alert ok invite-box">
      <strong>Invite link for {invite.email}</strong>
      <p className="muted small">Emails are not sent yet. Copy this link and send it to them yourself. It works once and expires on {invite.expires_on} (UTC).</p>
      <input readOnly value={invite.invite_url} onFocus={(e) => e.target.select()} />
      <div>
        <button className="btn small" onClick={copy}>{copied ? "Copied" : "Copy link"}</button>{" "}
        <button className="btn small ghost" onClick={onClose}>Close</button>
      </div>
    </div>
  );
}

const EMPTY = { full_name: "", email: "", role: "supervisor", designation: "", department: "", also_panel_member: false };

export default function Staff() {
  const [rows, setRows] = useState(null);
  const [f, setF] = useState(EMPTY);
  const [invite, setInvite] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const set = (k) => (e) => setF({ ...f, [k]: e.target.type === "checkbox" ? e.target.checked : e.target.value });

  const load = useCallback(() => {
    api("/coordinator/staff").then(setRows).catch((e) => setError(e.message));
  }, []);
  useEffect(load, [load]);

  async function onCreate(e) {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      const body = { ...f, also_panel_member: f.role === "supervisor" && f.also_panel_member };
      setInvite(await api("/coordinator/staff", { method: "POST", body }));
      setF(EMPTY);
      load();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function resend(u) {
    setError("");
    try {
      setInvite(await api(`/coordinator/staff/${u.user_id}/resend-invite`, { method: "POST" }));
      load();
    } catch (err) {
      setError(err.message);
    }
  }

  return (
    <div>
      <h1>Staff</h1>
      <p className="muted">Supervisors and panel members have no sign-up form. Create their account here and send them the invite link.</p>
      {invite && <InviteBox invite={invite} onClose={() => setInvite(null)} />}
      {error && <div className="alert error" role="alert">{error}</div>}

      <form className="panel-form" onSubmit={onCreate}>
        <h2>Add a staff member</h2>
        <div className="grid2">
          <Field label="Full name"><input value={f.full_name} onChange={set("full_name")} required minLength={2} /></Field>
          <Field label="Email"><input type="email" value={f.email} onChange={set("email")} required /></Field>
          <Field label="Role">
            <select value={f.role} onChange={set("role")}>
              <option value="supervisor">Supervisor</option>
              <option value="panel_member">Panel member</option>
            </select>
          </Field>
          <Field label="Designation"><input value={f.designation} onChange={set("designation")} required minLength={2} placeholder="Assistant Professor" /></Field>
          <Field label="Department"><input value={f.department} onChange={set("department")} required minLength={2} placeholder="Computer Science" /></Field>
          {f.role === "supervisor" && (
            <label className="check">
              <input type="checkbox" checked={f.also_panel_member} onChange={set("also_panel_member")} />
              Also sits on evaluation panels
            </label>
          )}
        </div>
        <button className="btn" disabled={busy}>{busy ? "Creating..." : "Create and get invite link"}</button>
      </form>

      <h2>All staff</h2>
      {rows === null ? (
        <p>Loading...</p>
      ) : (
        <table>
          <thead><tr><th>Name</th><th>Email</th><th>Role</th><th>Status</th><th></th></tr></thead>
          <tbody>
            {rows.map((u) => (
              <tr key={u.user_id}>
                <td>{u.full_name}</td>
                <td>{u.email}</td>
                <td>{ROLE_LABEL[u.role]}</td>
                <td>
                  {u.account_status === "active" && <span className="pill ok">Active</span>}
                  {u.account_status === "invited" && (
                    <span className={"pill " + (u.invite_status === "expired" ? "bad" : "wait")}>
                      {u.invite_status === "expired" ? "Invite expired" : "Invite pending"}
                    </span>
                  )}
                </td>
                <td className="actions">
                  {u.account_status === "invited" && <button className="btn small ghost" onClick={() => resend(u)}>New invite link</button>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
