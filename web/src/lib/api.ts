// Small fetch wrapper (pattern from the Funny Oracle client) + a hook. All paths are under /api.
import { useCallback, useEffect, useState } from "react";

export class ApiError extends Error {
  status: number;
  body: unknown;
  constructor(status: number, message: string, body: unknown) {
    super(message);
    this.status = status;
    this.body = body;
  }
}

export async function req<T>(path: string, init?: RequestInit): Promise<T> {
  const r = await fetch(`/api${path}`, { ...init, headers: { "content-type": "application/json", ...(init?.headers ?? {}) } });
  const text = await r.text();
  let body: unknown = null;
  try {
    body = text ? JSON.parse(text) : null;
  } catch {
    body = text;
  }
  if (!r.ok) {
    const d = (body as { detail?: unknown } | null)?.detail;
    const message = (d as { message?: unknown } | null)?.message;
    throw new ApiError(r.status, typeof d === "string" ? d : typeof message === "string" ? message : `${r.status} ${r.statusText}`, body);
  }
  return body as T;
}

export const post = <T,>(path: string, data?: unknown) =>
  req<T>(path, { method: "POST", body: data === undefined ? undefined : JSON.stringify(data) });

export function useApi<T>(path: string | null): { data: T | null; error: string | null; loading: boolean; reload: () => void } {
  const [result, setResult] = useState<{ path: string; data: T | null; error: string | null; loading: boolean }>();
  const [tick, setTick] = useState(0);
  const reload = useCallback(() => setTick((t) => t + 1), []);
  useEffect(() => {
    if (!path) return;
    const controller = new AbortController();
    setResult((previous) => ({ path, data: previous?.path === path ? previous.data : null, error: null, loading: true }));
    req<T>(path, { signal: controller.signal })
      .then((data) => {
        if (!controller.signal.aborted) setResult({ path, data, error: null, loading: false });
      })
      .catch((e: Error) => {
        if (!controller.signal.aborted) setResult((previous) => ({ path, data: previous?.path === path ? previous.data : null, error: e.message, loading: false }));
      });
    return () => controller.abort();
  }, [path, tick]);
  return result?.path === path ? { ...result, reload } : { data: null, error: null, loading: path !== null, reload };
}
