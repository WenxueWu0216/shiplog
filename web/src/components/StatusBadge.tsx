import type { Status } from "../types";

const LABELS: Record<Status, { label: string; icon: string }> = {
  done: { label: "Done", icon: "✓" },
  in_progress: { label: "In progress", icon: "●" },
  overdue: { label: "Overdue", icon: "!" },
  not_started: { label: "Not started", icon: "○" },
};

export function StatusBadge({ status }: { status: Status }) {
  const { label, icon } = LABELS[status];
  return (
    <span className={`status status-${status}`}>
      <span aria-hidden="true" className="status-icon">{icon}</span>
      {label}
    </span>
  );
}
