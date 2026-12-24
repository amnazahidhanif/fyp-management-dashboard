import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, apiForm } from "../api.js";
import Field from "../components/Field.jsx";

const PILL = { not_submitted: ["wait", "Not submitted"], waiting_verification: ["wait", "Waiting for verification"], approved: ["ok", "Eligible"], not_eligible: ["bad", "Not eligible"] };

export default function StudentEligibility() {
  const [e, setE] = useState(null);
  const [total, setTotal] = useState("");
  const [earned, setEarned] = useState("");
  const [file, setFile] = useState(null);
  const [error, setError] = useState("");
  const [msg, setMsg] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api("/student/eligibility").then((d) => {
      setE(d);
      if (d.total_credit_hours) { setTotal(String(d.total_credit_hours)); setEarned(String(d.credit_hours_earned)); }
    }).catch((x) => setError(x.message));
  }, []);

  async function submit(ev) {
    ev.preventDefault();
    setError(""); setMsg(""); setBusy(true);
    try {
      const form = new FormData();
      form.append("total_credit_hours", total);
      form.append("credit_hours_earned", earned);
      if (file) form.append("transcript", file);
      setE(await apiForm("/student/eligibility", form));
      setMsg("Submitted. The coordinator will verify your transcript.");
      setFile(null);
    } catch (x) {
      setError(x.message);
    } finally {
      setBusy(false);
    }
  }

  if (!e) return <div>{error ? <div className="alert error">{error}</div> : <p>Loading...</p>}</div>;
  const [cls, label] = PILL[e.state];

  return (
    <div>
      <h1>Eligibility</h1>
      <p className="muted">You need at least {e.min_credits} earned credit hours before you can create or join a group.</p>
      {msg && <div className="alert ok">{msg}</div>}
      {error && <div className="alert error" role="alert">{error}</div>}

      <div className="comp">
        <div className="comp-head"><strong>Status</strong><span className={"pill " + cls}>{label}</span></div>
        <p>{e.message}</p>
        {e.state === "approved" && <Link className="btn small" to="/student/group">Go to my group</Link>}
        {e.total_credit_hours != null && (
          <dl className="facts">
            <dt>Credit hours earned</dt><dd>{e.credit_hours_earned} of {e.total_credit_hours}</dd>
            <dt>Credit check</dt><dd>{e.credit_check_status}</dd>
            <dt>Verified by coordinator</dt><dd>{e.verified}</dd>
            <dt>Transcript</dt><dd>{e.transcript_uploaded ? "Uploaded" : "On file"}</dd>
          </dl>
        )}
      </div>

      {e.can_submit && (
        <form className="panel-form" onSubmit={submit}>
          <h2>{e.state === "not_submitted" ? "Submit your credit hours" : "Submit again"}</h2>
          <div className="grid2">
            <Field label="Total credit hours so far"><input type="number" min="1" max="400" value={total} onChange={(x) => setTotal(x.target.value)} required /></Field>
            <Field label="Credit hours earned (passed)"><input type="number" min="0" max="400" value={earned} onChange={(x) => setEarned(x.target.value)} required /></Field>
          </div>
          <Field label="Transcript (PDF, up to 5 MB)" hint={e.state === "not_submitted" ? "Required" : "Leave empty to keep the file you uploaded before"}>
            <input type="file" accept="application/pdf,.pdf" onChange={(x) => setFile(x.target.files[0] || null)} required={e.state === "not_submitted"} />
          </Field>
          <button className="btn" disabled={busy}>{busy ? "Sending..." : "Submit"}</button>
        </form>
      )}
    </div>
  );
}
