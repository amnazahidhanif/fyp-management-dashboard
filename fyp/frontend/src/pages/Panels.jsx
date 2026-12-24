import { useEffect, useState } from "react";
import { api } from "../api.js";

const TYPES = ["defense", "technical", "poster", "industrial"];
const PERM_PILL = { Active: "ok", Revoked: "bad", None: "wait" };

function PanelCard({ panel, pool, groups, reload, setError, setNotice }) {
  const [editing, setEditing] = useState(false);
  const [form, setForm] = useState({ panel_name: panel.panel_name, panel_type: panel.panel_type, eval_date: panel.eval_date || "" });
  const [memberPick, setMemberPick] = useState("");
  const [groupPick, setGroupPick] = useState("");

  async function run(fn, ok) {
    setError(""); setNotice("");
    try { await fn(); if (ok) setNotice(ok); await reload(); } catch (e) { setError(e.message); }
  }

  const inPanel = new Set(panel.members.map((m) => m.panel_member_id));
  const placed = new Set(panel.groups.map((g) => g.group_id));
  const freeMembers = pool.filter((m) => !inPanel.has(m.panel_member_id) && m.account_status === "active");
  const freeGroups = groups.filter((g) => !placed.has(g.group_id) && g.supervisor_id);

  return (
    <div className="panel-card">
      <div className="panel-head">
        {editing ? (
          <div className="inline-form">
            <input value={form.panel_name} onChange={(e) => setForm({ ...form, panel_name: e.target.value })} />
            <select value={form.panel_type} onChange={(e) => setForm({ ...form, panel_type: e.target.value })}>
              {TYPES.map((t) => <option key={t}>{t}</option>)}
            </select>
            <input type="date" value={form.eval_date} onChange={(e) => setForm({ ...form, eval_date: e.target.value })} />
            <button className="btn small" onClick={() => run(async () => {
              await api(`/coordinator/panels/${panel.panel_id}`, { method: "PUT", body: { ...form, eval_date: form.eval_date || null } });
              setEditing(false);
            }, "Panel saved.")}>Save</button>
            <button className="btn small ghost" onClick={() => setEditing(false)}>Cancel</button>
          </div>
        ) : (
          <>
            <div>
              <h3>{panel.panel_name} <span className="pill info">{panel.panel_type}</span></h3>
              <p className="muted">Presentation date: {panel.eval_date || "not set"}{panel.has_evaluations && " · has evaluations"}</p>
            </div>
            <div className="card-actions">
              <button className="btn small ghost" onClick={() => setEditing(true)}>Edit</button>
              <button className="btn small danger" onClick={() => {
                if (window.confirm(`Delete ${panel.panel_name}?`)) run(() => api(`/coordinator/panels/${panel.panel_id}`, { method: "DELETE" }), "Panel deleted.");
              }}>Delete</button>
            </div>
          </>
        )}
      </div>

      <h4>Members</h4>
      <div className="chips">
        {panel.members.length === 0 && <span className="muted">No members yet.</span>}
        {panel.members.map((m) => (
          <span key={m.panel_member_id} className="chip">
            {m.full_name}{m.is_supervisor && " (supervisor)"}
            <button title="Remove" onClick={() => run(() => api(`/coordinator/panels/${panel.panel_id}/members/${m.panel_member_id}`, { method: "DELETE" }))}>×</button>
          </span>
        ))}
      </div>
      <div className="inline-add">
        <select aria-label={`Add member to ${panel.panel_name}`} value={memberPick} onChange={(e) => setMemberPick(e.target.value)}>
          <option value="">Add a member...</option>
          {freeMembers.map((m) => <option key={m.panel_member_id} value={m.panel_member_id}>{m.full_name}</option>)}
        </select>
        <button className="btn small" disabled={!memberPick} onClick={() => run(async () => {
          await api(`/coordinator/panels/${panel.panel_id}/members`, { method: "POST", body: { panel_member_id: Number(memberPick) } });
          setMemberPick("");
        })}>Add</button>
      </div>

      <h4>Groups</h4>
      {panel.groups.length === 0 ? <p className="muted">No groups allocated.</p> : (
        <table>
          <thead><tr><th>Group</th><th>Batch</th><th>Supervisor</th><th>Members</th><th></th></tr></thead>
          <tbody>
            {panel.groups.map((g) => (
              <tr key={g.group_id}>
                <td><strong>{g.group_code}</strong></td><td>{g.batch_name}</td><td>{g.supervisor}</td><td>{g.members.join(", ")}</td>
                <td className="actions">
                  {g.can_remove
                    ? <button className="btn small ghost" onClick={() => run(() => api(`/coordinator/panels/${panel.panel_id}/groups/${g.group_id}`, { method: "DELETE" }))}>Remove</button>
                    : <span className="muted">evaluated</span>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      <div className="inline-add">
        <select aria-label={`Add group to ${panel.panel_name}`} value={groupPick} onChange={(e) => setGroupPick(e.target.value)}>
          <option value="">Add a group...</option>
          {freeGroups.map((g) => <option key={g.group_id} value={g.group_id}>{g.group_code} ({g.supervisor})</option>)}
        </select>
        <button className="btn small" disabled={!groupPick} onClick={() => run(async () => {
          await api(`/coordinator/panels/${panel.panel_id}/groups`, { method: "POST", body: { group_id: Number(groupPick) } });
          setGroupPick("");
        })}>Allocate</button>
      </div>
    </div>
  );
}

export default function Panels() {
  const [panels, setPanels] = useState(null);
  const [pool, setPool] = useState([]);
  const [groups, setGroups] = useState([]);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [form, setForm] = useState({ panel_name: "", panel_type: "defense", eval_date: "" });

  async function reload() {
    const [p, m, g] = await Promise.all([api("/coordinator/panels"), api("/coordinator/panel-members"), api("/coordinator/groups")]);
    setPanels(p); setPool(m); setGroups(g);
  }
  useEffect(() => { reload().catch((e) => setError(e.message)); }, []);

  async function create(e) {
    e.preventDefault(); setError(""); setNotice("");
    try {
      await api("/coordinator/panels", { method: "POST", body: { ...form, eval_date: form.eval_date || null } });
      setForm({ panel_name: "", panel_type: "defense", eval_date: "" });
      setNotice("Panel created.");
      await reload();
    } catch (err) { setError(err.message); }
  }

  async function permission(pm, action) {
    setError(""); setNotice("");
    try {
      await api(`/coordinator/panel-members/${pm.panel_member_id}/permission/${action}`, { method: "POST" });
      setNotice(`Evaluation permission ${action === "grant" ? "granted to" : "revoked from"} ${pm.full_name}.`);
      await reload();
    } catch (err) { setError(err.message); }
  }

  return (
    <div>
      <h1>Panels</h1>
      <p className="muted">Build evaluation panels, set the presentation date and allocate groups. A supervisor can never sit on the panel that evaluates their own group.</p>
      {error && <div className="alert error">{error}</div>}
      {notice && <div className="alert ok">{notice}</div>}

      <form className="inline-form" onSubmit={create}>
        <input placeholder="Panel name" value={form.panel_name} onChange={(e) => setForm({ ...form, panel_name: e.target.value })} required />
        <select value={form.panel_type} onChange={(e) => setForm({ ...form, panel_type: e.target.value })}>
          {TYPES.map((t) => <option key={t}>{t}</option>)}
        </select>
        <input type="date" value={form.eval_date} onChange={(e) => setForm({ ...form, eval_date: e.target.value })} />
        <button className="btn small" type="submit">Create panel</button>
      </form>

      {panels === null ? <p>Loading...</p> : panels.map((p) => (
        <PanelCard key={p.panel_id} panel={p} pool={pool} groups={groups} reload={reload} setError={setError} setNotice={setNotice} />
      ))}

      <h2>Evaluation permission</h2>
      <p className="muted">Only panel members with an active permission can enter evaluations.</p>
      <table>
        <thead><tr><th>Name</th><th>Role</th><th>Panels</th><th>Permission</th><th></th></tr></thead>
        <tbody>
          {pool.map((m) => (
            <tr key={m.panel_member_id}>
              <td><strong>{m.full_name}</strong><br /><small className="muted">{m.email}</small></td>
              <td>{m.is_supervisor ? "Supervisor + panel" : "Panel member"}</td>
              <td>{m.panels}</td>
              <td><span className={"pill " + PERM_PILL[m.permission]}>{m.permission}</span></td>
              <td className="actions">
                {m.permission !== "Active" && <button className="btn small" onClick={() => permission(m, "grant")}>Grant</button>}
                {m.permission === "Active" && <button className="btn small ghost" onClick={() => permission(m, "revoke")}>Revoke</button>}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
