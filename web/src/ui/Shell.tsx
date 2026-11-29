import { useEffect, useRef, useState } from "react";
import { Link, Outlet, useLocation } from "react-router-dom";
import { useApi } from "../lib/api";
import { useWorkspace } from "../lib/workspace";
import AssetSearch from "./AssetSearch";
import { Icon, type IconName } from "./Icon";

export interface Health { ok: boolean; offline: boolean; runs: string; db: string }

const destinations: { to: string; label: string; icon: IconName }[][] = [
  [
    { to: "/", label: "Home", icon: "home" },
    { to: "/explore", label: "Explore", icon: "explore" },
    { to: "/analysis", label: "AI Analysis", icon: "analysis" },
    { to: "/watchlist", label: "Watchlist", icon: "star" },
    { to: "/reports", label: "Reports", icon: "report" },
  ],
  [
    { to: "/runs", label: "Research Lab", icon: "lab" },
    { to: "/evaluation", label: "Evaluation", icon: "evaluation" },
    { to: "/tools", label: "Plugins", icon: "plugins" },
    { to: "/settings", label: "Settings", icon: "settings" },
  ],
];

function destination(path: string) {
  const base = path.split("/")[1];
  const parents: Record<string, string> = { asset: "/explore", run: "/reports", snapshot: "/reports", experiments: "/runs", prompts: "/tools" };
  return parents[base] ?? `/${base}`;
}

function Sidebar({ close }: { close?: () => void }) {
  const { mode, setMode, collapsed, setCollapsed } = useWorkspace();
  const { pathname } = useLocation();
  const current = destination(pathname);
  const modeLabel = mode === "research" ? "Research mode" : "Standard mode";
  return <>
    <div className="sidebar-top">
      <Link className="brand" to="/" onClick={close} aria-label="Sextant home"><span className="brand-mark"><Icon name="brand" size={21} /></span><strong>Sextant</strong></Link>
      <button className="icon-button sidebar-toggle" type="button" title={close ? "Close navigation" : collapsed ? "Expand sidebar" : "Collapse sidebar"}
        aria-label={close ? "Close navigation" : collapsed ? "Expand sidebar" : "Collapse sidebar"}
        aria-expanded={close ? undefined : !collapsed} onClick={close ?? (() => setCollapsed(!collapsed))}><Icon name={close ? "close" : "panel"} size={17} /></button>
    </div>
    <nav className="sidebar-nav" aria-label="Main navigation">
      {destinations.map((group, index) => <div className="sidebar-group" key={index}>
        <p>{index ? "Research tools" : "Workspace"}</p>
        {group.map(({ to, label, icon }) => <Link to={to} key={to} onClick={close} title={label} aria-label={label}
          className={current === to ? "selected" : undefined} aria-current={current === to ? "page" : undefined}>
          <Icon name={icon} /><span>{label}</span></Link>)}
      </div>)}
    </nav>
    <div className="sidebar-bottom">
      <button type="button" title={modeLabel} aria-label={`Interface mode · ${modeLabel}`} aria-pressed={mode === "research"} className="mode-switch"
        onClick={() => setMode(mode === "research" ? "standard" : "research")}>
        <Icon name="lab" size={16} /><span>{modeLabel}</span><i aria-hidden="true" />
      </button>
    </div>
  </>;
}

export default function Shell() {
  const { collapsed, mode, notice } = useWorkspace();
  const { pathname } = useLocation();
  const health = useApi<Health>("/health");
  const search = useRef<HTMLDialogElement>(null);
  const mobile = useRef<HTMLDialogElement>(null);
  const [searchOpen, setSearchOpen] = useState(false);
  const current = destinations.flat().find((item) => item.to === destination(pathname));
  const detail = pathname !== current?.to;

  function openSearch() {
    if (document.querySelector("dialog[open]")) return;
    search.current?.showModal();
    setSearchOpen(true);
  }

  useEffect(() => {
    function shortcut(event: KeyboardEvent) {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        openSearch();
      }
    }
    document.addEventListener("keydown", shortcut);
    return () => document.removeEventListener("keydown", shortcut);
  }, []);
  useEffect(() => {
    window.scrollTo(0, 0);
  }, [pathname]);
  useEffect(() => {
    const desktop = matchMedia("(min-width: 901px)");
    function closeDrawer() {
      if (desktop.matches) mobile.current?.close();
    }
    desktop.addEventListener("change", closeDrawer);
    return () => desktop.removeEventListener("change", closeDrawer);
  }, []);

  const sourceLabel = health.data ? health.data.offline ? "Offline demo" : "Provider data" : health.error ? "API unavailable" : "Connecting";
  const sourceStatus = health.data ? health.data.offline ? "offline" : "provider" : health.error ? "error" : "loading";
  return <div className={`app-shell${collapsed ? " sidebar-collapsed" : ""}`} data-mode={mode}>
    <a href="#main-content" className="skip-link">Skip to content</a>
    <aside className="sidebar"><Sidebar /></aside>
    <dialog ref={mobile} className="mobile-sidebar" aria-label="Navigation menu"
      onClick={(event) => { if (event.target === event.currentTarget) mobile.current?.close(); }}>
      <div className="mobile-sidebar-inner"><Sidebar close={() => mobile.current?.close()} /></div>
    </dialog>
    <div className="app-content">
      <header className="topbar">
        <button className="icon-button mobile-menu" aria-label="Open navigation" onClick={() => mobile.current?.showModal()}><Icon name="menu" /></button>
        <nav className="breadcrumbs" aria-label="Breadcrumb">
          {current && detail ? <><Link to={current.to}>{current.label}</Link><Icon name="chevron" size={13} />
            <span>{pathname.startsWith("/asset/") ? "Asset workspace" : pathname.startsWith("/run/") ? "Research report"
              : pathname.startsWith("/snapshot/") ? "Source snapshot" : pathname.startsWith("/analysis/") ? "Analysis progress"
                : pathname.startsWith("/experiments") ? "Experiments" : "Prompts"}</span></> : <span>{current?.label ?? "Sextant"}</span>}
        </nav>
        <button className="topbar-search" type="button" onClick={openSearch} aria-label="Search assets" aria-keyshortcuts="Control+k Meta+k">
          <Icon name="search" size={16} /><span>Search assets</span><kbd>Ctrl K</kbd>
        </button>
        <Link to="/settings" className="environment" data-status={sourceStatus} title={health.data?.runs ?? sourceLabel}><i aria-hidden="true" />{sourceLabel}</Link>
      </header>
      <main id="main-content" tabIndex={-1}><Outlet context={{ openSearch, health }} /></main>
      <footer>Research and education only. Investment decisions are your own.</footer>
    </div>
    <dialog ref={search} className="search-dialog" aria-labelledby="search-title"
      onClose={() => { if (!search.current?.open) setSearchOpen(false); }} onClick={(event) => { if (event.target === event.currentTarget) search.current?.close(); }}>
      <div className="search-dialog-inner">
        <div className="panel-heading"><h2 id="search-title">Search assets</h2>
          <button type="button" className="icon-button" aria-label="Close search" onClick={() => search.current?.close()}><Icon name="close" /></button></div>
        {searchOpen && <AssetSearch close={() => search.current?.close()} autofocus />}
      </div>
    </dialog>
    <div className="toast-container" role="status">{notice && <div className="toast"><Icon name="check" size={17} />{notice.message}</div>}</div>
  </div>;
}
