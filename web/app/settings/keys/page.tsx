"use client";

import { useCallback, useEffect, useState } from "react";

import { ApiErrorDisplay } from "@/components/api-error";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { apiFetch, type VaultSecretCreate, type VaultSecretList } from "@/lib/api/client";

type VaultTestResult = { ok: boolean; provider: string };

export default function ApiKeysPage() {
  const [secrets, setSecrets] = useState<VaultSecretList["secrets"]>([]);
  const [provider, setProvider] = useState("openai");
  const [apiKey, setApiKey] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [testMessage, setTestMessage] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const list = await apiFetch<VaultSecretList>("/vault/secrets");
      setSecrets(list.secrets);
    } catch (err) {
      setError(err);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  async function addKey(event: React.FormEvent) {
    event.preventDefault();
    setLoading(true);
    setError(null);
    setTestMessage(null);
    try {
      const body: VaultSecretCreate = { provider: provider.trim(), api_key: apiKey };
      await apiFetch("/vault/secrets", { method: "POST", json: body });
      setApiKey("");
      await load();
    } catch (err) {
      setError(err);
    } finally {
      setLoading(false);
    }
  }

  async function testKey(name: string) {
    setLoading(true);
    setError(null);
    setTestMessage(null);
    try {
      const result = await apiFetch<VaultTestResult>(`/vault/secrets/${encodeURIComponent(name)}/test`, {
        method: "POST",
      });
      setTestMessage(result.ok ? `Provider ${result.provider} responded OK.` : `Test failed for ${name}.`);
    } catch (err) {
      setError(err);
    } finally {
      setLoading(false);
    }
  }

  async function deleteKey(name: string) {
    if (!window.confirm(`Delete API key for ${name}?`)) {
      return;
    }
    setLoading(true);
    setError(null);
    setTestMessage(null);
    try {
      await apiFetch(`/vault/secrets/${encodeURIComponent(name)}`, { method: "DELETE" });
      await load();
    } catch (err) {
      setError(err);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="space-y-6">
      <div data-tour="page-settings">
        <h1 className="text-2xl font-semibold">API keys</h1>
        <p className="text-sm text-[hsl(var(--muted-foreground))]">
          Optional for local demo mode. Bring your own keys per provider. Only the last four
          characters are shown after save.
        </p>
      </div>

      {error ? <ApiErrorDisplay error={error} /> : null}
      {testMessage ? (
        <p className="rounded-md border border-[hsl(var(--border))] bg-[hsl(var(--muted))] px-3 py-2 text-sm">
          {testMessage}
        </p>
      ) : null}

      <Card>
        <CardHeader>
          <CardTitle className="text-base">Add or update key</CardTitle>
        </CardHeader>
        <CardContent>
          <form className="space-y-3" onSubmit={addKey}>
            <div className="space-y-1">
              <Label htmlFor="provider">Provider</Label>
              <Input id="provider" value={provider} onChange={(e) => setProvider(e.target.value)} required />
            </div>
            <div className="space-y-1">
              <Label htmlFor="api-key">API key</Label>
              <Input
                id="api-key"
                type="password"
                autoComplete="off"
                value={apiKey}
                onChange={(e) => setApiKey(e.target.value)}
                required
                minLength={8}
              />
            </div>
            <Button type="submit" disabled={loading}>
              {loading ? "Saving…" : "Save key"}
            </Button>
          </form>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="text-base">Stored keys</CardTitle>
        </CardHeader>
        <CardContent className="space-y-3">
          {loading && secrets.length === 0 ? (
            <p className="text-sm text-[hsl(var(--muted-foreground))]">Loading…</p>
          ) : null}
          {!loading && secrets.length === 0 ? (
            <p className="text-sm text-[hsl(var(--muted-foreground))]">No keys configured yet.</p>
          ) : null}
          {secrets.map((row) => (
            <div
              key={row.provider}
              className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-[hsl(var(--border))] px-3 py-2"
            >
              <div className="text-sm">
                <p className="font-medium">{row.provider}</p>
                <p className="text-[hsl(var(--muted-foreground))]">••••{row.last4}</p>
              </div>
              <div className="flex gap-2">
                <Button type="button" size="sm" variant="outline" disabled={loading} onClick={() => void testKey(row.provider)}>
                  Test
                </Button>
                <Button
                  type="button"
                  size="sm"
                  variant="destructive"
                  disabled={loading}
                  onClick={() => void deleteKey(row.provider)}
                >
                  Delete
                </Button>
              </div>
            </div>
          ))}
        </CardContent>
      </Card>
    </div>
  );
}