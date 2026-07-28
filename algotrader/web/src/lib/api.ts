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
