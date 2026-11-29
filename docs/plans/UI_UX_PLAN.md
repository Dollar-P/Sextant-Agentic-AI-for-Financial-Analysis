# Sextant V2 UI plan

Base branch `codex/research-workspace` at `336e3f4`. Implementation branch `codex/ui-ux-v2`.

## Baseline audit

Reviewed the release and architecture guides, React routes and page components, CSS, REST and SSE clients, and the Chrome harness. The owner-approved R1.1, R2, R3 and R4 views are the reference for preserving report context, market source labels, controlled execution and evaluation semantics.

The seeded offline browser run covers discovery, market chart and all four data categories, saved reports and their evidence, history and jobs, experiments, evaluation, the registry and prompt editor. The fake-provider run covers configuration, pricing, consent, progress, partial completion, cancellation and interruption. Record the light and dark baseline under `review/v2`.

| Observed friction | V2 response |
| --- | --- |
| Discovery is the landing page and links mainly into assets. Analysis, job history and model information require finding their parent pages first. | Add a home workspace, explicit destinations and a keyboard-accessible asset search across pages. |
| The header, research workspaces and native controls use separate visual styles. Dark appearance follows only the OS. | Centralize palette, typography, spacing and interaction tokens. Provide persistent light, dark and system settings. |
| Report overview introduces committee scores and model confidence alongside the investment narrative. | Lead with the saved summary and forecast context in Standard mode. Keep analyst views, debate, evidence and advanced details accessible. |
| The launch dialog opens only from an asset and uses pipeline terminology by default. Mock and managed runs take different paths. | Add a guided asset entry point and a demo review step. Reuse the bound preview and acknowledgement for managed runs. |
| History mixes lifecycle, spend and evaluation details. | Provide a straightforward report finder and keep the full filters, jobs and comparisons in Research Lab. |
| Some tables and charts need local scrolling on phones. Loading is mostly plain text. | Maintain local table scroll, preserve interactive chart controls and provide consistent loading, retry and disclosure states. |

## Routes and state

Home uses `/`; discovery moves to `/explore`. Add `/analysis`, `/watchlist`, `/reports` and `/settings`. Preserve `/asset/:ticker`, `/analysis/:id`, `/runs`, `/run/:id`, `/snapshot/:id`, `/evaluation`, `/experiments`, `/prompts` and `/tools`, including historical report fragments and query parameters. The Plugins destination uses `/tools`.

Browser storage owns appearance, Standard or Research mode, sidebar state, recent assets and watchlist. Standard mode starts with plain-language views and offers disclosures for research detail. Research mode restores prominent links and full configuration. Both use the same API, persistent research ledger and current-data projections. Tracked cost, admission estimates and provider billing retain their distinct meanings.

Market overview uses a small set of curated instrument quotes from existing price history reads, with source and latest bar date. Report lookup uses server-side ticker filtering and cursor pagination. No backend contract is required. Model and profile setup stays in local configuration, plugin inventory stays read-only, and deterministic feature ablations keep the documented Python workflow.

## Implementation phases

1. Audit the offline app and capture both system appearances.
2. Centralize design tokens and build the shell, global search and preferences.
3. Add home, watchlist, discovery and contextual asset actions.
4. Add guided launch, data-driven progress and a progressive report overview.
5. Add report search and settings. Refine research, evaluation and plugin navigation.
6. Verify focus, keyboard and responsive behavior at the four requested sizes.
7. Run the Python suite, TypeScript build and offline browser regressions. Capture final screenshots and document startup, scope and gaps.
