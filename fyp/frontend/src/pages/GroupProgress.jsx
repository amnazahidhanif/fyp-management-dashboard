import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api, apiBlob } from "../api.js";
import ReportsTable from "../components/ReportsTable.jsx";
import StatusPill from "../components/StatusPill.jsx";

const today = () => new Date().toISOString().slice(0, 10);
const blank = () => ({ report_date: today(), implementation_pct: "", completed_iterations: 0, issues: "", next_steps: "" });

export default function GroupProgress() {
  const { id } = useParams();
  const [data, setData] = useState(null);
  const [form, setForm] = useState(blank());
  const [editId, setEditId] = useState(null);
  const [error, setError] = useState("");
  const [msg, setMsg] = useState("");

  const load = useCallback(() => api(`/supervisor/groups/${id}/progress`).then(setData).catch((e) => setError(e.message)), [id]);
  useEffect(() => { load(); }, [load]);

  async function save(e) {
    e.preventDefault(); setError(""); setMsg("");
    const body = { ...form, implementation_pct: Number(form.implementation_pct), completed_iterations: Number(form.completed_iterations) };
    try {
      await api(`/supervisor/groups/${id}/reports` + (editId ? `/${editId}` : ""), { method: editId ? "PUT" : "POST", body });
      setMsg(editId ? "Report corrected." : "Report added.");
      setForm(blank()); setEditId(null); load();
    } catch (err) { setError(err.message); }
  }

  function correct(r) {
    setEditId(r.report_id);
    setForm({ report_date: r.report_date, implementation_pct: r.implementation_pct, completed_iterations: r.completed_iterations, issues: r.issues || "", next_steps: r.next_steps || "" });
  }

  async function download(m) {
    try { window.open(URL.createObjectURL(await apiBlob(`/supervisor/groups/${id}/milestones/${m.milestone_id}/file`)), "_blank"); }
    catch (err) { setError(err.message); }
  }

  if (!data) return <div>{error ? <div className="alert error">{error}</div> : <p>Loading...</p>}</div>;
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value });

  return (
    <div>
      <p><Link to="/supervisor/groups">&larr; My groups</Link></p>
      <h1>{data.group_code} <span className="pill info">{data.batch_name}</span></h1>
      {error && <div className="alert error" role="alert">{error}</div>}
      {msg && <div className="alert ok">{msg}</div>}

      <p><Link className="btn small" to={`/supervisor/groups/${id}/marks`}>Enter supervisor marks</Link></p>
      <h2>Milestones</h2>
      <table>
        <thead><tr><th>Milestone</th><th>Phase</th><th>Due</th><th>Status</th><th>Submitted</th><th></th></tr></thead>
        <tbody>
          {data.milestones.map((m) => (
            <tr key={m.milestone_id}>
              <td><strong>{m.title}</strong></td><td>{m.phase}</td><td>{m.due_date}</td><td><StatusPill status={m.status} /></td>
              <td>{m.submitted_at || "-"}</td>
              <td className="actions">{m.has_file && <button className="btn small ghost" onClick={() => download(m)}>Download</button>}</td>
            </tr>
          ))}
        </tbody>
      </table>

      <h2>Progress reports</h2>
      {data.status === "Active" ? (
        <form className="inline-form" onSubmit={save}>
          <input aria-label="Report date" type="date" value={form.report_date} max={today()} onChange={set("report_date")} required />
          <input aria-label="Implementation percent" type="number" min="0" max="100" step="0.01" placeholder="Implementation %" value={form.implementation_pct} onChange={set("implementation_pct")} required />
          <input aria-label="Completed iterations" type="number" min="0" placeholder="Iterations" value={form.completed_iterations} onChange={set("completed_iterations")} required />
          <input placeholder="Issues" value={form.issues} onChange={set("issues")} />
          <input placeholder="Next steps" value={form.next_steps} onChange={set("next_steps")} />
          <button className="btn small" type="submit">{editId ? "Save correction" : "Add report"}</button>
          {editId && <button className="btn small ghost" type="button" onClick={() => { setEditId(null); setForm(blank()); }}>Cancel</button>}
        </form>
      ) : <div className="alert info">Progress reports can only be written for active groups.</div>}
      <ReportsTable reports={data.reports} onEdit={data.status === "Active" ? correct : null} />
    </div>
  );
}
