import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api.js";

const PILL = { Forming: "wait", Formed: "info", Active: "ok", Completed: "ok", Pending: "wait", Accepted: "ok", Rejected: "bad" };

export default function StudentGroup() {
  const [group, setGroup] = useState(undefined);       // undefined = loading, null = none
  const [invites, setInvites] = useState([]);
  const [cands, setCands] = useState([]);
  const [sups, setSups] = useState([]);
  const [pick, setPick] = useState("");
  const [elig, setElig] = useState(null);
  const [error, setError] = useState("");
  const [msg, setMsg] = useState("");

  const load = useCallback(async () => {
    try {
      const e = await api("/student/eligibility");
      setElig(e);
      const g = await api("/student/group");
      setGroup(g);
      if (g) {
        setInvites([]);
        const [c, s] = await Promise.all([api("/student/group/candidates"), api("/student/supervisors")]);
        setCands(c); setSups(s);
      } else if (e.state === "approved") {
        setInvites(await api("/student/invitations"));
      }
    } catch (x) {
      setError(x.message);
    }
  }, []);
  useEffect(() => { load(); }, [load]);

  async function act(call, okMsg) {
    setError(""); setMsg("");
    try {
      const r = await call();
      setMsg(okMsg || (r && r.message) || "");
      setPick("");
    } catch (x) {
      setError(x.message);
    }
    load();
  }

  if (group === undefined) return <div>{error ? <div className="alert error">{error}</div> : <p>Loading...</p>}</div>;

  if (!group) {
    return (
      <div>
        <h1>My group</h1>
        {msg && <div className="alert ok">{msg}</div>}
        {error && <div className="alert error" role="alert">{error}</div>}
        {elig && elig.state !== "approved" ? (
          <div className="alert info">
            You need to be eligible before you can form a group. <Link to="/student/eligibility">Go to Eligibility</Link>
          </div>
        ) : (
          <>
            <p className="muted">Create a group and invite 1 to 3 classmates, or accept an invitation from a classmate.</p>
            <p><button className="btn" onClick={() => act(() => api("/student/group", { method: "POST" }), "Group created. Now invite your classmates.")}>Create a group</button></p>
            <h2>Invitations for you</h2>
            {invites.length === 0 ? (
              <div className="empty">No invitations.</div>
            ) : (
              invites.map((i) => (
                <div className="comp" key={i.membership_id}>
                  <div className="comp-head">
                    <div><strong>{i.group_code}</strong> <span className="muted">· {i.batch_name}</span>
                      <div className="muted small">Members so far: {i.members.join(", ")}</div></div>
                    <div className="card-actions">
                      <button className="btn small" onClick={() => act(() => api(`/student/invitations/${i.membership_id}/accept`, { method: "POST" }), "You joined the group.")}>Accept</button>
                      <button className="btn small danger" onClick={() => act(() => api(`/student/invitations/${i.membership_id}/decline`, { method: "POST" }), "Invitation declined.")}>Decline</button>
                    </div>
                  </div>
                </div>
              ))
            )}
          </>
        )}
      </div>
    );
  }

  const g = group;
  const hasPending = g.requests.some((r) => r.status === "Pending");
  const askedIds = new Set(g.requests.map((r) => r.supervisor_id));

  return (
    <div>
      <h1>Group {g.group_code} <span className={"pill " + PILL[g.status]}>{g.status}</span></h1>
      <p className="muted">{g.batch_name} · {g.hint}</p>
      {msg && <div className="alert ok">{msg}</div>}
      {error && <div className="alert error" role="alert">{error}</div>}

      <h2>Members ({g.members.length} of {g.max_members})</h2>
      <table>
        <thead><tr><th>Name</th><th>Registration no</th></tr></thead>
        <tbody>{g.members.map((m) => <tr key={m.membership_id}><td>{m.full_name}</td><td>{m.reg_no}</td></tr>)}</tbody>
      </table>

      {g.invites.length > 0 && (
        <>
          <h3>Waiting for an answer</h3>
          <table>
            <tbody>
              {g.invites.map((m) => (
                <tr key={m.membership_id}>
                  <td>{m.full_name}</td><td>{m.reg_no}</td>
                  <td className="actions"><button className="btn small ghost" onClick={() => act(() => api(`/student/group/invites/${m.membership_id}`, { method: "DELETE" }), "Invitation cancelled.")}>Cancel</button></td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      )}

      {g.can_invite && (
        <form className="panel-form" onSubmit={(e) => { e.preventDefault(); act(() => api("/student/group/invite", { method: "POST", body: { student_id: Number(pick) } }), "Invitation sent."); }}>
          <h2>Invite a classmate</h2>
          {cands.length === 0 ? (
            <p className="muted">No eligible classmates are free right now. They must be eligible and not in another group.</p>
          ) : (
            <div className="filters">
              <select value={pick} onChange={(e) => setPick(e.target.value)} required>
                <option value="">Choose a classmate</option>
                {cands.map((c) => <option key={c.student_id} value={c.student_id}>{c.full_name} ({c.reg_no})</option>)}
              </select>
              <button className="btn small">Send invitation</button>
            </div>
          )}
        </form>
      )}

      <h2>Supervisor</h2>
      {g.supervisor ? (
        <div className="alert ok"><strong>{g.supervisor.full_name}</strong> · {g.supervisor.designation}, {g.supervisor.department}</div>
      ) : (
        <>
          {g.requests.length > 0 && (
            <table>
              <thead><tr><th>Supervisor</th><th>Status</th><th>Sent</th><th></th></tr></thead>
              <tbody>
                {g.requests.map((r) => (
                  <tr key={r.request_id}>
                    <td>{r.supervisor_name}</td>
                    <td><span className={"pill " + PILL[r.status]}>{r.status}</span></td>
                    <td className="muted">{r.requested_on}</td>
                    <td className="actions">{r.status === "Pending" && <button className="btn small ghost" onClick={() => act(() => api(`/student/group/supervisor-requests/${r.request_id}`, { method: "DELETE" }), "Request cancelled.")}>Cancel</button>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          {g.members.length < g.min_members ? (
            <p className="muted">Your group needs at least {g.min_members} members before you can ask a supervisor.</p>
          ) : (
            <>
              <p className="muted">{hasPending ? "You can send another request after this one is answered." : "Send a request to one supervisor. If they decline, you can ask another."}</p>
              <table>
                <thead><tr><th>Supervisor</th><th>Department</th><th>Groups now</th><th></th></tr></thead>
                <tbody>
                  {sups.map((s) => (
                    <tr key={s.supervisor_id}>
                      <td>{s.full_name}<div className="muted small">{s.designation}</div></td>
                      <td>{s.department}</td><td>{s.groups}</td>
                      <td className="actions">
                        <button className="btn small" disabled={!g.can_request_supervisor || askedIds.has(s.supervisor_id)}
                          onClick={() => act(() => api("/student/group/supervisor-requests", { method: "POST", body: { supervisor_id: s.supervisor_id } }), "Request sent.")}>
                          {askedIds.has(s.supervisor_id) ? "Asked" : "Request"}
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </>
          )}
        </>
      )}

      {g.can_leave && (
        <p style={{ marginTop: "1.5rem" }}>
          <button className="btn small danger" onClick={() => window.confirm(g.members.length === 1 ? "You are the last member. Leaving deletes the group. Continue?" : "Leave this group?") && act(() => api("/student/group/leave", { method: "POST" }))}>
            Leave group
          </button>
        </p>
      )}
    </div>
  );
}
