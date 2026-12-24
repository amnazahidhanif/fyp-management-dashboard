import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api } from "../api.js";

const ST = { Draft: "wait", Submitted: "info", Locked: "ok" };

export function PanelEvaluations() {
  const [d, setD] = useState(null);
  const [error, setError] = useState("");
  useEffect(() => { api("/panel/evaluations").then(setD).catch((e) => setError(e.message)); }, []);
  const cell = (g, ph) => {
    const state = g["phase" + ph], blocked = g[`phase${ph}_blocked`];
    return state ? <><span className={"pill " + ST[state]}>{state}</span> <Link to={`/panel/evaluate/${g.group_panel_id}/${ph}`}>Open</Link></>
      : blocked ? <span className="muted small" title={blocked}>not ready</span>
      : g.is_chair ? <Link className="btn small" to={`/panel/evaluate/${g.group_panel_id}/${ph}`}>Enter marks</Link> : <span className="muted small">chair enters</span>;
  };
  return (
    <div>
      <h1>Evaluations</h1>
      <p className="muted">The first member of each panel (the chair) enters the panel's marks for every student, as agreed by the panel.</p>
      {error && <div className="alert error">{error}</div>}
      {d && d.permission !== "Active" && <div className="alert info">You have no active evaluation permission. Ask the coordinator.</div>}
      {d && (d.groups.length === 0 ? <div className="empty">No groups on your panels yet.</div> : (
        <table>
          <thead><tr><th>Group</th><th>Panel</th><th>Your role</th><th>FYP-I</th><th>FYP-II</th></tr></thead>
          <tbody>{d.groups.map((g) => (
            <tr key={g.group_panel_id}><td><strong>{g.group_code}</strong></td><td>{g.panel_name}</td><td>{g.is_chair ? "Chair" : "Member"}</td><td>{cell(g, 1)}</td><td>{cell(g, 2)}</td></tr>))}</tbody>
        </table>
      ))}
    </div>
  );
}

export function EvaluateForm() {
  const { gp, phase } = useParams();
  const nav = useNavigate();
  const [f, setF] = useState(null);
  const [vals, setVals] = useState({});          // `${student}_${criterion}` -> string
  const [comments, setComments] = useState("");
  const [error, setError] = useState("");
  const [msg, setMsg] = useState("");
  const path = `/panel/evaluations/${gp}/${phase}`;

  function fill(form) {
    setF(form);
    const v = {};
    for (const [sid, row] of Object.entries(form.scores)) for (const [cid, s] of Object.entries(row)) v[`${sid}_${cid}`] = String(s.marks);
    setVals(v); setComments(form.comments || "");
  }
  useEffect(() => {
    let stale = false;
    api(path).then((x) => { if (!stale) fill(x); }).catch((e) => { if (!stale) setError(e.message); });
    return () => { stale = true; };
  }, [path]);

  const body = () => ({
    comments,
    scores: Object.entries(vals).filter(([, v]) => v !== "").map(([k, v]) => {
      const [sid, cid] = k.split("_");
      return { student_id: Number(sid), rubric_component_id: Number(cid), marks_obtained: Number(v) };
    }),
  });
  async function save(submit) {
    setError(""); setMsg("");
    try {
      fill(await api(path + (submit ? "/submit" : ""), { method: submit ? "POST" : "PUT", body: body() }));
      setMsg(submit ? "Submitted to the coordinator." : "Draft saved.");
    } catch (e) { setError(e.message); }
  }

  if (!f) return <div>{error ? <div className="alert error">{error}</div> : <p>Loading...</p>}</div>;
  const total = (sid) => f.criteria.reduce((n, c) => n + (Number(vals[`${sid}_${c.rubric_component_id}`]) || 0), 0);
  return (
    <div>
      <p><Link to="/panel/evaluations">&larr; Evaluations</Link></p>
      <h1>{f.group_code} · FYP-{f.phase === 1 ? "I" : "II"} <span className={"pill " + (ST[f.state] || "wait")}>{f.state || "Not started"}</span></h1>
      <p className="muted">{f.panel_name} · {f.batch_name}</p>
      {error && <div className="alert error" role="alert">{error}</div>}
      {msg && <div className="alert ok">{msg}</div>}
      {f.blocked && <div className="alert info">{f.blocked}</div>}
      {!f.is_chair && <div className="alert info">Only the panel chair enters marks. You can read them here.</div>}
      {f.is_chair && !f.has_permission && <div className="alert error">Your evaluation permission is not active.</div>}
      <table>
        <thead><tr><th>Criterion</th>{f.members.map((m) => <th key={m.student_id}>{m.name}</th>)}</tr></thead>
        <tbody>
          {f.criteria.map((c) => (
            <tr key={c.rubric_component_id}>
              <td>{c.name} <span className="muted small">/ {c.max_marks}</span></td>
              {f.members.map((m) => (
                <td key={m.student_id}>
                  <input aria-label={`${c.name} ${m.name}`} type="number" min="0" max={c.max_marks} step="0.5" style={{ width: 80 }} disabled={!f.editable}
                    value={vals[`${m.student_id}_${c.rubric_component_id}`] ?? ""} onChange={(e) => setVals({ ...vals, [`${m.student_id}_${c.rubric_component_id}`]: e.target.value })} />
                </td>))}
            </tr>))}
          <tr><td><strong>Panel total /100</strong></td>{f.members.map((m) => <td key={m.student_id}><strong>{total(m.student_id)}</strong></td>)}</tr>
          <tr><td className="muted">Supervisor mark /40</td>{f.members.map((m) => <td key={m.student_id} className="muted">{f.supervisor_marks[m.student_id] ?? "-"}</td>)}</tr>
        </tbody>
      </table>
      <textarea aria-label="Comments" placeholder="Panel comments (optional)" rows={2} value={comments} disabled={!f.editable} onChange={(e) => setComments(e.target.value)} style={{ width: "100%", marginTop: 12 }} />
      {f.editable && (
        <div className="inline-form">
          <button className="btn small ghost" onClick={() => save(false)}>Save draft</button>
          <button className="btn small" onClick={() => { if (window.confirm("Submit these marks? You cannot change them afterwards unless the coordinator sends them back.")) save(true); }}>Submit marks</button>
        </div>
      )}
      <button className="btn small ghost" style={{ marginTop: 12 }} onClick={() => nav("/panel/evaluations")}>Back</button>
    </div>
  );
}
