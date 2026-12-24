import { useCallback, useEffect, useState } from "react";
import { api } from "../api.js";
import ProjectCard from "../components/ProjectCard.jsx";
import ProjectForm from "../components/ProjectForm.jsx";

const TABS = ["Submitted", "Approved", "Rejected", "Taken", "All"];

export default function ProjectReview() {
  const [rows, setRows] = useState(null);
  const [tab, setTab] = useState("Submitted");
  const [editId, setEditId] = useState(null);
  const [rejectId, setRejectId] = useState(null);
  const [reason, setReason] = useState("");
  const [error, setError] = useState("");
  const [msg, setMsg] = useState("");

  const load = useCallback(() => {
    api("/coordinator/projects").then(setRows).catch((e) => setError(e.message));
  }, []);
  useEffect(load, [load]);

  async function act(call, okMsg) {
    setError(""); setMsg("");
    try {
      await call();
      setMsg(okMsg);
      setEditId(null); setRejectId(null); setReason("");
    } catch (e) {
      setError(e.message);
    }
    load();
  }

  const count = (t) => (rows ? rows.filter((r) => t === "All" || r.status === t).length : 0);
  const shown = (rows || []).filter((r) => tab === "All" || r.status === tab);

  return (
    <div>
      <h1>Project ideas</h1>
      <p className="muted">Review ideas from industry partners. You can improve the wording, then approve or reject with a reason.</p>
      {msg && <div className="alert ok">{msg}</div>}
      {error && <div className="alert error" role="alert">{error}</div>}

      <div className="tabs">
        {TABS.map((t) => (
          <button key={t} className={"tab" + (tab === t ? " on" : "")} onClick={() => setTab(t)}>
            {t} <span className="count">{count(t)}</span>
          </button>
        ))}
      </div>

      {rows === null ? (
        <p>Loading...</p>
      ) : shown.length === 0 ? (
        <div className="empty">No {tab === "All" ? "" : tab.toLowerCase() + " "}ideas.</div>
      ) : (
        shown.map((p) =>
          editId === p.project_id ? (
            <div className="comp" key={p.project_id}>
              <h3>Improve "{p.title}"</h3>
              <ProjectForm initial={p} label="Save changes" onCancel={() => setEditId(null)}
                onSave={(body) => act(() => api(`/coordinator/projects/${p.project_id}`, { method: "PUT", body }), "Changes saved.")} />
            </div>
          ) : (
            <div key={p.project_id}>
              <ProjectCard p={p} showPartner>
                {p.status !== "Taken" && <button className="btn small ghost" onClick={() => setEditId(p.project_id)}>Edit</button>}
                {(p.status === "Submitted" || p.status === "Rejected") && (
                  <button className="btn small" onClick={() => act(() => api(`/coordinator/projects/${p.project_id}/approve`, { method: "POST" }), "Idea approved. Students can now see it.")}>Approve</button>
                )}
                {(p.status === "Submitted" || p.status === "Approved") && (
                  <button className="btn small danger" onClick={() => { setRejectId(p.project_id); setReason(""); }}>{p.status === "Approved" ? "Withdraw" : "Reject"}</button>
                )}
              </ProjectCard>
              {rejectId === p.project_id && (
                <form className="inline-form" onSubmit={(e) => { e.preventDefault(); act(() => api(`/coordinator/projects/${p.project_id}/reject`, { method: "POST", body: { reason } }), "Idea rejected. The partner can see your reason."); }}>
                  <label className="field"><span>Reason (shown to the partner)</span>
                    <textarea rows={2} value={reason} onChange={(e) => setReason(e.target.value)} required minLength={5} maxLength={500} autoFocus />
                  </label>
                  <button className="btn small danger">Confirm</button>{" "}
                  <button type="button" className="btn small ghost" onClick={() => setRejectId(null)}>Cancel</button>
                </form>
              )}
            </div>
          )
        )
      )}
    </div>
  );
}
