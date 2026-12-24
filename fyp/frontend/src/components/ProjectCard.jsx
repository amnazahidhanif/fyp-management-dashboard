const PILL = { Submitted: "wait", Approved: "ok", Rejected: "bad", Taken: "info" };

export default function ProjectCard({ p, showPartner = false, children }) {
  return (
    <div className="comp project">
      <div className="comp-head">
        <div>
          <strong>{p.title}</strong>{" "}
          <span className={"pill " + PILL[p.status]}>{p.status}</span>
          <div className="muted small">
            {showPartner && <>{p.company_name} · {p.partner_name} · </>}
            {p.difficulty_level} · {p.duration}
            {p.group_code && <> · taken by group {p.group_code}</>}
          </div>
        </div>
        {children && <div className="card-actions">{children}</div>}
      </div>
      {p.rejection_reason && <div className="alert error"><strong>Rejected:</strong> {p.rejection_reason}</div>}
      <p className="project-text">{p.description}</p>
      <dl className="facts">
        <dt>Expected deliverables</dt><dd>{p.expected_deliverables}</dd>
        {p.skills_needed && (<><dt>Skills needed</dt><dd>{p.skills_needed}</dd></>)}
        {p.reference_resources && (<><dt>Reference resources</dt><dd>{p.reference_resources}</dd></>)}
        {p.confidentiality_notes && (<><dt>Confidentiality</dt><dd>{p.confidentiality_notes}</dd></>)}
      </dl>
    </div>
  );
}
