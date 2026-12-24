import { useCallback, useEffect, useState } from "react";
import { api, apiBlob } from "../api.js";

export default function CoordinatorEligibility() {
  const [rows, setRows] = useState(null);
  const [filter, setFilter] = useState("pending");
  const [edit, setEdit] = useState({});               // result_id -> {total, earned}
  const [error, setError] = useState("");
  const [msg, setMsg] = useState("");

  const load = useCallback(() => {
    setRows(null);
    api(`/coordinator/eligibility?filter=${filter}`).then(setRows).catch((e) => setError(e.message));
  }, [filter]);
  useEffect(load, [load]);

  async function verify(r) {
    setError(""); setMsg("");
    const ed = edit[r.result_id] || {};
    const body = {};
    if (ed.total) body.total_credit_hours = Number(ed.total);
    if (ed.earned) body.credit_hours_earned = Number(ed.earned);
    try {
      const out = await api(`/coordinator/eligibility/${r.result_id}/verify`, { method: "POST", body });
      setMsg(`${r.student_name}: ${out.eligibility_status}.`);
      setEdit({ ...edit, [r.result_id]: {} });
    } catch (e) {
      setError(e.message);
    }
    load();
  }

  async function openFile(r) {
    setError("");
    try {
      const blob = await apiBlob(`/coordinator/eligibility/${r.result_id}/transcript`);
      window.open(URL.createObjectURL(blob), "_blank");
    } catch (e) {
      setError(e.message);
    }
  }

  const set = (id, k, v) => setEdit({ ...edit, [id]: { ...(edit[id] || {}), [k]: v } });

  return (
    <div>
      <h1>Eligibility</h1>
      <p className="muted">Check each transcript, correct the credit hours if they do not match, then verify. 100 earned credit hours are needed.</p>
      {msg && <div className="alert ok">{msg}</div>}
      {error && <div className="alert error" role="alert">{error}</div>}
      <div className="tabs">
        <button className={"tab" + (filter === "pending" ? " on" : "")} onClick={() => setFilter("pending")}>Waiting for verification</button>
        <button className={"tab" + (filter === "all" ? " on" : "")} onClick={() => setFilter("all")}>All students</button>
      </div>
      {rows === null ? <p>Loading...</p> : rows.length === 0 ? <div className="empty">Nothing waiting.</div> : (
        <table>
          <thead><tr><th>Student</th><th>Batch</th><th>Earned / total</th><th>Check</th><th>Status</th><th>Transcript</th><th>Correct and verify</th></tr></thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.result_id}>
                <td>{r.student_name}<div className="muted small">{r.reg_no}</div></td>
                <td>{r.batch_name}</td>
                <td>{r.credit_hours_earned} / {r.total_credit_hours}</td>
                <td><span className={"pill " + (r.credit_check_status === "Pass" ? "ok" : "bad")}>{r.credit_check_status}</span></td>
                <td>{r.verified === "Yes" ? (r.eligibility_status === "Eligible" ? "Eligible" : "Not eligible") : "Unverified"}{r.in_group && <div className="muted small">in a group</div>}</td>
                <td>{r.has_file ? <button className="link-btn" onClick={() => openFile(r)}>View PDF</button> : <span className="muted small">no file</span>}</td>
                <td>
                  {r.in_group ? <span className="muted small">locked</span> : (
                    <div className="verify-row">
                      <input type="number" placeholder="total" value={(edit[r.result_id] || {}).total || ""} onChange={(e) => set(r.result_id, "total", e.target.value)} />
                      <input type="number" placeholder="earned" value={(edit[r.result_id] || {}).earned || ""} onChange={(e) => set(r.result_id, "earned", e.target.value)} />
                      <button className="btn small" onClick={() => verify(r)}>{r.verified === "Yes" ? "Re-verify" : "Verify"}</button>
                    </div>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
