import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api } from "../api.js";
import Field from "../components/Field.jsx";
import { STATE_CLASS } from "./Schemes.jsx";

const num = (v) => (v === "" || v === null ? "" : Number(v));
const sum = (list) => Math.round(list.reduce((a, b) => a + (Number(b) || 0), 0) * 100) / 100;

function ComponentForm({ initial, onSave, onCancel, label }) {
  const [f, setF] = useState(initial);
  const [busy, setBusy] = useState(false);
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  async function submit(e) {
    e.preventDefault();
    setBusy(true);
    try {
      await onSave({ component_name: f.component_name, phase: f.phase, raw_max: num(f.raw_max), weight: num(f.weight) });
    } finally {
      setBusy(false);
    }
  }
  return (
    <form className="inline-form" onSubmit={submit}>
      <div className="grid4">
        <Field label="Component name"><input value={f.component_name} onChange={set("component_name")} required minLength={2} placeholder="FYP-I Panel Evaluation" /></Field>
        <Field label="Phase">
          <select value={f.phase} onChange={set("phase")}><option>FYP-I</option><option>FYP-II</option></select>
        </Field>
        <Field label="Maximum marks"><input type="number" step="0.5" min="0.5" max="9999" value={f.raw_max} onChange={set("raw_max")} required /></Field>
        <Field label="Weight in the final total" hint="Percent"><input type="number" step="0.5" min="0.5" max="100" value={f.weight} onChange={set("weight")} required /></Field>
      </div>
      <button className="btn small" disabled={busy}>{label}</button>{" "}
      {onCancel && <button type="button" className="btn small ghost" onClick={onCancel}>Cancel</button>}
    </form>
  );
}

