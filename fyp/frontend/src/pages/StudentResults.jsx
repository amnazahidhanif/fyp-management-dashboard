import { useEffect, useState } from "react";
import { api, apiBlob } from "../api.js";

export default function StudentResults() {
  const [r, setR] = useState(null);
  const [error, setError] = useState("");
  useEffect(() => { api("/student/results").then(setR).catch((e) => setError(e.message)); }, []);

  async function sheet() {
    try { window.open(URL.createObjectURL(await apiBlob("/student/marksheet")), "_blank"); } catch (e) { setError(e.message); }
  }
  if (!r) return <div><h1>My results</h1>{error ? <div className="alert error">{error}</div> : <p>Loading...</p>}</div>;
  return (
    <div>
      <h1>My results</h1>
      <p className="muted">Marks appear here after the coordinator has published them.</p>
      {error && <div className="alert error">{error}</div>}
      <table>
        <thead><tr><th>Phase</th><th>Panel (out of 100)</th><th>Supervisor (out of 40)</th><th>Phase total</th></tr></thead>
        <tbody>{r.phases.map((p) => (
          <tr key={p.phase}><td><strong>{p.phase}</strong></td>
            {p.total === null ? <td colSpan={3} className="muted">{p.note}</td> : <><td>{p.panel_100}</td><td>{p.supervisor_40}</td><td><strong>{p.total}</strong></td></>}</tr>))}</tbody>
      </table>
      {r.result_status ? (
        <div className="panel-card">
          <h3>Final result</h3>
          <p>{r.final_total !== null && <>Total <strong>{r.final_total}</strong> · </>}Grade <strong>{r.grade}</strong> · <span className={"pill " + (r.result_status === "Pass" ? "ok" : "bad")}>{r.result_status}</span></p>
          {r.marksheet ? <button className="btn small" onClick={sheet}>Download marksheet</button> : <p className="muted">Your marksheet has not been issued yet.</p>}
        </div>
      ) : <div className="alert info">Your final result will appear after FYP-II is evaluated.</div>}
    </div>
  );
}
