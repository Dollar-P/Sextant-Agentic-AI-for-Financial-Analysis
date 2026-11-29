import { Link, useOutletContext } from "react-router-dom";
import type { AnalysisOptions } from "../../lib/analysis";
import { useApi } from "../../lib/api";
import { usd } from "../../lib/format";
import { label } from "../../lib/report";
import { useWorkspace } from "../../lib/workspace";
import { Loading } from "../../ui/components";
import { Icon } from "../../ui/Icon";
import { PageHeading } from "../../ui/Page";
import type { Health } from "../../ui/Shell";

export function Settings() {
  const { appearance, setAppearance, mode, setMode } = useWorkspace();
  const { health } = useOutletContext<{ health: ReturnType<typeof useApi<Health>> }>();
  const options = useApi<AnalysisOptions>("/analysis/options");
  const budget = useApi<{ budget_thb: number; tracked_usd: number; estimated_actual_usd: number }>("/budget");
  return <article className="product-page">
    <PageHeading title="Settings" text="Personalize your workspace and inspect the local application configuration." />
    <div className="settings-grid">
      <section className="product-panel"><h2>Preferences</h2>
        <fieldset className="settings-options"><legend>Appearance</legend>
          {(["light", "dark", "system"] as const).map((theme) => <label key={theme}><input type="radio" name="appearance"
            checked={appearance === theme} onChange={() => setAppearance(theme)} />{label(theme)}</label>)}
        </fieldset>
        <fieldset className="settings-options"><legend>Interface mode</legend>
          {(["standard", "research"] as const).map((option) => <label key={option}><input type="radio" name="interface"
            checked={mode === option} onChange={() => setMode(option)} />{label(option)}</label>)}
        </fieldset>
        <p className="dim">Standard starts with the essentials. Research shows more configuration and report detail. Both use the same saved research.</p>
      </section>
      <section className="product-panel"><h2>Local environment</h2>
        <Loading loading={health.loading} error={health.error} retry={health.reload} />
        {health.data && <dl className="settings-facts">
          <div><dt>Application</dt><dd>Sextant · local workspace</dd></div>
          <div><dt>API connection</dt><dd>{health.data.ok ? "Connected" : "Unavailable"}</dd></div>
          <div><dt>Market data</dt><dd>{health.data.offline ? "Offline · recorded fixtures" : "Provider data"}</dd></div>
          <div><dt>Analysis execution</dt><dd>{health.data.runs === "mock only" ? "Scripted mock only" : "Managed profiles enabled"}</dd></div>
          <div><dt>Research database</dt><dd>{health.data.db}</dd></div>
        </dl>}
        <Link to="/tools">Data source inventory <Icon name="arrow" size={15} /></Link>
      </section>
      <section className="product-panel"><h2>Models and providers</h2>
        <Loading loading={options.loading} error={options.error} retry={options.reload} />
        {options.data && <dl className="settings-facts">{options.data.profiles.map((profile) => <div key={profile.id}>
          <dt>{profile.label}</dt><dd>{profile.disabled_reason ?? "Configured"}{Object.values(profile.pipelines[0]?.models ?? {}).filter(Boolean).length > 0 &&
            <small>{[...new Set(Object.values(profile.pipelines[0].models).filter(Boolean))].join(" · ")}</small>}</dd>
        </div>)}</dl>}
        <Link to="/tools?view=models">Model catalog and pricing <Icon name="arrow" size={15} /></Link>
      </section>
      <section className="product-panel"><h2>Tracked budget</h2>
        <Loading loading={budget.loading} error={budget.error} retry={budget.reload} />
        {budget.data && <dl className="settings-facts">
          <div><dt>Configured total</dt><dd>{budget.data.budget_thb.toLocaleString()} THB</dd></div>
          <div><dt>Observed list-price spend</dt><dd>{usd(budget.data.tracked_usd)}</dd></div>
          <div><dt>After local Search allowance</dt><dd>{usd(budget.data.estimated_actual_usd)}</dd></div>
        </dl>}
        <p className="dim">Estimates appear in the run preview. Check independent billing with the provider.</p>
      </section>
      <section className="product-panel settings-help"><h2>Getting started</h2>
        <ol><li><Link to="/explore">Explore an asset</Link> and check its market data source and observation date.</li>
          <li><Link to="/analysis">Run a scripted demo</Link> to see a report without model charges.</li>
          <li>For managed analysis, follow the Local or Gemini setup in the repository README, then start the loopback launcher. Review and confirm each run in Sextant.</li></ol>
      </section>
    </div>
  </article>;
}
