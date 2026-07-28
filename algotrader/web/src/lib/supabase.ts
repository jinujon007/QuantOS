import { createClient, type SupabaseClient } from "@supabase/supabase-js";

// Null when the project env is absent — pages render a clear
// "not configured" state instead of crashing (fail-closed UX).
export function getSupabase(): SupabaseClient | null {
  const url = process.env.NEXT_PUBLIC_SUPABASE_URL;
  const anonKey = process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY;
  if (!url || !anonKey) return null;
  return createClient(url, anonKey);
}
