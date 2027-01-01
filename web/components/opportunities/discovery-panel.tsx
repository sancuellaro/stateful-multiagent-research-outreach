"use client";

import { useCallback, useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  createWatchlist,
  deleteWatchlist,
  fetchWatchlists,
  runDiscovery,
  syncWatchlist,
  type DiscoveryRun,
  type Watchlist,
} from "@/lib/api/watchlists";

export function DiscoveryPanel({ onChanged }: { onChanged: () => Promise<void> }) {
  const [rows, setRows] = useState<Watchlist[]>([]);
  const [name, setName] = useState("");
  const [provider, setProvider] = useState("greenhouse");
  const [token, setToken] = useState("");
  const [keywords, setKeywords] = useState("");
  const [region, setRegion] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [run, setRun] = useState<DiscoveryRun | null>(null);
  const [syncNote, setSyncNote] = useState<string | null>(null);

  const load = useCallback(async () => {
    const lists = await fetchWatchlists();
    setRows(lists.filter((row) => row.enabled));
  }, []);

  useEffect(() => {
    void load().catch(() => setRows([]));
  }, [load]);

  const onCreate = async () => {
    setBusy(true);
    setError(null);
    try {
      await createWatchlist({
        name: name.trim() || `${provider}:${token.trim()}`,
        provider,
        board_token: token.trim(),
        keywords: keywords
          .split(",")
          .map((item) => item.trim())
          .filter(Boolean),
        region_filter: region.trim() || undefined,
      });
      setName("");
      setToken("");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save watchlist");
    } finally {
      setBusy(false);
    }
  };

  const onSync = async (id: string) => {
    setBusy(true);
    setError(null);
    try {
      const result = await syncWatchlist(id);
      setSyncNote(`Synced ${result.seen} listings, closed ${result.closed}, ranked ${result.ranked}.`);
      await load();
      await onChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Sync failed");
    } finally {
      setBusy(false);
    }
  };

  const onRun = async () => {
    setBusy(true);
    setError(null);
    try {
      const result = await runDiscovery({
        keywords: keywords
          .split(",")
          .map((item) => item.trim())
          .filter(Boolean),
        region: region.trim() || undefined,
        use_search: true,
      });
      setRun(result);
      await load();
      await onChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Discovery run failed");
    } finally {
      setBusy(false);
    }
  };

  return (
    <Card className="mb-6" data-tour="discovery-panel">
      <CardHeader>
        <CardTitle className="text-base">Discover opportunities</CardTitle>
        <p className="text-sm text-muted-foreground">
          Add public Greenhouse, Lever, or Ashby boards, then run discovery. The agent syncs those
          boards, looks for more public board links, and ranks roles against your verified evidence.
          Keywords keep a listing when they appear in the title or description. LinkedIn listings
          are not fetched.
        </p>
      </CardHeader>
      <CardContent className="space-y-4">
        {error ? <p className="text-sm text-destructive">{error}</p> : null}
        <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
          <div>
            <Label htmlFor="wl-name">Name</Label>
            <Input id="wl-name" value={name} onChange={(e) => setName(e.target.value)} className="mt-1" />
          </div>
          <div>
            <Label htmlFor="wl-provider">Provider</Label>
            <select
              id="wl-provider"
              value={provider}
              onChange={(e) => setProvider(e.target.value)}
              className="mt-1 flex h-10 w-full rounded-md border border-border bg-[hsl(var(--surface))] px-3 text-sm"
            >
              <option value="greenhouse">Greenhouse</option>
              <option value="lever">Lever</option>
              <option value="ashby">Ashby</option>
            </select>
          </div>
          <div>
            <Label htmlFor="wl-token">Board token</Label>
            <Input
              id="wl-token"
              value={token}
              onChange={(e) => setToken(e.target.value)}
              placeholder="nimbus-analytics"
              className="mt-1"
            />
          </div>
          <div>
            <Label htmlFor="wl-region">Region filter</Label>
            <Input
              id="wl-region"
              value={region}
              onChange={(e) => setRegion(e.target.value)}
              placeholder="Colombia, remote"
              className="mt-1"
            />
          </div>
        </div>
        <div>
          <Label htmlFor="wl-keywords">Keywords (comma separated)</Label>
          <Input
            id="wl-keywords"
            value={keywords}
            onChange={(e) => setKeywords(e.target.value)}
            placeholder="python, backend, platform"
            className="mt-1"
          />
        </div>
        <div className="flex flex-wrap gap-2">
          <Button type="button" disabled={busy || !token.trim()} onClick={() => void onCreate()}>
            Add watchlist
          </Button>
          <Button type="button" variant="outline" disabled={busy} onClick={() => void onRun()}>
            Run discovery agent
          </Button>
        </div>
        {rows.length ? (
          <ul className="divide-y divide-border rounded-md border border-border">
            {rows.map((row) => (
              <li key={row.id} className="flex flex-wrap items-center justify-between gap-2 px-3 py-2 text-sm">
                <span>
                  <strong>{row.name}</strong> · {row.provider}/{row.board_token}
                </span>
                <span className="flex gap-2">
                  <Button type="button" size="sm" variant="outline" disabled={busy} onClick={() => void onSync(row.id)}>
                    Sync
                  </Button>
                  <Button
                    type="button"
                    size="sm"
                    variant="ghost"
                    disabled={busy}
                    onClick={() =>
                      void deleteWatchlist(row.id)
                        .then(load)
                        .catch((err: unknown) =>
                          setError(err instanceof Error ? err.message : "Delete failed"),
                        )
                    }
                  >
                    Remove
                  </Button>
                </span>
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-sm text-muted-foreground">No watchlists yet. Add a public board token to start.</p>
        )}
        {syncNote ? <p className="text-sm text-muted-foreground">{syncNote}</p> : null}
        {run ? (
          <div className="rounded-md border border-border bg-background p-3 text-sm">
            <p className="font-medium">
              Discovery finished: {run.jobs_seen} listings, {run.boards_added} new boards, {run.ranked}{" "}
              ranked.
            </p>
            <ul className="mt-2 space-y-1 text-muted-foreground">
              {run.steps.map((step) => (
                <li key={step.name}>
                  {step.name}: {step.detail}
                </li>
              ))}
            </ul>
          </div>
        ) : null}
      </CardContent>
    </Card>
  );
}
