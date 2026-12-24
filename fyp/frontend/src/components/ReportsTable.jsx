export default function ReportsTable({ reports, onEdit }) {
  if (!reports.length) return <div className="empty">No progress reports yet.</div>;
  return (
    <table>
      <thead><tr><th>Date</th><th>Implementation</th><th>Iterations</th><th>Issues</th><th>Next steps</th>{onEdit && <th></th>}</tr></thead>
      <tbody>
        {reports.map((r) => (
          <tr key={r.report_id}>
            <td>{r.report_date}</td><td><strong>{r.implementation_pct}%</strong></td><td>{r.completed_iterations}</td>
            <td>{r.issues || "-"}</td><td>{r.next_steps || "-"}</td>
            {onEdit && <td className="actions">{r.can_edit && <button className="btn small ghost" onClick={() => onEdit(r)}>Correct</button>}</td>}
          </tr>
        ))}
      </tbody>
    </table>
  );
}
