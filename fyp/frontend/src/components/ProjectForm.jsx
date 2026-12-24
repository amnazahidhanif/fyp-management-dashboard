import { useState } from "react";
import Field from "./Field.jsx";

const EMPTY = {
  title: "", description: "", difficulty_level: "Intermediate", expected_deliverables: "", duration: "8 months",
  skills_needed: "", reference_resources: "", confidentiality_notes: "",
};

export default function ProjectForm({ initial, onSave, onCancel, label = "Save" }) {
  const [f, setF] = useState({ ...EMPTY, ...Object.fromEntries(Object.entries(initial || {}).map(([k, v]) => [k, v ?? ""])) });
  const [busy, setBusy] = useState(false);
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });

  async function submit(e) {
    e.preventDefault();
    setBusy(true);
    try {
      await onSave({
        title: f.title, description: f.description, difficulty_level: f.difficulty_level,
        expected_deliverables: f.expected_deliverables, duration: f.duration,
        skills_needed: f.skills_needed || null, reference_resources: f.reference_resources || null,
        confidentiality_notes: f.confidentiality_notes || null,
      });
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="inline-form" onSubmit={submit}>
      <Field label="Project title"><input value={f.title} onChange={set("title")} required minLength={5} maxLength={255} /></Field>
      <Field label="Description" hint="What problem does the project solve? At least 20 characters.">
        <textarea rows={4} value={f.description} onChange={set("description")} required minLength={20} />
      </Field>
      <div className="grid2">
        <Field label="Difficulty">
          <select value={f.difficulty_level} onChange={set("difficulty_level")}>
            <option>Beginner</option><option>Intermediate</option><option>Advanced</option>
          </select>
        </Field>
        <Field label="Duration"><input value={f.duration} onChange={set("duration")} required minLength={2} /></Field>
      </div>
      <Field label="Expected deliverables"><textarea rows={2} value={f.expected_deliverables} onChange={set("expected_deliverables")} required minLength={5} /></Field>
      <Field label="Skills needed (optional)"><input value={f.skills_needed} onChange={set("skills_needed")} /></Field>
      <Field label="Reference resources (optional)"><textarea rows={2} value={f.reference_resources} onChange={set("reference_resources")} /></Field>
      <Field label="Confidentiality notes (optional)"><textarea rows={2} value={f.confidentiality_notes} onChange={set("confidentiality_notes")} /></Field>
      <button className="btn small" disabled={busy}>{busy ? "Saving..." : label}</button>{" "}
      {onCancel && <button type="button" className="btn small ghost" onClick={onCancel}>Cancel</button>}
    </form>
  );
}
