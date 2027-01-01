import { apiFetch } from "@/lib/api/client";
import type { OpportunitySummary } from "@/lib/api/opportunities";

export type Watchlist = {
  id: string;
  name: string;
  provider: string;
  board_token: string;
  keywords: string[];
  remote_only: boolean;
  region_filter: string | null;
  lever_region: string;
  enabled: boolean;
  last_refresh_at: string | null;
};

export type DiscoveryRun = {
  keywords: string[];
  watchlists_synced: number;
  jobs_seen: number;
  boards_added: number;
  pages_fetched: number;
  ranked: number;
  search_used: boolean;
  steps: { name: string; detail: string }[];
  top_opportunities: OpportunitySummary[];
};

export async function fetchWatchlists(): Promise<Watchlist[]> {
  return apiFetch<Watchlist[]>("/watchlists");
}

export async function createWatchlist(body: {
  name: string;
  provider: string;
  board_token: string;
  keywords?: string[];
  remote_only?: boolean;
  region_filter?: string;
  lever_region?: string;
}): Promise<Watchlist> {
  return apiFetch<Watchlist>("/watchlists", { method: "POST", json: body });
}

export async function deleteWatchlist(id: string): Promise<void> {
  await apiFetch(`/watchlists/${id}`, { method: "DELETE" });
}

export async function syncWatchlist(
  id: string,
): Promise<{ seen: number; closed: number; ranked: number }> {
  return apiFetch(`/watchlists/${id}/sync`, { method: "POST" });
}

export async function runDiscovery(body: {
  keywords?: string[];
  region?: string;
  remote_only?: boolean;
  use_search?: boolean;
}): Promise<DiscoveryRun> {
  return apiFetch<DiscoveryRun>("/discovery/run", { method: "POST", json: body });
}
