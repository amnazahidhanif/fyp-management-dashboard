import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api.js";

const PILL = { Pending: "wait", Accepted: "ok", Rejected: "bad" };

export default function SupervisorGroups() {
  const [reqs, setReqs] = useState(null);
  const [groups, setGroups] = useState([]);
  const [error, setError] = useState("");
  const [msg, setMsg] = useState("");

  const load = useCallback(() => {
    api("/supervisor/requests").then(setReqs).catch((e) => setError(e.message));
    api("/supervisor/groups").then(setGroups).catch((e) => setError(e.message));
  }, []);
  useEffect(load, [load]);

  async function answer(r, action) {
    setError(""); setMsg("");
    try {
      setMsg((await api(`/supervisor/requests/${r.request_id}/${action}`, { method: "POST" })).message);
    } catch (e) {
      setError(e.message);
    }
    load();
  }

  const pending = (reqs || []).filter((r) => r.status === "Pending");
  const past = (reqs || []).filter((r) => r.status !== "Pending");

  return (
    <div>
      <h1>My groups</h1>
      {msg && <div className="alert ok">{msg}</div>}
      {error && <div className="alert error" role="alert">{error}</div>}

      <h2>Requests waiting for you ({pending.length})</h2>
      {reqs === null ? <p>Loading...</p> : pending.length === 0 ? (
        <div className="empty">No pending requests.</div>
      ) : (
        pending.map((r) => (
          <div className="comp" key={r.request_id}>
            <div className="comp-head">
              <div><strong>{r.group_code}</strong> <span className="muted">· {r.batch_name} · requested {r.requested_on}</span>
                <div className="small">Members: {r.members.join(", ")}</div></div>
              <div className="card-actions">
                <button className="btn small" onClick={() => answer(r, "accept")}>Accept</button>
                <button className="btn small danger" onClick={() => answer(r, "reject")}>Reject</button>
              </div>
            </div>
          </div>
        ))
      )}

      <h2>Groups I supervise ({groups.length})</h2>
      {groups.length === 0 ? <div className="empty">You have no groups yet.</div> : (
        <table>
          <thead><tr><th>Group</th><th>Batch</th><th>Status</th><th>Members</th><th></th></tr></thead>
          <tbody>{groups.map((g) => <tr key={g.group_id}><td><strong>{g.group_code}</strong>{g.title && <div className="muted small">{g.title}</div>}</td><td>{g.batch_name}</td><td>{g.status}</td><td>{g.members.join(", ")}</td><td className="actions"><Link className="btn small ghost" to={`/supervisor/groups/${g.group_id}`}>Progress</Link></td></tr>)}</tbody>
        </table>
      )}

      {past.length > 0 && (
        <>
          <h2>Answered requests</h2>
          <table>
            <thead><tr><th>Group</th><th>Your answer</th><th>Answered</th></tr></thead>
            <tbody>{past.map((r) => <tr key={r.request_id}><td>{r.group_code}</td><td><span className={"pill " + PILL[r.status]}>{r.status}</span></td><td className="muted">{r.responded_on}</td></tr>)}</tbody>
          </table>
        </>
      )}
    </div>
  );
}
