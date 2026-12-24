import { useCallback, useEffect, useState } from "react";
import { api, apiBlob } from "../api.js";

const OUT = { Accepted: "ok", Revise: "wait", Rejected: "bad" };
const TYPES = ["Proposal", "Project Proposal", "FYP-I Report", "Final Report"];

export default function Proposals() {
  const [rows, setRows] = useState(null);
  const [docs, setDocs] = useState([]);
  const [open, setOpen] = useState(null);
  const [reason, setReason] = useState("");
  const [form, setForm] = useState({ group_id: "", document_type: "FYP-I Report", turnitin_pct: "" });
  const [file, setFile] = useState(null);
  const [error, setError] = useState("");
  const [msg, setMsg] = useState("");

  const load = useCallback(async () => {
    try { setRows(await api("/coordinator/proposals")); setDocs(await api("/coordinator/documents")); } catch (e) { setError(e.message); }
  }, []);
  useEffect(() => { load(); }, [load]);

  async function view(r) { setError(""); try { setOpen(await api(`/coordinator/proposals/${r.proposal_id}`)); setReason(""); } catch (e) { setError(e.message); } }
  async function file_(r) { try { window.open(URL.createObjectURL(await apiBlob(`/coordinator/proposals/${r.proposal_id}/file`)), "_blank"); } catch (e) { setError(e.message); } }
  async function decide(outcome) {
    setError(""); setMsg("");
    try {
      await api(`/coordinator/proposals/${open.proposal_id}/decision`, { method: "POST", body: { outcome, reason } });
      setMsg(`Proposal ${outcome.toLowerCase()}.`); setOpen(null); load();
    } catch (e) { setError(e.message); }
  }
  async function addCheck(e) {
    e.preventDefault(); setError(""); setMsg("");
    const fd = new FormData();
    Object.entries(form).forEach(([k, v]) => fd.append(k, v));
    fd.append("file", file);
    try { await (await import("../api.js")).apiForm("/coordinator/documents", fd); setMsg("Turnitin result recorded."); setFile(null); setForm({ ...form, turnitin_pct: "" }); load(); }
    catch (err) { setError(err.message); }
  }

  return (
    <div>
      <h1>Proposals and documents</h1>
      {error && <div className="alert error" role="alert">{error}</div>}
      {msg && <div className="alert ok">{msg}</div>}

      <h2>Proposals</h2>
      {rows === null ? <p>Loading...</p> : rows.length === 0 ? <div className="empty">No proposals yet.</div> : (
        <table>
          <thead><tr><th>Group</th><th>Batch</th><th>Version</th><th>Title</th><th>Similarity</th><th>Outcome</th><th></th></tr></thead>
          <tbody>{rows.map((r) => (
            <tr key={r.proposal_id}>
              <td><strong>{r.group_code}</strong></td><td>{r.batch_name}</td><td>{r.version_no}</td><td>{r.title}</td>
              <td>{r.similarity_pct ?? "-"}%{r.flagged && <span className="pill bad"> flagged</span>}</td>
              <td>{r.outcome ? <span className={"pill " + OUT[r.outcome]}>{r.outcome}</span> : <span className="pill wait">Waiting</span>}{r.deferred && <span className="pill info"> deferred</span>}</td>
              <td className="actions"><button className="btn small ghost" onClick={() => view(r)}>{r.outcome ? "View" : "Review"}</button></td>
            </tr>))}</tbody>
        </table>
      )}

      {open && (
        <div className="panel-card">
          <div className="panel-head"><h3>{open.title} <span className="muted">version {open.version_no}</span></h3><button className="btn small ghost" onClick={() => setOpen(null)}>Close</button></div>
          <p><strong>Problem:</strong> {open.problem_statement}</p>
          <p><strong>Objectives:</strong> {open.objectives}</p>
          <p><strong>Scope:</strong> {open.scope_description}</p>
          <p>Similarity <strong>{open.similarity_pct}%</strong>{open.flagged && <span className="pill bad"> flagged</span>}</p>
          {open.matches.length > 0 && <p className="small muted">Closest archived work: {open.matches.join("; ")}</p>}
          <button className="btn small ghost" onClick={() => file_(open)}>Open the PDF</button>
          {open.outcome === null ? (
            <div className="inline-form">
              <input placeholder="Reason (needed unless accepting)" value={reason} onChange={(e) => setReason(e.target.value)} />
              <button className="btn small" onClick={() => decide("Accepted")}>Accept</button>
              <button className="btn small ghost" onClick={() => decide("Revise")}>Ask to revise</button>
              <button className="btn small danger" onClick={() => decide("Rejected")}>Reject</button>
            </div>
          ) : <p>Decision: <span className={"pill " + OUT[open.outcome]}>{open.outcome}</span>{open.decision_reason && ` · ${open.decision_reason}`}</p>}
        </div>
      )}

      <h2>Turnitin checks</h2>
      <form className="inline-form" onSubmit={addCheck}>
        <select aria-label="Group" value={form.group_id} onChange={(e) => setForm({ ...form, group_id: e.target.value })} required>
          <option value="">Group...</option>
          {docs.map((d) => <option key={d.group_id} value={d.group_id}>{d.group_code}</option>)}
        </select>
        <select aria-label="Document type" value={form.document_type} onChange={(e) => setForm({ ...form, document_type: e.target.value })}>{TYPES.map((t) => <option key={t}>{t}</option>)}</select>
        <input aria-label="Turnitin percent" type="number" min="0" max="100" step="0.01" placeholder="Turnitin %" value={form.turnitin_pct} onChange={(e) => setForm({ ...form, turnitin_pct: e.target.value })} required />
        <input aria-label="Checked PDF" type="file" accept="application/pdf" onChange={(e) => setFile(e.target.files[0])} required />
        <button className="btn small" type="submit" disabled={!file}>Record result</button>
      </form>
      <p className="muted small">A document passes at 17% or less. Industry groups use "Project Proposal"; groups with their own proposal use "Proposal".</p>
      <table>
        <thead><tr><th>Group</th><th>Project</th><th>Checks</th></tr></thead>
        <tbody>{docs.map((d) => (
          <tr key={d.group_id}><td><strong>{d.group_code}</strong></td><td>{d.kind}</td>
            <td>{d.checks.length === 0 ? <span className="muted">none</span> : d.checks.map((c) => <span key={c.doc_check_id} className={"pill " + (c.status === "Pass" ? "ok" : "bad")} title={c.received_on} style={{ marginRight: 6 }}>{c.document_type} {c.turnitin_pct}%</span>)}</td></tr>))}</tbody>
      </table>
    </div>
  );
}
