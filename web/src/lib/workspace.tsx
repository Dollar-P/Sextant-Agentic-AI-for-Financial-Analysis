import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";

export type Appearance = "light" | "dark" | "system";
export type InterfaceMode = "standard" | "research";

function usePreference<T>(key: string, initial: T, valid: (value: unknown) => boolean) {
  const [value, setValue] = useState<T>(() => {
    try {
      const saved: unknown = JSON.parse(localStorage.getItem(key) ?? "null");
      return valid(saved) ? saved as T : initial;
    } catch {
      return initial;
    }
  });
  useEffect(() => {
    try { localStorage.setItem(key, JSON.stringify(value)); } catch { /* Session state remains usable. */ }
  }, [key, value]);
  return [value, setValue] as const;
}

const symbolList = (value: unknown) =>
  Array.isArray(value) && value.every((symbol) => typeof symbol === "string" && symbol.length > 0 && symbol.length <= 100);

function useWorkspaceState() {
  const [appearance, setAppearance] = usePreference<Appearance>("sextant:appearance", "system",
    (value) => value === "light" || value === "dark" || value === "system");
  const [mode, setMode] = usePreference<InterfaceMode>("sextant:interface", "standard",
    (value) => value === "standard" || value === "research");
  const [collapsed, setCollapsed] = usePreference("sextant:sidebar-collapsed", false, (value) => typeof value === "boolean");
  const [watchlist, setWatchlist] = usePreference<string[]>("sextant:watchlist", [], symbolList);
  const [recent, setRecent] = usePreference<string[]>("sextant:recent-assets", [], symbolList);
  const [notice, setNotice] = useState<{ message: string }>();
  const trackAsset = useCallback((symbol: string) => {
    setRecent((items) => items[0] === symbol ? items : [symbol, ...items.filter((item) => item !== symbol)].slice(0, 8));
  }, [setRecent]);

  useEffect(() => {
    const system = matchMedia("(prefers-color-scheme: dark)");
    const apply = () => {
      document.documentElement.dataset.theme = appearance === "system" ? system.matches ? "dark" : "light" : appearance;
    };
    apply();
    if (appearance !== "system") return;
    system.addEventListener("change", apply);
    return () => system.removeEventListener("change", apply);
  }, [appearance]);

  useEffect(() => {
    if (!notice) return;
    const timer = window.setTimeout(() => setNotice(undefined), 4000);
    return () => window.clearTimeout(timer);
  }, [notice]);

  return {
    appearance, setAppearance, mode, setMode, collapsed, setCollapsed, watchlist, notice,
    trackAsset,
    recent,
    toggleWatch: (symbol: string) => {
      const saved = watchlist.includes(symbol);
      setWatchlist((items) => items.includes(symbol) ? items.filter((item) => item !== symbol) : [...items, symbol]);
      setNotice({ message: saved ? `${symbol} removed from watchlist` : `${symbol} added to watchlist` });
    },
  };
}

const WorkspaceContext = createContext<ReturnType<typeof useWorkspaceState> | null>(null);

export function WorkspaceProvider({ children }: { children: ReactNode }) {
  const state = useWorkspaceState();
  return <WorkspaceContext.Provider value={state}>{children}</WorkspaceContext.Provider>;
}

export function useWorkspace() {
  const state = useContext(WorkspaceContext);
  if (!state) throw new Error("WorkspaceProvider is required");
  return state;
}
