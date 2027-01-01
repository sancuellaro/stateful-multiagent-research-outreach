"use client";

import { useCallback, useEffect, useState } from "react";

import { ApiErrorDisplay } from "@/components/api-error";
import { HighlightSnippet } from "@/components/highlight-snippet";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import {
  apiFetch,
  apiUpload,
  type KnowledgeDocResponse,
  type KnowledgeSearchBody,
  type KnowledgeSearchResponse,
} from "@/lib/api/client";

type TrackedDoc = KnowledgeDocResponse;

export default function KnowledgePage() {
  const [title, setTitle] = useState("");
  const [body, setBody] = useState("");
  const [docs, setDocs] = useState<TrackedDoc[]>([]);
  const [query, setQuery] = useState("");
  const [hits, setHits] = useState<KnowledgeSearchResponse["hits"]>([]);
  const [loading, setLoading] = useState(false);
  const [searching, setSearching] = useState(false);
  const [error, setError] = useState<unknown>(null);

  const refreshDoc = useCallback(async (docId: string) => {
    const row = await apiFetch<KnowledgeDocResponse>(`/knowledge/docs/${docId}`);
    setDocs((prev) => {
      const next = prev.filter((d) => d.id !== docId);
      return [row, ...next];
    });
    return row;
  }, []);

  useEffect(() => {
    void apiFetch<KnowledgeDocResponse[]>("/knowledge/docs")
      .then((rows) => setDocs(rows))
      .catch((err: unknown) => setError(err));
  }, []);

  useEffect(() => {
    const pending = docs.filter((d) => d.ingestion_status === "pending" || d.ingestion_status === "processing");
    if (pending.length === 0) {
      return;
    }
    const timer = window.setInterval(() => {
      for (const doc of pending) {
        void refreshDoc(doc.id);
      }
    }, 2500);
    return () => window.clearInterval(timer);
  }, [docs, refreshDoc]);

  async function createTextDoc(event: React.FormEvent) {
    event.preventDefault();
    setLoading(true);
    setError(null);
    try {
      const row = await apiFetch<KnowledgeDocResponse>("/knowledge/docs", {
        method: "POST",
        json: { title, body, format: "markdown" },
      });
      setDocs((prev) => [row, ...prev]);
      setBody("");
    } catch (err) {
      setError(err);
    } finally {
      setLoading(false);
    }
  }

  async function uploadPdf(file: File | null) {
    if (!file || !title.trim()) {
      setError("Title and PDF file are required.");
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const form = new FormData();
      form.append("title", title.trim());
      form.append("file", file);
      const row = await apiUpload<KnowledgeDocResponse>("/knowledge/docs/upload", form);
      setDocs((prev) => [row, ...prev]);
    } catch (err) {
      setError(err);
    } finally {
      setLoading(false);
    }
  }

  async function runSearch(event: React.FormEvent) {
    event.preventDefault();
    if (!query.trim()) {
      return;
    }
    setSearching(true);
    setError(null);
    try {
      const payload: KnowledgeSearchBody = { query: query.trim(), k: 10 };
      const result = await apiFetch<KnowledgeSearchResponse>("/knowledge/search", {
        method: "POST",
        json: payload,
      });
      setHits(result.hits);
    } catch (err) {
      setError(err);
    } finally {
      setSearching(false);
    }
  }

  return (
    <div className="space-y-6">
      <div data-tour="page-knowledge">
        <h1 className="text-2xl font-semibold">Knowledge</h1>
        <p className="text-sm text-[hsl(var(--muted-foreground))]">
          Step 2: upload or paste source notes, wait for ingestion, then search them during research.
        </p>
      </div>

      {error ? <ApiErrorDisplay error={error} /> : null}

      <Card>
        <CardHeader>
          <CardTitle className="text-base">Add document</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="space-y-1">
            <Label htmlFor="k-title">Title</Label>
            <Input id="k-title" value={title} onChange={(e) => setTitle(e.target.value)} required />
          </div>
          <form className="space-y-2" onSubmit={createTextDoc}>
            <Label htmlFor="k-body">Markdown body</Label>
            <Textarea id="k-body" value={body} onChange={(e) => setBody(e.target.value)} rows={5} required />
            <Button type="submit" disabled={loading || !title.trim() || !body.trim()}>
              {loading ? "Saving…" : "Create text document"}
            </Button>
          </form>
          <div className="space-y-1 border-t border-[hsl(var(--border))] pt-4">
            <Label htmlFor="k-pdf">Or upload PDF</Label>
            <Input
              id="k-pdf"
              type="file"
              accept=".pdf,application/pdf"
              disabled={loading}
              onChange={(e) => void uploadPdf(e.target.files?.[0] ?? null)}
            />
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="text-base">Ingestion jobs</CardTitle>
        </CardHeader>
        <CardContent className="space-y-3">
          {docs.length === 0 ? (
            <p className="text-sm text-[hsl(var(--muted-foreground))]">No documents yet.</p>
          ) : (
            docs.map((doc) => (
              <div
                key={doc.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-[hsl(var(--border))] px-3 py-2 text-sm"
              >
                <div>
                  <p className="font-medium">{doc.title}</p>
                  <p className="text-xs text-[hsl(var(--muted-foreground))]">{doc.source_type.replaceAll("_", " ")}</p>
                </div>
                <Badge variant="secondary">{doc.ingestion_status}</Badge>
              </div>
            ))
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="text-base">Hybrid search</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <form className="flex flex-wrap gap-2" onSubmit={runSearch}>
            <Input
              className="min-w-[240px] flex-1"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search your knowledge base"
            />
            <Button type="submit" disabled={searching || !query.trim()}>
              {searching ? "Searching…" : "Search"}
            </Button>
          </form>
          {searching && hits.length === 0 ? (
            <p className="text-sm text-[hsl(var(--muted-foreground))]">Searching…</p>
          ) : null}
          {!searching && hits.length === 0 ? (
            <p className="text-sm text-[hsl(var(--muted-foreground))]">No results yet.</p>
          ) : null}
          <ul className="space-y-3">
            {hits.map((hit) => (
              <li key={hit.chunk_id} className="rounded-md border border-[hsl(var(--border))] p-3 text-sm">
                <p className="text-xs text-[hsl(var(--muted-foreground))]">
                  doc {hit.doc_id}
                  {hit.evidence_id ? ` · evidence ${hit.evidence_id}` : null}
                  {hit.rrf_score != null ? ` · score ${hit.rrf_score.toFixed(3)}` : null}
                </p>
                <p className="mt-1">
                  <HighlightSnippet text={hit.snippet} query={query} />
                </p>
              </li>
            ))}
          </ul>
        </CardContent>
      </Card>
    </div>
  );
}