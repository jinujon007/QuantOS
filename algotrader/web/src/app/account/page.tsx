"use client";

import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { getSupabase } from "@/lib/supabase";

type Profile = {
  tenant_id: string;
  phone: string | null;
  display_name: string | null;
};

export default function AccountPage() {
  const router = useRouter();
  const supabase = getSupabase();
  const [profile, setProfile] = useState<Profile | null>(null);
  const [name, setName] = useState("");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);

  const authedFetch = useCallback(
    async (path: string, init?: RequestInit): Promise<Response | null> => {
      if (!supabase) return null;
      const { data } = await supabase.auth.getSession();
      const token = data.session?.access_token;
      if (!token) {
        router.replace("/login");
        return null;
      }
      return fetch(path, {
        ...init,
        headers: { ...init?.headers, Authorization: `Bearer ${token}` },
      });
    },
    [supabase, router],
  );

  useEffect(() => {
    let cancelled = false;
    (async () => {
      const response = await authedFetch("/backend/api/me");
      if (cancelled || !response) return;
      if (!response.ok) {
        setError(
          response.status === 503
            ? "The AlgoTrader API is not fully configured yet. Try again later."
            : "Could not load your profile.",
        );
        setLoading(false);
        return;
      }
      const data: Profile = await response.json();
      setProfile(data);
      setName(data.display_name ?? "");
      setLoading(false);
    })();
    return () => {
      cancelled = true;
    };
  }, [authedFetch]);

  if (!supabase) {
    return (
      <main className="flex flex-1 items-center justify-center px-6">
        <Card className="w-full max-w-sm">
          <CardHeader>
            <CardTitle>Account unavailable</CardTitle>
            <CardDescription>Authentication is not configured for this environment.</CardDescription>
          </CardHeader>
        </Card>
      </main>
    );
  }

  async function saveName(e: React.FormEvent) {
    e.preventDefault();
    setSaving(true);
    setError(null);
    setSaved(false);
    const response = await authedFetch("/backend/api/me", {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ display_name: name.trim() }),
    });
    setSaving(false);
    if (!response || !response.ok) {
      setError("Could not save your name. Please try again.");
      return;
    }
    setProfile(await response.json());
    setSaved(true);
  }

  async function signOut() {
    await supabase!.auth.signOut();
    router.replace("/login");
  }

  return (
    <main className="flex flex-1 items-center justify-center px-6">
      <Card className="w-full max-w-sm">
        <CardHeader>
          <CardTitle>Your account</CardTitle>
          <CardDescription>
            {loading ? "Loading your profile…" : (profile?.phone ?? "Signed in")}
          </CardDescription>
        </CardHeader>
        <CardContent>
          {loading ? (
            <p className="text-sm text-muted-foreground">Loading…</p>
          ) : (
            <form onSubmit={saveName} className="grid gap-4">
              <div className="grid gap-2">
                <Label htmlFor="name">Display name</Label>
                <Input
                  id="name"
                  value={name}
                  onChange={(e) => {
                    setName(e.target.value);
                    setSaved(false);
                  }}
                  placeholder="How should we address you?"
                  maxLength={60}
                />
              </div>
              {error && <p className="text-sm text-destructive">{error}</p>}
              {saved && <p className="text-sm text-muted-foreground">Saved.</p>}
              <Button type="submit" disabled={saving || name.trim().length === 0}>
                {saving ? "Saving…" : "Save"}
              </Button>
              <Button type="button" variant="outline" onClick={signOut}>
                Sign out
              </Button>
            </form>
          )}
        </CardContent>
      </Card>
    </main>
  );
}