function RubricEditor({ component, onSave, onCancel }) {
  const r = component.rubric;
  const [name, setName] = useState(r ? r.rubric_name : `${component.component_name} rubric`);
  const [rows, setRows] = useState(
    r ? r.criteria.map((k) => ({ criterion_name: k.criterion_name, max_marks: k.max_marks, band_descriptors: k.band_descriptors || "" }))
      : [{ criterion_name: "", max_marks: "", band_descriptors: "" }]
  );
  const [busy, setBusy] = useState(false);
  const total = sum(rows.map((x) => x.max_marks));
  const matches = total === component.raw_max;
  const setRow = (i, k, v) => setRows(rows.map((x, j) => (j === i ? { ...x, [k]: v } : x)));

  async function submit(e) {
    e.preventDefault();
    setBusy(true);
    try {
      await onSave({
        rubric_name: name,
        criteria: rows.map((x) => ({ criterion_name: x.criterion_name, max_marks: num(x.max_marks), band_descriptors: x.band_descriptors || null })),
      });
    } finally {
      setBusy(false);
    }
  }
  return (
    <form className="inline-form" onSubmit={submit}>
      <Field label="Rubric name"><input value={name} onChange={(e) => setName(e.target.value)} required minLength={2} /></Field>
      <table className="rubric-table">
        <thead><tr><th>Criterion</th><th style={{ width: 110 }}>Max marks</th><th>Band descriptors (Excellent, Good, Average, Poor)</th><th style={{ width: 40 }}></th></tr></thead>
        <tbody>
          {rows.map((x, i) => (
            <tr key={i}>
              <td><input value={x.criterion_name} onChange={(e) => setRow(i, "criterion_name", e.target.value)} required minLength={2} /></td>
              <td><input type="number" step="0.5" min="0.5" value={x.max_marks} onChange={(e) => setRow(i, "max_marks", e.target.value)} required /></td>
              <td><input value={x.band_descriptors} onChange={(e) => setRow(i, "band_descriptors", e.target.value)} /></td>
              <td><button type="button" className="btn small ghost" disabled={rows.length === 1} onClick={() => setRows(rows.filter((_, j) => j !== i))} title="Remove row">×</button></td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className={matches ? "sum ok" : "sum bad"}>Criteria add up to <strong>{total}</strong> of <strong>{component.raw_max}</strong> {matches ? "✓" : "(must match)"}</p>
      <button type="button" className="btn small ghost" onClick={() => setRows([...rows, { criterion_name: "", max_marks: "", band_descriptors: "" }])}>+ Add criterion</button>{" "}
      <button className="btn small" disabled={busy || !matches}>Save rubric</button>{" "}
      <button type="button" className="btn small ghost" onClick={onCancel}>Cancel</button>
    </form>
  );
}

function ComponentCard({ c, locked, run }) {
  const [mode, setMode] = useState(null);       // null | "edit" | "rubric"
  const done = (fn) => async (body) => (await run(() => fn(body))) && setMode(null);

  return (
    <div className="comp">
      {mode === "edit" ? (
        <ComponentForm
          initial={{ component_name: c.component_name, phase: c.phase, raw_max: c.raw_max, weight: c.weight }}
          label="Save component"
          onCancel={() => setMode(null)}
          onSave={done((body) => api(`/coordinator/components/${c.component_id}`, { method: "PUT", body }))}
        />
      ) : (
        <div className="comp-head">
          <div>
            <strong>{c.component_name}</strong>
            <span className="muted"> · out of {c.raw_max} · weight {c.weight}%</span>
          </div>
          {!locked && (
            <div>
              <button className="btn small ghost" onClick={() => setMode("edit")}>Edit</button>{" "}
              <button className="btn small danger" onClick={() => window.confirm(`Delete "${c.component_name}" and its rubric?`) && run(() => api(`/coordinator/components/${c.component_id}`, { method: "DELETE" }))}>Delete</button>
            </div>
          )}
        </div>
      )}

      {mode === "rubric" ? (
        <RubricEditor component={c} onCancel={() => setMode(null)} onSave={done((body) => api(`/coordinator/components/${c.component_id}/rubric`, { method: "PUT", body }))} />
      ) : c.rubric ? (
        <div className="rubric">
          <div className="rubric-title">
            Rubric: {c.rubric.rubric_name} ({c.rubric.total_marks} marks)
            {!locked && (
              <span>
                {" "}<button className="link-btn" onClick={() => setMode("rubric")}>Edit rubric</button>
                {" · "}<button className="link-btn" onClick={() => window.confirm("Remove this rubric?") && run(() => api(`/coordinator/components/${c.component_id}/rubric`, { method: "DELETE" }))}>Remove</button>
              </span>
            )}
          </div>
          <table className="rubric-table">
            <thead><tr><th>Criterion</th><th style={{ width: 90 }}>Max</th><th>Bands</th></tr></thead>
            <tbody>
              {c.rubric.criteria.map((k) => (
                <tr key={k.rubric_component_id}><td>{k.criterion_name}</td><td>{k.max_marks}</td><td className="muted small">{k.band_descriptors}</td></tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <div className="rubric muted small">
          No rubric. {!locked && <button className="link-btn" onClick={() => setMode("rubric")}>Add a rubric</button>}
          {!locked && <span> (needed for components that a panel marks by criteria)</span>}
        </div>
      )}
    </div>
  );
}

export default function SchemeDetail() {
  const { id } = useParams();
  const navigate = useNavigate();
  const [s, setS] = useState(null);
  const [error, setError] = useState("");
  const [adding, setAdding] = useState(false);

  const load = useCallback(() => {
    api(`/coordinator/schemes/${id}`).then(setS).catch((e) => setError(e.message));
  }, [id]);
  useEffect(load, [load]);

  // runs an API call that returns the updated scheme; returns true on success
  async function run(fn) {
    setError("");
    try {
      setS(await fn());
      return true;
    } catch (err) {
      setError(err.message);
      return false;
    }
  }

  async function newVersion() {
    setError("");
    try {
      const n = await api("/coordinator/schemes", { method: "POST", body: { copy_from_id: s.scheme_id } });
      navigate(`/coordinator/schemes/${n.scheme_id}`);
    } catch (err) {
      setError(err.message);
    }
  }

  async function deleteScheme() {
    if (!window.confirm(`Delete ${s.scheme_name} v${s.version_no}?`)) return;
    try {
      await api(`/coordinator/schemes/${s.scheme_id}`, { method: "DELETE" });
      navigate("/coordinator/schemes");
    } catch (err) {
      setError(err.message);
    }
  }

  if (!s) return <div>{error ? <div className="alert error">{error}</div> : <p>Loading...</p>}</div>;
  const state = s.locked ? "Locked" : s.complete ? "Ready" : "Draft";
  const pct = Math.min(100, s.total_weight);

  return (
    <div>
      <p className="small"><Link to="/coordinator/schemes">← All schemes</Link></p>
      <h1>{s.scheme_name} <span className="muted">v{s.version_no}</span> <span className={"pill " + STATE_CLASS[state]}>{state}</span></h1>
      <p className="muted">Created {s.created_on} · Used by: {s.batches.length ? s.batches.join(", ") : "no batch yet"}</p>
      {error && <div className="alert error" role="alert">{error}</div>}

      {s.locked && (
        <div className="alert info">
          <strong>Read-only.</strong> {s.locked_reason}
          <div style={{ marginTop: ".5rem" }}><button className="btn small" onClick={newVersion}>Create new version from this</button></div>
        </div>
      )}

      <div className="weights">
        <div className="weights-top">
          <span>Total weight <strong>{s.total_weight}</strong> / 100</span>
          <span className="muted">FYP-I {s.phase_weights["FYP-I"]}% · FYP-II {s.phase_weights["FYP-II"]}%</span>
        </div>
        <div className="bar"><div className={"fill " + (s.total_weight === 100 ? "ok" : "bad")} style={{ width: pct + "%" }} /></div>
      </div>
      {s.problems.length > 0 && !s.locked && (
        <ul className="problems">{s.problems.map((p) => <li key={p}>{p}</li>)}</ul>
      )}

      {["FYP-I", "FYP-II"].map((ph) => (
        <section key={ph}>
          <h2>{ph} <span className="muted small">({s.phase_weights[ph]}% of the final total)</span></h2>
          {s.components.filter((c) => c.phase === ph).length === 0 && <div className="empty">No {ph} components yet.</div>}
          {s.components.filter((c) => c.phase === ph).map((c) => (
            <ComponentCard key={c.component_id + "-" + c.weight + c.raw_max + (c.rubric ? c.rubric.rubric_id : "n")} c={c} locked={s.locked} run={run} />
          ))}
        </section>
      ))}

      {!s.locked && (
        <div className="panel-form">
          {adding ? (
            <>
              <h2>Add a component</h2>
              <ComponentForm
                initial={{ component_name: "", phase: "FYP-I", raw_max: "", weight: "" }}
                label="Add component"
                onCancel={() => setAdding(false)}
                onSave={async (body) => (await run(() => api(`/coordinator/schemes/${s.scheme_id}/components`, { method: "POST", body }))) && setAdding(false)}
              />
            </>
          ) : (
            <button className="btn" onClick={() => setAdding(true)}>+ Add a component</button>
          )}
        </div>
      )}

      {!s.locked && s.batches.length === 0 && (
        <p><button className="btn small danger" onClick={deleteScheme}>Delete this scheme</button></p>
      )}
    </div>
  );
}
