import { Navigate, Route, Routes } from "react-router-dom";
import { useAuth } from "./auth.jsx";
import Layout from "./components/Layout.jsx";
import Login from "./pages/Login.jsx";
import SignupStudent from "./pages/SignupStudent.jsx";
import SignupIndustry from "./pages/SignupIndustry.jsx";
import AcceptInvite from "./pages/AcceptInvite.jsx";
import Home from "./pages/Home.jsx";
import Approvals from "./pages/Approvals.jsx";
import Staff from "./pages/Staff.jsx";
import Batches from "./pages/Batches.jsx";
import Schemes from "./pages/Schemes.jsx";
import SchemeDetail from "./pages/SchemeDetail.jsx";
import MyIdeas from "./pages/MyIdeas.jsx";
import ProjectReview from "./pages/ProjectReview.jsx";
import StudentProjects from "./pages/StudentProjects.jsx";
import StudentEligibility from "./pages/StudentEligibility.jsx";
import StudentGroup from "./pages/StudentGroup.jsx";
import SupervisorGroups from "./pages/SupervisorGroups.jsx";
import CoordinatorEligibility from "./pages/CoordinatorEligibility.jsx";
import Milestones from "./pages/Milestones.jsx";
import StudentMilestones from "./pages/StudentMilestones.jsx";
import GroupProgress from "./pages/GroupProgress.jsx";
import StudentProject from "./pages/StudentProject.jsx";
import StudentResults from "./pages/StudentResults.jsx";
import Proposals from "./pages/Proposals.jsx";
import CoordinatorResults from "./pages/CoordinatorResults.jsx";
import { PanelEvaluations, EvaluateForm } from "./pages/PanelEvaluations.jsx";
import SupervisorMarks from "./pages/SupervisorMarks.jsx";
import Panels from "./pages/Panels.jsx";
import MyPanels from "./pages/MyPanels.jsx";
import CoordinatorGroups from "./pages/CoordinatorGroups.jsx";

function RequireRole({ roles, children }) {
  const { user, loading } = useAuth();
  if (loading) return <p className="center-note">Loading...</p>;
  if (!user) return <Navigate to="/login" replace />;
  if (roles && !roles.includes(user.role)) return <Navigate to="/home" replace />;
  return children;
}

function RequirePanel({ children }) {
  const { user, loading } = useAuth();
  if (loading) return <p className="center-note">Loading...</p>;
  if (!user) return <Navigate to="/login" replace />;
  if (user.role !== "panel_member" && !user.is_panel_member) return <Navigate to="/home" replace />;
  return children;
}

function GuestOnly({ children }) {
  const { user, loading } = useAuth();
  if (loading) return <p className="center-note">Loading...</p>;
  return user ? <Navigate to="/home" replace /> : children;
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<GuestOnly><Login /></GuestOnly>} />
      <Route path="/signup/student" element={<GuestOnly><SignupStudent /></GuestOnly>} />
      <Route path="/signup/industry" element={<GuestOnly><SignupIndustry /></GuestOnly>} />
      <Route path="/accept-invite" element={<AcceptInvite />} />

      <Route element={<RequireRole><Layout /></RequireRole>}>
        <Route path="/home" element={<Home />} />
        <Route path="/coordinator/approvals" element={<RequireRole roles={["coordinator"]}><Approvals /></RequireRole>} />
        <Route path="/coordinator/staff" element={<RequireRole roles={["coordinator"]}><Staff /></RequireRole>} />
        <Route path="/coordinator/batches" element={<RequireRole roles={["coordinator"]}><Batches /></RequireRole>} />
        <Route path="/coordinator/schemes" element={<RequireRole roles={["coordinator"]}><Schemes /></RequireRole>} />
        <Route path="/coordinator/projects" element={<RequireRole roles={["coordinator"]}><ProjectReview /></RequireRole>} />
        <Route path="/industry/projects" element={<RequireRole roles={["industry"]}><MyIdeas /></RequireRole>} />
        <Route path="/student/eligibility" element={<RequireRole roles={["student"]}><StudentEligibility /></RequireRole>} />
        <Route path="/student/group" element={<RequireRole roles={["student"]}><StudentGroup /></RequireRole>} />
        <Route path="/supervisor/groups" element={<RequireRole roles={["supervisor"]}><SupervisorGroups /></RequireRole>} />
        <Route path="/coordinator/eligibility" element={<RequireRole roles={["coordinator"]}><CoordinatorEligibility /></RequireRole>} />
        <Route path="/coordinator/groups" element={<RequireRole roles={["coordinator"]}><CoordinatorGroups /></RequireRole>} />
        <Route path="/coordinator/panels" element={<RequireRole roles={["coordinator"]}><Panels /></RequireRole>} />
        <Route path="/panel/my" element={<RequirePanel><MyPanels /></RequirePanel>} />
        <Route path="/coordinator/milestones" element={<RequireRole roles={["coordinator"]}><Milestones /></RequireRole>} />
        <Route path="/student/milestones" element={<RequireRole roles={["student"]}><StudentMilestones /></RequireRole>} />
        <Route path="/supervisor/groups/:id" element={<RequireRole roles={["supervisor"]}><GroupProgress /></RequireRole>} />
        <Route path="/student/project" element={<RequireRole roles={["student"]}><StudentProject /></RequireRole>} />
        <Route path="/student/results" element={<RequireRole roles={["student"]}><StudentResults /></RequireRole>} />
        <Route path="/coordinator/proposals" element={<RequireRole roles={["coordinator"]}><Proposals /></RequireRole>} />
        <Route path="/coordinator/results" element={<RequireRole roles={["coordinator"]}><CoordinatorResults /></RequireRole>} />
        <Route path="/panel/evaluations" element={<RequirePanel><PanelEvaluations /></RequirePanel>} />
        <Route path="/panel/evaluate/:gp/:phase" element={<RequirePanel><EvaluateForm /></RequirePanel>} />
        <Route path="/supervisor/groups/:id/marks" element={<RequireRole roles={["supervisor"]}><SupervisorMarks /></RequireRole>} />
        <Route path="/student/projects" element={<RequireRole roles={["student"]}><StudentProjects /></RequireRole>} />
        <Route path="/coordinator/schemes/:id" element={<RequireRole roles={["coordinator"]}><SchemeDetail /></RequireRole>} />
      </Route>

      <Route path="*" element={<Navigate to="/home" replace />} />
    </Routes>
  );
}
