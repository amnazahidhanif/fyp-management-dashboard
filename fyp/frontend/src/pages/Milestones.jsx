import { useCallback, useEffect, useState } from "react";
import { api, apiBlob } from "../api.js";
import StatusPill from "../components/StatusPill.jsx";

const EMPTY = { batch_id: "", title: "", phase: "FYP-I", due_date: "", description: "" };
const toInput = (s) => s.replace(" ", "T");

export default function Milestones() {
  const [batches, setBatches] = useState([]);
  const [filter, setFilter] = useState("");
  const [rows, setRows] = useState(null);
  const [form, setForm] = useState(EMPTY);
  const [editId, setEditId] = useState(null);
  const [open, setOpen] = useState(null);       // tracker
  const [error, setError] = useState("");
  const [msg, setMsg] = useState("");

  const load = useCallback(async () => {
    try {
      setRows(await api("/coordinator/milestones" + (filter ? `?batch_id=${filter}` : "")));
      if (open) setOpen(await api(`/coordinator/milestones/${open.milestone.milestone_id}/tracker`));
    } catch (e) { setError(e.message); }
  }, [filter]);   // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { api("/coordinator/batches").then(setBatches).catch((e) => setError(e.message)); }, []);
  useEffect(() => { load(); }, [load]);

  async function save(e) {
    e.preventDefault(); setError(""); setMsg("");
    try {
      if (editId) {
        await api(`/coordinator/milestones/${editId}`, { method: "PUT", body: { title: form.title, phase: form.phase, due_date: form.due_date, description: form.description } });
        setMsg("Milestone saved.");
      } else {
        await api("/coordinator/milestones", { method: "POST", body: { ...form, batch_id: Number(form.batch_id) } });
        setMsg("Milestone created.");
      }
      setForm(EMPTY); setEditId(null); load();
    } catch (err) { setError(err.message); }
  }

  async function remove(m) {
    if (!window.confirm(`Delete "${m.title}"?`)) return;
    setError(""); setMsg("");
    try { await api(`/coordinator/milestones/${m.milestone_id}`, { method: "DELETE" }); setMsg("Milestone deleted."); if (open?.milestone.milestone_id === m.milestone_id) setOpen(null); load(); }
    catch (err) { setError(err.message); }
  }

  async function tracker(m) {
    setError("");
    try { setOpen(await api(`/coordinator/milestones/${m.milestone_id}/tracker`)); } catch (err) { setError(err.message); }
  }

  async function download(r) {
    try { window.open(URL.createObjectURL(await apiBlob(`/coordinator/milestones/${open.milestone.milestone_id}/groups/${r.group_id}/file`)), "_blank"); }
    catch (err) { setError(err.message); }
  }

  function edit(m) {
    setEditId(m.milestone_id);
    setForm({ batch_id: m.batch_id, title: m.title, phase: m.phase, due_date: toInput(m.due_date), description: m.description || "" });
    window.scrollTo(0, 0);
  }

  return (
    <div>
      <h1>Milestones</h1>
      <p className="muted">Deadlines for each batch. Groups upload their files against them; the tracker shows who is on time, late or missing.</p>
      {error && <div className="alert error" role="alert">{error}</div>}
      {msg && <div className="alert ok">{msg}</div>}

      <form className="inline-form" onSubmit={save}>
        <select aria-label="Batch" value={form.batch_id} onChange={(e) => setForm({ ...form, batch_id: e.target.value })} required disabled={!!editId}>
          <option value="">Batch...</option>
          {batches.map((b) => <option key={b.batch_id} value={b.batch_id}>{b.batch_name}</option>)}
        </select>
        <input placeholder="Title" value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} required />
        <select aria-label="Phase" value={form.phase} onChange={(e) => setForm({ ...form, phase: e.target.value })}>
          <option>FYP-I</option><option>FYP-II</option>
        </select>
        <input aria-label="Due date" type="datetime-local" value={form.due_date} onChange={(e) => setForm({ ...form, due_date: e.target.value })} required />
        <input placeholder="Description (optional)" value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} />
        <button className="btn small" type="submit">{editId ? "Save milestone" : "Add milestone"}</button>
        {editId && <button className="btn small ghost" type="button" onClick={() => { setEditId(null); setForm(EMPTY); }}>Cancel</button>}
      </form>

      <div className="filters">
        <select aria-label="Filter by batch" value={filter} onChange={(e) => { setFilter(e.target.value); setOpen(null); }}>
          <option value="">All batches</option>
          {batches.map((b) => <option key={b.batch_id} value={b.batch_id}>{b.batch_name}</option>)}
        </select>
      </div>

      {rows === null ? <p>Loading...</p> : (
        <table>
          <thead><tr><th>Milestone</th><th>Batch</th><th>Phase</th><th>Due</th><th>On time</th><th>Late</th><th>Missing</th><th>Pending</th><th></th></tr></thead>
          <tbody>
            {rows.map((m) => (
              <tr key={m.milestone_id}>
                <td><strong>{m.title}</strong></td><td>{m.batch_name}</td><td>{m.phase}</td><td>{m.due_date}</td>
                <td>{m.on_time}</td><td>{m.late}</td><td>{m.missing}</td><td>{m.pending}</td>
                <td className="actions">
                  <button className="btn small ghost" onClick={() => tracker(m)}>Tracker</button>{" "}
                  <button className="btn small ghost" onClick={() => edit(m)}>Edit</button>{" "}
                  <button className="btn small danger" disabled={!m.can_delete} title={m.can_delete ? "" : "Groups have submitted"} onClick={() => remove(m)}>Delete</button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      {open && (
        <div className="panel-card">
          <div className="panel-head">
            <div><h3>{open.milestone.title} <span className="pill info">{open.milestone.batch_name}</span></h3>
              <p className="muted">Due {open.milestone.due_date}</p></div>
            <button className="btn small ghost" onClick={() => setOpen(null)}>Close</button>
          </div>
          <table>
            <thead><tr><th>Group</th><th>Status</th><th>Submitted</th><th></th></tr></thead>
            <tbody>
              {open.rows.map((r) => (
                <tr key={r.group_id}>
                  <td><strong>{r.group_code}</strong></td><td><StatusPill status={r.status} /></td>
                  <td>{r.submitted_at || <span className="muted">-</span>}</td>
                  <td className="actions">{r.has_file && <button className="btn small ghost" onClick={() => download(r)}>Download</button>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
