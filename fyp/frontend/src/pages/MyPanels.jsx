import { useEffect, useState } from "react";
import { api } from "../api.js";

const PERM = { Active: ["ok", "You can enter evaluations."], Revoked: ["bad", "Your evaluation permission was revoked. Ask the coordinator."], None: ["wait", "You have no evaluation permission yet. Ask the coordinator."] };

export default function MyPanels() {
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  useEffect(() => { api("/panel/my").then(setData).catch((e) => setError(e.message)); }, []);

  return (
    <div>
      <h1>My panels</h1>
      {error && <div className="alert error">{error}</div>}
      {data === null ? <p>Loading...</p> : (
        <>
          <p><span className={"pill " + PERM[data.permission][0]}>{data.permission}</span> <span className="muted">{PERM[data.permission][1]}</span></p>
          {data.panels.length === 0 && <div className="alert info">You are not on any panel yet.</div>}
          {data.panels.map((p) => (
            <div key={p.panel_id} className="panel-card">
              <h3>{p.panel_name} <span className="pill info">{p.panel_type}</span></h3>
              <p className="muted">Presentation date: {p.eval_date || "not set"} · With: {p.fellow_members.join(", ") || "no one else"}</p>
              {p.groups.length === 0 ? <p className="muted">No groups allocated yet.</p> : (
                <table>
                  <thead><tr><th>Group</th><th>Batch</th><th>Supervisor</th><th>Members</th></tr></thead>
                  <tbody>
                    {p.groups.map((g) => (
                      <tr key={g.group_code}>
                        <td><strong>{g.group_code}</strong></td><td>{g.batch_name}</td><td>{g.supervisor}</td><td>{g.members.join(", ")}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </div>
          ))}
        </>
      )}
    </div>
  );
}
