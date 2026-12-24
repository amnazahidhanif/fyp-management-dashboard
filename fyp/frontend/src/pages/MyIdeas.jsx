import { useCallback, useEffect, useState } from "react";
import { api } from "../api.js";
import ProjectCard from "../components/ProjectCard.jsx";
import ProjectForm from "../components/ProjectForm.jsx";

export default function MyIdeas() {
  const [rows, setRows] = useState(null);
  const [adding, setAdding] = useState(false);
  const [editId, setEditId] = useState(null);
  const [error, setError] = useState("");
  const [msg, setMsg] = useState("");

  const load = useCallback(() => {
    api("/industry/projects").then(setRows).catch((e) => setError(e.message));
  }, []);
  useEffect(load, [load]);

  async function save(call, okMsg, close) {
    setError(""); setMsg("");
    try {
      await call();
      setMsg(okMsg);
      close();
      load();
    } catch (e) {
      setError(e.message);
    }
  }

  async function remove(p) {
    if (!window.confirm(`Delete "${p.title}"?`)) return;
    save(() => api(`/industry/projects/${p.project_id}`, { method: "DELETE" }), "Idea deleted.", () => {});
  }

  return (
    <div>
      <h1>My project ideas</h1>
      <p className="muted">Submit real problems from your company. The coordinator reviews each idea; approved ideas are shown to students.</p>
      {msg && <div className="alert ok">{msg}</div>}
      {error && <div className="alert error" role="alert">{error}</div>}

      {adding ? (
        <div className="panel-form">
          <h2>Submit a new idea</h2>
          <ProjectForm label="Submit idea" onCancel={() => setAdding(false)}
            onSave={(body) => save(() => api("/industry/projects", { method: "POST", body }), "Idea submitted. The coordinator will review it.", () => setAdding(false))} />
        </div>
      ) : (
        <p><button className="btn" onClick={() => setAdding(true)}>+ Submit a new idea</button></p>
      )}

      {rows === null ? (
        <p>Loading...</p>
      ) : rows.length === 0 ? (
        <div className="empty">You have not submitted any ideas yet.</div>
      ) : (
        rows.map((p) =>
          editId === p.project_id ? (
            <div className="comp" key={p.project_id}>
              <h3>Edit idea</h3>
              {p.status === "Rejected" && <p className="muted small">Saving sends it back to the coordinator for review.</p>}
              <ProjectForm initial={p} label={p.status === "Rejected" ? "Save and resubmit" : "Save"} onCancel={() => setEditId(null)}
                onSave={(body) => save(() => api(`/industry/projects/${p.project_id}`, { method: "PUT", body }), p.status === "Rejected" ? "Idea resubmitted." : "Idea saved.", () => setEditId(null))} />
            </div>
          ) : (
            <ProjectCard key={p.project_id} p={p}>
              {(p.status === "Submitted" || p.status === "Rejected") && (
                <>
                  <button className="btn small ghost" onClick={() => setEditId(p.project_id)}>{p.status === "Rejected" ? "Edit and resubmit" : "Edit"}</button>
                  <button className="btn small danger" onClick={() => remove(p)}>Delete</button>
                </>
              )}
            </ProjectCard>
          )
        )
      )}
    </div>
  );
}
