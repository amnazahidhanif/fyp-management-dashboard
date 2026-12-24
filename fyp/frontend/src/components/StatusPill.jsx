const CLS = { "On time": "ok", Late: "wait", Missing: "bad", Pending: "info" };
export default function StatusPill({ status }) {
  return <span className={"pill " + (CLS[status] || "info")}>{status}</span>;
}
