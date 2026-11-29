import { label } from "../lib/report";

const names: Record<string, string> = {
  price_and_sigma: "Collect price and volatility data", data_quality: "Check data quality", news: "Review news",
  analysts: "Analyst research", aggregate: "Combine analyst findings", debate: "Bull and bear debate",
  judge: "Synthesis and judgement", forecast: "Generate forecast", record: "Save report", done: "Complete",
};

export const stageLabel = (stage: string) => names[stage] ?? label(stage);

export default function StageTimeline({ stages, active }: { stages: string[]; active: boolean }) {
  if (!stages.length) return null;
  return <ol className="stage-timeline" aria-label="Reported stages">
    {stages.map((stage, index) => {
      const current = active && index === stages.length - 1;
      return <li key={`${stage}-${index}`} aria-current={current ? "step" : undefined}>
        <i aria-hidden="true" />{stageLabel(stage)}{current && <small>Current stage</small>}
      </li>;
    })}
  </ol>;
}
