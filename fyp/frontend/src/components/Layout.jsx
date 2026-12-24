import { NavLink, Outlet, useNavigate } from "react-router-dom";
import { ROLE_LABEL, useAuth } from "../auth.jsx";

export default function Layout() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();

  async function onLogout() {
    await logout();
    navigate("/login");
  }

  return (
    <div className="app">
      <header className="topbar">
        <div className="brand">FYP Management System</div>
        <nav>
          <NavLink to="/home">Home</NavLink>
          {user.role === "coordinator" && (
            <>
              <NavLink to="/coordinator/approvals">Approvals</NavLink>
              <NavLink to="/coordinator/staff">Staff</NavLink>
              <NavLink to="/coordinator/batches">Batches</NavLink>
              <NavLink to="/coordinator/schemes">Schemes</NavLink>
              <NavLink to="/coordinator/projects">Project ideas</NavLink>
              <NavLink to="/coordinator/eligibility">Eligibility</NavLink>
              <NavLink to="/coordinator/groups">Groups</NavLink>
              <NavLink to="/coordinator/panels">Panels</NavLink>
              <NavLink to="/coordinator/milestones">Milestones</NavLink>
              <NavLink to="/coordinator/proposals">Proposals</NavLink>
              <NavLink to="/coordinator/results">Results</NavLink>
            </>
          )}
          {user.role === "industry" && <NavLink to="/industry/projects">My ideas</NavLink>}
          {user.role === "student" && (
            <>
              <NavLink to="/student/eligibility">Eligibility</NavLink>
              <NavLink to="/student/group">My group</NavLink>
              <NavLink to="/student/project">Project</NavLink>
              <NavLink to="/student/milestones">Milestones</NavLink>
              <NavLink to="/student/results">Results</NavLink>
              <NavLink to="/student/projects">Project ideas</NavLink>
            </>
          )}
          {(user.role === "panel_member" || user.is_panel_member) && <NavLink to="/panel/my">My panels</NavLink>}
          {(user.role === "panel_member" || user.is_panel_member) && <NavLink to="/panel/evaluations">Evaluations</NavLink>}
          {user.role === "supervisor" && <NavLink to="/supervisor/groups">My groups</NavLink>}
        </nav>
        <div className="who">
          <span>
            {user.full_name} <small className="badge">{ROLE_LABEL[user.role]}</small>
            {user.is_panel_member && user.role !== "panel_member" && <small className="badge alt">Panel member</small>}
          </span>
          <button className="btn small ghost" onClick={onLogout}>Log out</button>
        </div>
      </header>
      <main className="content">
        <Outlet />
      </main>
    </div>
  );
}
