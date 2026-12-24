import { useEffect, useState } from "react";
import { api } from "../api.js";

const PILL = { Forming: "wait", Formed: "info", Active: "ok", Completed: "ok" };

export default function CoordinatorGroups() {
  const [rows, setRows] = useState(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [batch, setBatch] = useState("");
  const [sups, setSups] = useState([]);
  const [pick, setPick] = useState({});

  const load = () => api("/coordinator/groups").then(setRows).catch((e) => setError(e.message));
  useEffect(() => {
    load();
    api("/coordinator/supervisors").then(setSups).catch((e) => setError(e.message));
  }, []);

  async function assign(g) {
    setError(""); setNotice("");
    try {
      const r = await api(`/coordinator/groups/${g.group_id}/supervisor`, { method: "PUT", body: { supervisor_id: Number(pick[g.group_id]) } });
      setNotice(r.message);
      setPick({ ...pick, [g.group_id]: "" });
      await load();
    } catch (e) { setError(e.message); }
  }

  const batches = [...new Set((rows || []).map((r) => r.batch_name))];
  const shown = (rows || []).filter((r) => !batch || r.batch_name === batch);

  return (
    <div>
      <h1>Groups</h1>
      <p className="muted">Overview of all groups. You can assign or change a supervisor directly; panels are allocated on the Panels page.</p>
      {error && <div className="alert error">{error}</div>}
      {notice && <div className="alert ok">{notice}</div>}
      <div className="filters">
        <select value={batch} onChange={(e) => setBatch(e.target.value)}>
          <option value="">All batches</option>
          {batches.map((b) => <option key={b}>{b}</option>)}
        </select>
      </div>
      {rows === null ? <p>Loading...</p> : (
        <table>
          <thead><tr><th>Group</th><th>Batch</th><th>Status</th><th>Supervisor</th><th>Members</th><th>Open invites</th><th>Pending requests</th><th>Assign supervisor</th></tr></thead>
          <tbody>
            {shown.map((g) => (
              <tr key={g.group_id}>
                <td><strong>{g.group_code}</strong></td><td>{g.batch_name}</td>
                <td><span className={"pill " + PILL[g.status]}>{g.status}</span></td>
                <td>{g.supervisor || <span className="muted">none</span>}</td>
                <td>{g.members.join(", ") || <span className="muted">no active members</span>}</td>
                <td>{g.pending_invites}</td><td>{g.pending_requests}</td>
                <td>
                  {g.status === "Completed" ? <span className="muted">completed</span> : (
                    <div className="inline-add">
                      <select aria-label={`Supervisor for ${g.group_code}`} value={pick[g.group_id] || ""} onChange={(e) => setPick({ ...pick, [g.group_id]: e.target.value })}>
                        <option value="">Choose...</option>
                        {sups.filter((x) => x.supervisor_id !== g.supervisor_id).map((x) => <option key={x.supervisor_id} value={x.supervisor_id}>{x.full_name} ({x.groups})</option>)}
                      </select>
                      <button className="btn small" disabled={!pick[g.group_id]} onClick={() => assign(g)}>{g.supervisor_id ? "Change" : "Assign"}</button>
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
