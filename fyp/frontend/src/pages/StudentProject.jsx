import { useCallback, useEffect, useState } from "react";
import { api, apiForm } from "../api.js";

const OUT = { Accepted: "ok", Revise: "wait", Rejected: "bad" };
const BLANK = { title: "", problem_statement: "", objectives: "", scope_description: "" };

export default function StudentProject() {
  const [v, setV] = useState(null);
  const [ideas, setIdeas] = useState([]);
  const [form, setForm] = useState(BLANK);
  const [file, setFile] = useState(null);
  const [error, setError] = useState("");
  const [msg, setMsg] = useState("");
  const [noGroup, setNoGroup] = useState(false);

  const load = useCallback(async () => {
    try {
      const p = await api("/student/project");
      setV(p);
      if (p.can_choose) setIdeas(await api("/student/projects"));
    } catch (e) { if (e.message.includes("not in a group")) setNoGroup(true); else setError(e.message); }
  }, []);
  useEffect(() => { load(); }, [load]);

  async function run(fn, ok) {
    setError(""); setMsg("");
    try { await fn(); if (ok) setMsg(ok); await load(); } catch (e) { setError(e.message); }
  }

  const choose = (p) => run(() => api("/student/project/choose", { method: "POST", body: { project_id: p.project_id } }), `You took "${p.title}".`);
  const release = () => run(() => api("/student/project/choose", { method: "DELETE" }), "Project given back.");
  function send(e) {
    e.preventDefault();
    const fd = new FormData();
    Object.entries(form).forEach(([k, val]) => fd.append(k, val));
    fd.append("file", file);
    run(async () => { await apiForm("/student/project/proposals", fd); setForm(BLANK); setFile(null); }, "Proposal submitted. The coordinator will decide.");
  }
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value });

  if (noGroup) return <div><h1>My project</h1><div className="alert info">Join or create a group first.</div></div>;
  if (!v) return <div>{error ? <div className="alert error">{error}</div> : <p>Loading...</p>}</div>;

  return (
    <div>
      <h1>My project <span className="pill info">{v.group_code}</span></h1>
      {error && <div className="alert error" role="alert">{error}</div>}
      {msg && <div className="alert ok">{msg}</div>}
      <div className="alert info">{v.notice}</div>

      {v.kind === "industrial" && (
        <div className="panel-card">
          <h3>{v.project.title}</h3>
          <p className="muted">{v.project.company_name} · {v.project.difficulty_level} · {v.project.duration}</p>
          <p>{v.project.description}</p>
          <p><strong>Deliverables:</strong> {v.project.expected_deliverables}</p>
          <button className="btn small ghost" onClick={release}>Give this idea back</button>
        </div>
      )}

      {v.kind === "none" && v.can_choose && (
        <>
          <h2>Option 1: take an industry idea</h2>
          {ideas.length === 0 ? <div className="empty">No approved ideas are free right now.</div> : ideas.map((p) => (
            <div className="panel-card" key={p.project_id}>
              <div className="panel-head">
                <div><h3>{p.title}</h3><p className="muted">{p.company_name} · {p.difficulty_level} · {p.duration}</p></div>
                <button className="btn small" onClick={() => choose(p)}>Take this idea</button>
              </div>
              <p>{p.description}</p>
            </div>
          ))}
        </>
      )}

      {(v.kind === "none" && v.can_submit || (v.kind === "own" && v.can_submit)) && (
        <>
          <h2>{v.kind === "none" ? "Option 2: submit your own proposal" : "Submit a new version"}</h2>
          <form className="stack" onSubmit={send}>
            <input placeholder="Title" value={form.title} onChange={set("title")} required minLength={3} />
            <textarea placeholder="Problem statement" rows={3} value={form.problem_statement} onChange={set("problem_statement")} required minLength={10} />
            <textarea placeholder="Objectives" rows={3} value={form.objectives} onChange={set("objectives")} required minLength={10} />
            <textarea placeholder="Scope" rows={3} value={form.scope_description} onChange={set("scope_description")} required minLength={10} />
            <label>Proposal PDF <input aria-label="Proposal PDF" type="file" accept="application/pdf" onChange={(e) => setFile(e.target.files[0])} required /></label>
            <button className="btn small" type="submit" disabled={!file}>Submit proposal</button>
          </form>
        </>
      )}

      {v.proposals.length > 0 && (
        <>
          <h2>Your proposals</h2>
          {v.proposals.map((p) => (
            <div className="panel-card" key={p.proposal_id}>
              <h3>Version {p.version_no}: {p.title} {p.outcome ? <span className={"pill " + OUT[p.outcome]}>{p.outcome}</span> : <span className="pill wait">Waiting</span>}</h3>
              <p className="muted">Submitted {p.submitted_on} · similarity {p.similarity_pct ?? "-"}%{p.flagged && " (flagged: limit " + v.similarity_flag_pct + "%)"}{p.lock_until && ` · idea locked until ${p.lock_until}`}</p>
              {p.matches.length > 0 && <p className="small">Closest existing work: {p.matches.join("; ")}</p>}
              {p.decision_reason && <div className="alert info">Coordinator: {p.decision_reason}</div>}
            </div>
          ))}
        </>
      )}

      {v.doc_checks.length > 0 && (
        <>
          <h2>Turnitin checks</h2>
          <table>
            <thead><tr><th>Document</th><th>Date</th><th>Similarity</th><th>Result</th></tr></thead>
            <tbody>{v.doc_checks.map((c) => (
              <tr key={c.doc_check_id}><td>{c.document_type}</td><td>{c.received_on}</td><td>{c.turnitin_pct}%</td>
                <td><span className={"pill " + (c.status === "Pass" ? "ok" : "bad")}>{c.status}</span></td></tr>))}</tbody>
          </table>
          <p className="muted small">A document passes at {v.turnitin_limit}% or less.</p>
        </>
      )}
    </div>
  );
}
