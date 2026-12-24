import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api } from "../api.js";
import Field from "../components/Field.jsx";

export const STATE_CLASS = { Locked: "wait", Ready: "ok", Draft: "bad" };

export default function Schemes() {
  const navigate = useNavigate();
  const [rows, setRows] = useState(null);
  const [error, setError] = useState("");
  const [f, setF] = useState({ scheme_name: "", copy_from_id: "" });
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api("/coordinator/schemes").then(setRows).catch((e) => setError(e.message));
  }, []);

  async function create(e) {
    e.preventDefault();
    setError(""); setBusy(true);
    try {
      const body = {};
      if (f.scheme_name.trim()) body.scheme_name = f.scheme_name.trim();
      if (f.copy_from_id) body.copy_from_id = Number(f.copy_from_id);
      const s = await api("/coordinator/schemes", { method: "POST", body });
      navigate(`/coordinator/schemes/${s.scheme_id}`);
    } catch (err) {
      setError(err.message);
      setBusy(false);
    }
  }

  return (
    <div>
      <h1>Marking schemes</h1>
      <p className="muted">
        A scheme says how the final mark is built: components per phase, their maximum marks and weights (adding up to 100),
        and a rubric for each panel component.
      </p>
      {error && <div className="alert error" role="alert">{error}</div>}

      <form className="panel-form" onSubmit={create}>
        <h2>New scheme or new version</h2>
        <div className="grid2">
          <Field label="Scheme name" hint="Leave empty when copying to keep the same name (the version number goes up by one)">
            <input value={f.scheme_name} onChange={(e) => setF({ ...f, scheme_name: e.target.value })} />
          </Field>
          <Field label="Copy components and rubrics from">
            <select value={f.copy_from_id} onChange={(e) => setF({ ...f, copy_from_id: e.target.value })}>
              <option value="">Start empty</option>
              {(rows || []).map((s) => <option key={s.scheme_id} value={s.scheme_id}>{s.scheme_name} v{s.version_no}</option>)}
            </select>
          </Field>
        </div>
        <button className="btn" disabled={busy || (!f.scheme_name.trim() && !f.copy_from_id)}>{busy ? "Creating..." : "Create"}</button>
      </form>

      {rows === null ? (
        <p>Loading...</p>
      ) : (
        <table>
          <thead><tr><th>Scheme</th><th>Created</th><th>Used by</th><th>Weights</th><th>State</th><th></th></tr></thead>
          <tbody>
            {rows.map((s) => (
              <tr key={s.scheme_id}>
                <td><strong>{s.scheme_name}</strong> v{s.version_no}</td>
                <td>{s.created_on}</td>
                <td>{s.batches.length ? s.batches.join(", ") : <span className="muted">no batch</span>}</td>
                <td>{s.total_weight} / 100</td>
                <td><span className={"pill " + STATE_CLASS[s.state]}>{s.state}</span></td>
                <td className="actions"><Link className="btn small ghost" to={`/coordinator/schemes/${s.scheme_id}`}>Open</Link></td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      <p className="muted small">
        Locked: a batch using it already has results, so it is read-only. Create a new version to change the rules.
        Ready: complete (weights add up to 100, both phases present). Draft: still being built.
      </p>
    </div>
  );
}
