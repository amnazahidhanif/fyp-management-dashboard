import { useCallback, useEffect, useState } from "react";
import { api } from "../api.js";
import Field from "../components/Field.jsx";

const STATUSES = ["Upcoming", "Active", "Completed"];

export default function Batches() {
  const [batches, setBatches] = useState(null);
  const [schemes, setSchemes] = useState([]);
  const [error, setError] = useState("");
  const [msg, setMsg] = useState("");
  const [f, setF] = useState({ batch_name: "", status: "Upcoming", scheme_id: "" });
  const [busy, setBusy] = useState(false);

  const load = useCallback(() => {
    api("/coordinator/batches").then(setBatches).catch((e) => setError(e.message));
    api("/coordinator/schemes").then(setSchemes).catch((e) => setError(e.message));
  }, []);
  useEffect(load, [load]);

  async function create(e) {
    e.preventDefault();
    setError(""); setMsg(""); setBusy(true);
    try {
      await api("/coordinator/batches", {
        method: "POST",
        body: { batch_name: f.batch_name, status: f.status, scheme_id: f.scheme_id ? Number(f.scheme_id) : null },
      });
      setF({ batch_name: "", status: "Upcoming", scheme_id: "" });
      setMsg("Batch created.");
      load();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function change(b, patch) {
    setError(""); setMsg("");
    try {
      await api(`/coordinator/batches/${b.batch_id}`, { method: "PATCH", body: patch });
      setMsg(`${b.batch_name} updated.`);
    } catch (err) {
      setError(err.message);
    }
    load();
  }

  const options = (b) =>
    schemes.map((s) => (
      <option key={s.scheme_id} value={s.scheme_id} disabled={s.state === "Draft" && s.scheme_id !== b?.scheme_id}>
        {s.scheme_name} v{s.version_no}{s.state === "Draft" ? " (draft, not complete)" : ""}
      </option>
    ));

  return (
    <div>
      <h1>Batches</h1>
      <p className="muted">Each batch uses one marking scheme. A batch that already has results keeps its scheme.</p>
      {msg && <div className="alert ok">{msg}</div>}
      {error && <div className="alert error" role="alert">{error}</div>}

      <form className="panel-form" onSubmit={create}>
        <h2>Add a batch</h2>
        <div className="grid3">
          <Field label="Batch name" hint="For example Fall 25">
            <input value={f.batch_name} onChange={(e) => setF({ ...f, batch_name: e.target.value })} required minLength={2} />
          </Field>
          <Field label="Status">
            <select value={f.status} onChange={(e) => setF({ ...f, status: e.target.value })}>
              {STATUSES.map((s) => <option key={s}>{s}</option>)}
            </select>
          </Field>
          <Field label="Marking scheme">
            <select value={f.scheme_id} onChange={(e) => setF({ ...f, scheme_id: e.target.value })}>
              <option value="">Choose later</option>
              {options(null)}
            </select>
          </Field>
        </div>
        <button className="btn" disabled={busy}>{busy ? "Adding..." : "Add batch"}</button>
      </form>

      {batches === null ? (
        <p>Loading...</p>
      ) : (
        <table>
          <thead><tr><th>Batch</th><th>Status</th><th>Marking scheme</th><th>Students</th><th>Groups</th></tr></thead>
          <tbody>
            {batches.map((b) => (
              <tr key={b.batch_id}>
                <td><strong>{b.batch_name}</strong></td>
                <td>
                  <select className="inline-select" value={b.status} onChange={(e) => change(b, { status: e.target.value })}>
                    {STATUSES.map((s) => <option key={s}>{s}</option>)}
                  </select>
                </td>
                <td>
                  <select
                    className="inline-select"
                    value={b.scheme_id ?? ""}
                    disabled={b.has_results}
                    title={b.has_results ? "This batch has results, so its scheme is fixed" : ""}
                    onChange={(e) => change(b, { scheme_id: e.target.value ? Number(e.target.value) : null })}
                  >
                    <option value="">None</option>
                    {options(b)}
                  </select>
                  {b.has_results && <small className="muted"> has results</small>}
                </td>
                <td>{b.students}</td>
                <td>{b.groups}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
