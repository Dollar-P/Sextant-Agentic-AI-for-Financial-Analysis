import { useWorkspace } from "../lib/workspace";
import { Icon } from "./Icon";

export function WatchButton({ symbol, iconOnly = false }: { symbol: string; iconOnly?: boolean }) {
  const { watchlist, toggleWatch } = useWorkspace();
  const saved = watchlist.includes(symbol);
  return <button type="button" className={iconOnly ? "icon-button watch-button" : "watch-button"} aria-pressed={saved}
    aria-label={`Watch ${symbol}`} title={saved ? `Remove ${symbol} from watchlist` : `Add ${symbol} to watchlist`}
    onClick={() => toggleWatch(symbol)}><Icon name="star" size={17} />{!iconOnly && (saved ? "Watching" : "Watch")}</button>;
}
