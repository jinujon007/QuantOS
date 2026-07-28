"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { authedFetch, useAuthedLoad } from "@/lib/api";
import { getSupabase } from "@/lib/supabase";

type Profile = {
  tenant_id: string;
  phone: string | null;
  display_name: string | null;
};

const ERRORS = {
  503: "The AlgoTrader API is not fully configured yet. Try again later.",
  failed: "Could not load your profile.",
};

export default function AccountPage() {
  const router = useRouter();
  const supabase = getSupabase();
  const {
    data: profile,
    setData: setProfile,
    error: loadError,
  } = useAuthedLoad<Profile>("/backend/api/me", ERRORS);
  const [draft, setDraft] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);

  const loading = !profile && !loadError;
  const name = draft ?? profile?.display_name ?? "";
  const error = loadError ?? saveError;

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
    setSaveError(null);
    setSaved(false);
    try {
      const response = await authedFetch("/backend/api/me", {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ display_name: name.trim() }),
      });
      if (!response) {
        router.replace("/login");
        return;
      }
      if (!response.ok) {
        setSaveError("Could not save your name. Please try again.");
        return;
      }
      setProfile(await response.json());
      setSaved(true);
    } catch {
      setSaveError("Could not reach AlgoTrader. Check your connection and try again.");
    } finally {
      setSaving(false);
    }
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
                    setDraft(e.target.value);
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
