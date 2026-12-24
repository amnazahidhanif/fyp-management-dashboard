import { useCallback, useEffect, useState } from "react";
import { api, apiBlob, apiForm } from "../api.js";
import ReportsTable from "../components/ReportsTable.jsx";
import StatusPill from "../components/StatusPill.jsx";

export default function StudentMilestones() {
  const [rows, setRows] = useState(null);
  const [reports, setReports] = useState([]);
  const [files, setFiles] = useState({});
  const [error, setError] = useState("");
  const [msg, setMsg] = useState("");
  const [noGroup, setNoGroup] = useState(false);

  const load = useCallback(async () => {
    try {
      setRows(await api("/student/milestones"));
      setReports(await api("/student/reports"));
    } catch (e) {
      if (e.message.includes("not in a group")) setNoGroup(true); else setError(e.message);
    }
  }, []);
  useEffect(() => { load(); }, [load]);

  async function upload(m) {
    setError(""); setMsg("");
    const f = files[m.milestone_id];
    if (!f) return;
    const form = new FormData();
    form.append("file", f);
    try {
      const r = await apiForm(`/student/milestones/${m.milestone_id}/submit`, form);
      setMsg(`"${m.title}" uploaded: ${r.status}.`);
      setFiles({ ...files, [m.milestone_id]: null });
      load();
    } catch (e) { setError(e.message); }
  }

  async function download(m) {
    try { window.open(URL.createObjectURL(await apiBlob(`/student/milestones/${m.milestone_id}/file`)), "_blank"); }
    catch (e) { setError(e.message); }
  }

  if (noGroup) return <div><h1>Milestones</h1><div className="alert info">Join or create a group first. Milestones belong to your group.</div></div>;

  return (
    <div>
      <h1>Milestones</h1>
      <p className="muted">Upload your group's file before each deadline (PDF, .docx or .zip, up to 5 MB). Anyone in your group can upload, and a new upload replaces the old one. After the deadline an upload counts as late.</p>
      {error && <div className="alert error" role="alert">{error}</div>}
      {msg && <div className="alert ok">{msg}</div>}
      {rows === null ? <p>Loading...</p> : rows.length === 0 ? <div className="empty">Your coordinator has not set any milestones yet.</div> : (
        <table>
          <thead><tr><th>Milestone</th><th>Phase</th><th>Due</th><th>Status</th><th>Your file</th><th>Upload</th></tr></thead>
          <tbody>
            {rows.map((m) => (
              <tr key={m.milestone_id}>
                <td><strong>{m.title}</strong>{m.description && <div className="muted small">{m.description}</div>}</td>
                <td>{m.phase}</td><td>{m.due_date}</td><td><StatusPill status={m.status} /></td>
                <td>{m.has_file ? <><span className="muted small">{m.submitted_at}</span> <button className="btn small ghost" onClick={() => download(m)}>Download</button></> : <span className="muted">none</span>}</td>
                <td>
                  {m.can_submit ? (
                    <div className="inline-add">
                      <input aria-label={`File for ${m.title}`} type="file" onChange={(e) => setFiles({ ...files, [m.milestone_id]: e.target.files[0] })} />
                      <button className="btn small" disabled={!files[m.milestone_id]} onClick={() => upload(m)}>{m.has_file ? "Replace" : "Upload"}</button>
                    </div>
                  ) : <span className="muted">closed</span>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      <h2>Progress reports from your supervisor</h2>
      <ReportsTable reports={reports} />
    </div>
  );
}
