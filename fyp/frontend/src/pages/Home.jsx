import { Link } from "react-router-dom";
import { ROLE_LABEL, useAuth } from "../auth.jsx";

const COMING = {
  student: "Your group, supervisor requests, proposals and marks will appear here.",
  supervisor: "Your assigned groups, progress reports and FYP-I marks will appear here.",
  panel_member: "Marking sheets will appear here.",
  industry: "More tools for industry partners will appear here.",
};

export default function Home() {
  const { user } = useAuth();
  return (
    <div>
      <h1>Welcome, {user.full_name}</h1>
      <p className="muted">Signed in as {ROLE_LABEL[user.role]} ({user.email})</p>
      {user.role === "coordinator" ? (
        <div className="cards">
          <Link className="card" to="/coordinator/approvals">
            <h3>Approvals</h3>
            <p>Approve or reject new student and industry partner sign-ups.</p>
          </Link>
          <Link className="card" to="/coordinator/staff">
            <h3>Staff</h3>
            <p>Create supervisors and panel members and send them an invite link.</p>
          </Link>
          <Link className="card" to="/coordinator/batches">
            <h3>Batches</h3>
            <p>Create batches, set their status and choose the marking scheme each one uses.</p>
          </Link>
          <Link className="card" to="/coordinator/schemes">
            <h3>Marking schemes</h3>
            <p>Components, weights and rubrics that turn panel and supervisor marks into the final result.</p>
          </Link>
          <Link className="card" to="/coordinator/eligibility">
            <h3>Eligibility</h3>
            <p>Verify student transcripts and credit hours.</p>
          </Link>
          <Link className="card" to="/coordinator/groups">
            <h3>Groups</h3>
            <p>See every group, its members and supervisor.</p>
          </Link>
          <Link className="card" to="/coordinator/panels">
            <h3>Panels</h3>
            <p>Build evaluation panels, set presentation dates, allocate groups and manage evaluation permission.</p>
          </Link>
          <Link className="card" to="/coordinator/milestones">
            <h3>Milestones</h3>
            <p>Set deadlines per batch and track which groups are on time, late or missing.</p>
          </Link>
          <Link className="card" to="/coordinator/proposals">
            <h3>Proposals and documents</h3>
            <p>Decide on proposals (with similarity check) and record Turnitin results.</p>
          </Link>
          <Link className="card" to="/coordinator/results">
            <h3>Results</h3>
            <p>Lock panel evaluations, publish results, issue marksheets.</p>
          </Link>
          <Link className="card" to="/coordinator/projects">
            <h3>Project ideas</h3>
            <p>Review, improve, approve or reject ideas from industry partners.</p>
          </Link>
        </div>
      ) : (
        <>
          {user.role === "industry" && (
            <div className="cards">
              <Link className="card" to="/industry/projects"><h3>My project ideas</h3><p>Submit ideas and follow their review status.</p></Link>
            </div>
          )}
          {user.role === "student" && (
            <div className="cards">
              <Link className="card" to="/student/eligibility"><h3>Eligibility</h3><p>Submit your credit hours and transcript.</p></Link>
              <Link className="card" to="/student/group"><h3>My group</h3><p>Create a group, invite classmates and ask a supervisor.</p></Link>
              <Link className="card" to="/student/project"><h3>My project</h3><p>Take an industry idea or submit your own proposal. See similarity and Turnitin results.</p></Link>
              <Link className="card" to="/student/results"><h3>My results</h3><p>Your phase marks, final grade and marksheet.</p></Link>
              <Link className="card" to="/student/milestones"><h3>Milestones</h3><p>Upload your group's files before each deadline and read your supervisor's progress reports.</p></Link>
              <Link className="card" to="/student/projects"><h3>Industry project ideas</h3><p>Browse ideas approved by the coordinator.</p></Link>
            </div>
          )}
          {user.role === "supervisor" && (
            <div className="cards">
              <Link className="card" to="/supervisor/groups"><h3>My groups</h3><p>Answer group requests, check milestones and write progress reports.</p></Link>
            </div>
          )}
          {(user.role === "panel_member" || user.is_panel_member) && (
            <div className="cards">
              <Link className="card" to="/panel/my"><h3>My panels</h3><p>Your panels, presentation dates and the groups you will evaluate.</p></Link>
              <Link className="card" to="/panel/evaluations"><h3>Evaluations</h3><p>Enter the panel's rubric marks (panel chair).</p></Link>
            </div>
          )}
          <div className="alert info">{COMING[user.role]} This part is built in a later step.</div>
        </>
      )}
    </div>
  );
}
