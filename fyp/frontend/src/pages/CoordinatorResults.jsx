import { useCallback, useEffect, useState } from "react";
import { api, apiBlob } from "../api.js";

const ST = { Draft: "wait", Submitted: "info", Locked: "ok" };

export default function CoordinatorResults() {
  const [evs, setEvs] = useState(null);
  const [res, setRes] = useState([]);
  const [error, setError] = useState("");
  const [msg, setMsg] = useState("");

  const load = useCallback(async () => {
    try { setEvs(await api("/coordinator/evaluations")); setRes(await api("/coordinator/results")); } catch (e) { setError(e.message); }
  }, []);
  useEffect(() => { load(); }, [load]);

  async function act(path, ok) {
    setError(""); setMsg("");
    try { await api(path, { method: "POST" }); setMsg(ok); load(); } catch (e) { setError(e.message); }
  }
  async function sheet(r) { try { window.open(URL.createObjectURL(await apiBlob(`/coordinator/results/${r.student_id}/marksheet`)), "_blank"); } catch (e) { setError(e.message); } }

  return (
    <div>
      <h1>Results</h1>
      {error && <div className="alert error" role="alert">{error}</div>}
      {msg && <div className="alert ok">{msg}</div>}

      <h2>Evaluations</h2>
      <p className="muted">A panel's submitted marks become final when you lock them. Locking needs the supervisor's mark for every student.</p>
      {evs === null ? <p>Loading...</p> : (
        <table>
          <thead><tr><th>Group</th><th>Phase</th><th>Panel</th><th>State</th><th>Panel avg /100</th><th>Supervisor marks</th><th></th></tr></thead>
          <tbody>{evs.map((e) => (
            <tr key={e.evaluation_id}>
              <td><strong>{e.group_code}</strong></td><td>FYP-{e.phase === 1 ? "I" : "II"}</td><td>{e.panel_name}</td>
              <td><span className={"pill " + ST[e.state]}>{e.state}</span></td><td>{e.panel_total ?? "-"}</td><td>{e.supervisor_marks_in} / {e.members}</td>
              <td className="actions">
                {e.state === "Submitted" && <>
                  <button className="btn small" disabled={!e.ready} title={e.ready ? "" : "Waiting for supervisor marks"} onClick={() => act(`/coordinator/evaluations/${e.evaluation_id}/lock`, `${e.group_code} locked.`)}>Lock</button>{" "}
                  <button className="btn small ghost" onClick={() => act(`/coordinator/evaluations/${e.evaluation_id}/return`, `${e.group_code} sent back to the panel chair.`)}>Send back</button>
                </>}
              </td>
            </tr>))}</tbody>
        </table>
      )}

      <h2>Final results</h2>
      <table>
        <thead><tr><th>Student</th><th>Group</th><th>FYP-I</th><th>FYP-II</th><th>Final</th><th>Grade</th><th>Result</th><th>Marksheet</th></tr></thead>
        <tbody>{res.map((r) => (
          <tr key={r.student_id}>
            <td><strong>{r.name}</strong><br /><small className="muted">{r.reg_no}</small></td><td>{r.group_code || "-"}</td>
            <td>{r.fyp1_total ?? "-"}</td><td>{r.fyp2_total ?? "-"}</td><td>{r.final_total ?? "-"}</td><td>{r.grade ?? "-"}</td>
            <td>{r.result_status ? <span className={"pill " + (r.result_status === "Pass" ? "ok" : "bad")}>{r.result_status}</span> : <span className="muted">running</span>}</td>
            <td className="actions">
              {r.marksheet_issued && <button className="btn small ghost" onClick={() => sheet(r)}>Download</button>}{" "}
              {r.can_issue && <button className="btn small" onClick={() => act(`/coordinator/results/${r.student_id}/marksheet`, `Marksheet issued for ${r.name}.`)}>{r.marksheet_issued ? "Re-issue" : "Issue"}</button>}
            </td>
          </tr>))}</tbody>
      </table>
    </div>
  );
}
