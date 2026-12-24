import { useEffect, useState } from "react";
import { api } from "../api.js";
import ProjectCard from "../components/ProjectCard.jsx";

export default function StudentProjects() {
  const [rows, setRows] = useState(null);
  const [error, setError] = useState("");
  const [q, setQ] = useState("");
  const [level, setLevel] = useState("");

  useEffect(() => {
    api("/student/projects").then(setRows).catch((e) => setError(e.message));
  }, []);

  const shown = (rows || []).filter(
    (p) => (!level || p.difficulty_level === level) &&
      (!q.trim() || (p.title + " " + p.description + " " + p.company_name + " " + (p.skills_needed || "")).toLowerCase().includes(q.trim().toLowerCase()))
  );

  return (
    <div>
      <h1>Industry project ideas</h1>
      <p className="muted">Approved ideas from industry partners. When your group is formed you will be able to choose one, or write your own proposal.</p>
      {error && <div className="alert error" role="alert">{error}</div>}
      <div className="filters">
        <input placeholder="Search title, company or skills" value={q} onChange={(e) => setQ(e.target.value)} />
        <select value={level} onChange={(e) => setLevel(e.target.value)}>
          <option value="">All difficulty levels</option>
          <option>Beginner</option><option>Intermediate</option><option>Advanced</option>
        </select>
      </div>
      {rows === null ? (
        <p>Loading...</p>
      ) : shown.length === 0 ? (
        <div className="empty">{rows.length === 0 ? "No approved ideas yet." : "No ideas match your search."}</div>
      ) : (
        shown.map((p) => <ProjectCard key={p.project_id} p={p} showPartner />)
      )}
    </div>
  );
}
