"use client";

import { useCallback, useEffect, useState, type Dispatch, type SetStateAction } from "react";
import { useRouter } from "next/navigation";
import { getSupabase } from "@/lib/supabase";

// Authenticated fetch against the same-origin /backend proxy.
// Returns null when there is no session (caller redirects to /login).
export async function authedFetch(
  path: string,
  init?: RequestInit,
): Promise<Response | null> {
  const supabase = getSupabase();
  if (!supabase) return null;
  const { data } = await supabase.auth.getSession();
  const token = data.session?.access_token;
  if (!token) return null;
  return fetch(path, {
    ...init,
    headers: { ...init?.headers, Authorization: `Bearer ${token}` },
  });
}

// Page copy for a failed load: keyed by HTTP status, `failed` for the rest.
// Declare it at module scope — it is a dependency of the load effect.
export type LoadErrors = { failed: string } & Record<number, string>;

const OFFLINE = "Could not reach AlgoTrader. Check your connection and refresh.";

// One authed GET on mount. No session -> /login; anything else surfaces the
// page's own wording. `setData` for local edits, `reload()` to refetch.
export function useAuthedLoad<T>(
  path: string,
  errors: LoadErrors,
): {
  data: T | null;
  setData: Dispatch<SetStateAction<T | null>>;
  error: string | null;
  reload: () => void;
} {
  const router = useRouter();
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [tick, setTick] = useState(0);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const response = await authedFetch(path);
        if (cancelled) return;
        if (!response) {
          router.replace("/login");
          return;
        }
        if (!response.ok) {
          setError(errors[response.status] ?? errors.failed);
          return;
        }
        setData(await response.json());
      } catch {
        if (!cancelled) setError(OFFLINE);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [path, errors, router, tick]);

  return { data, setData, error, reload: useCallback(() => setTick((t) => t + 1), []) };
}
