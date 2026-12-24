import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api } from "../api.js";

export default function SupervisorMarks() {
  const { id } = useParams();
  const [phase, setPhase] = useState(1);
  const [d, setD] = useState(null);
  const [vals, setVals] = useState({});
  const [rem, setRem] = useState({});
  const [error, setError] = useState("");
  const [msg, setMsg] = useState("");

  const apply = (x) => { setD(x); setVals(Object.fromEntries(x.rows.map((r) => [r.student_id, r.marks_obtained ?? ""]))); setRem(Object.fromEntries(x.rows.map((r) => [r.student_id, r.remarks ?? ""]))); };
  useEffect(() => {
    let stale = false;                      // ignore a response that arrives after the page or phase changed
    setD(null); setMsg(""); setError("");
    api(`/supervisor/groups/${id}/marks/${phase}`).then((x) => { if (!stale) apply(x); }).catch((e) => { if (!stale) setError(e.message); });
    return () => { stale = true; };
  }, [id, phase]);

  async function save() {
    setError(""); setMsg("");
    const marks = Object.entries(vals).filter(([, v]) => v !== "").map(([sid, v]) => ({ student_id: Number(sid), marks_obtained: Number(v), remarks: rem[sid] || null }));
    try { apply(await api(`/supervisor/groups/${id}/marks/${phase}`, { method: "PUT", body: { marks } })); setMsg("Marks saved."); } catch (e) { setError(e.message); }
  }

  return (
    <div>
      <p><Link to={`/supervisor/groups/${id}`}>&larr; Group progress</Link></p>
      <h1>Supervisor marks {d && <span className="pill info">{d.group_code}</span>}</h1>
      <div className="filters">
        <select aria-label="Phase" value={phase} onChange={(e) => setPhase(Number(e.target.value))}><option value={1}>FYP-I</option><option value={2}>FYP-II</option></select>
      </div>
      {error && <div className="alert error" role="alert">{error}</div>}
      {msg && <div className="alert ok">{msg}</div>}
      {d && (
        <>
          {d.blocked && <div className="alert info">{d.blocked}</div>}
          {d.locked && <div className="alert info">The evaluation is locked. Marks can no longer change.</div>}
          <table>
            <thead><tr><th>Student</th><th>Mark (out of 40)</th><th>Remarks</th></tr></thead>
            <tbody>{d.rows.map((r) => (
              <tr key={r.student_id}>
                <td><strong>{r.name}</strong><br /><small className="muted">{r.reg_no}</small></td>
                <td><input aria-label={`Mark for ${r.name}`} type="number" min="0" max="40" step="0.5" style={{ width: 90 }} disabled={d.locked || !!d.blocked} value={vals[r.student_id] ?? ""} onChange={(e) => setVals({ ...vals, [r.student_id]: e.target.value })} /></td>
                <td><input aria-label={`Remarks for ${r.name}`} disabled={d.locked || !!d.blocked} value={rem[r.student_id] ?? ""} onChange={(e) => setRem({ ...rem, [r.student_id]: e.target.value })} /></td>
              </tr>))}</tbody>
          </table>
          {!d.locked && !d.blocked && <button className="btn small" onClick={save}>Save marks</button>}
        </>
      )}
    </div>
  );
}
