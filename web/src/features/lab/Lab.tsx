import { NavLink } from "react-router-dom";

export function LabHeader({ title, description }: { title: string; description: string }) {
  return <header className="lab-header">
    <div><p className="dim">Research Lab</p><h1>{title}</h1><p className="dim">{description}</p></div>
    <nav className="workspace-tabs" aria-label="Research Lab views">
      <NavLink to="/runs">History</NavLink><NavLink to="/experiments">Experiments</NavLink><NavLink to="/evaluation">Evaluation</NavLink>
    </nav>
  </header>;
}

const outcomes: Record<string, string> = {
  evaluated: "Evaluated",
  before_target: "Before target",
  calendar_wait: "Calendar wait",
  data_lag_window: "Within data lag window",
  due_unresolved: "Due · no outcome recorded",
  unavailable: "Outcome unavailable",
};
export const outcomeLabel = (state?: string) => outcomes[state ?? ""] ?? "No outcome recorded";
