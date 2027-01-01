"use client";

import { useCallback, useEffect, useMemo, useState } from "react";

import { ApiErrorDisplay } from "@/components/api-error";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import {
  apiFetch,
  apiUpload,
  type DocumentImportResponse,
  type EvidenceResponse,
  type EvidenceReviewBody,
} from "@/lib/api/client";

const IMPORT_KEY = "evidence_import_id";

type StatusFilter = "all" | "draft" | "accepted" | "verified" | "discarded" | "archived";

export default function EvidencePage() {
  const [importId, setImportId] = useState("");
  const [importRow, setImportRow] = useState<DocumentImportResponse | null>(null);
  const [evidences, setEvidences] = useState<EvidenceResponse[]>([]);
  const [statusFilter, setStatusFilter] = useState<StatusFilter>("all");
  const [loading, setLoading] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [editing, setEditing] = useState<EvidenceResponse | null>(null);
  const [verifyTarget, setVerifyTarget] = useState<EvidenceResponse | null>(null);

  useEffect(() => {
    const saved = localStorage.getItem(IMPORT_KEY);
    if (saved) {
      setImportId(saved);
    }
  }, []);

  const loadImport = useCallback(async (id: string) => {
    const row = await apiFetch<DocumentImportResponse>(`/imports/${id}`);
    setImportRow(row);
    return row;
  }, []);

  const loadEvidences = useCallback(async (id: string) => {
    const rows = await apiFetch<EvidenceResponse[]>(`/imports/${id}/evidences`);
    setEvidences(rows);
    return rows;
  }, []);

  const refresh = useCallback(
    async (id: string) => {
      setLoading(true);
      setError(null);
      try {
        const row = await loadImport(id);
        if (row.status === "completed" || row.status === "failed") {
          await loadEvidences(id);
        } else {
          setEvidences([]);
        }
      } catch (err) {
        setError(err);
      } finally {
        setLoading(false);
      }
    },
    [loadEvidences, loadImport],
  );

  useEffect(() => {
    if (importId) {
      localStorage.setItem(IMPORT_KEY, importId);
      void refresh(importId);
      return;
    }
    setLoading(true);
    void apiFetch<EvidenceResponse[]>("/evidences")
      .then((rows) => setEvidences(rows))
      .catch((err: unknown) => setError(err))
      .finally(() => setLoading(false));
  }, [importId, refresh]);

  useEffect(() => {
    if (!importId || !importRow) {
      return;
    }
    if (importRow.status !== "processing" && importRow.status !== "queued") {
      return;
    }
    const timer = window.setInterval(() => {
      void refresh(importId);
    }, 2500);
    return () => window.clearInterval(timer);
  }, [importId, importRow, refresh]);

  const filtered = useMemo(() => {
    if (statusFilter === "all") {
      return evidences;
    }
    return evidences.filter((row) => row.status === statusFilter);
  }, [evidences, statusFilter]);

  async function onUpload(file: File | null) {
    if (!file) {
      return;
    }
    setUploading(true);
    setError(null);
    try {
      const form = new FormData();
      form.append("file", file);
      const row = await apiUpload<DocumentImportResponse>("/imports", form);
      setImportId(row.id);
      setImportRow(row);
    } catch (err) {
      setError(err);
    } finally {
      setUploading(false);
    }
  }

  async function submitReview(id: string, body: EvidenceReviewBody) {
    setLoading(true);
    setError(null);
    try {
      await apiFetch<EvidenceResponse>(`/evidences/${id}/review`, { method: "POST", json: body });
      if (importId) {
        await loadEvidences(importId);
      }
      setEditing(null);
      setVerifyTarget(null);
    } catch (err) {
      setError(err);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="space-y-6">
      <div data-tour="page-evidence">
        <h1 className="text-2xl font-semibold">Evidence</h1>
        <p className="text-sm text-[hsl(var(--muted-foreground))]">
          Step 1: upload a CV or portfolio PDF, then verify the claims that are true. Drafts can only
          use verified evidence.
        </p>
      </div>

      {error ? <ApiErrorDisplay error={error} /> : null}

      <Card>
        <CardHeader>
          <CardTitle className="text-base">Import</CardTitle>
        </CardHeader>
        <CardContent className="space-y-3">
          <div className="space-y-1">
            <Label htmlFor="import-file">Upload document</Label>
            <Input
              id="import-file"
              type="file"
              accept=".pdf,application/pdf"
              disabled={uploading}
              onChange={(e) => void onUpload(e.target.files?.[0] ?? null)}
            />
          </div>
          <div className="flex flex-wrap items-end gap-2">
            <div className="min-w-[240px] flex-1 space-y-1">
              <Label htmlFor="import-id">Import ID</Label>
              <Input
                id="import-id"
                value={importId}
                placeholder="Paste an import UUID"
                onChange={(e) => setImportId(e.target.value.trim())}
              />
            </div>
            <Button type="button" variant="outline" disabled={!importId || loading} onClick={() => void refresh(importId)}>
              Refresh
            </Button>
          </div>
          {importRow ? (
            <p className="text-sm text-[hsl(var(--muted-foreground))]">
              <span className="font-medium text-foreground">{importRow.filename}</span> — status{" "}
              <Badge variant="secondary">{importRow.status}</Badge>
              {importRow.error_message ? (
                <span className="mt-1 block text-[hsl(var(--destructive))]">{importRow.error_message}</span>
              ) : null}
            </p>
          ) : importId && loading ? (
            <p className="text-sm text-[hsl(var(--muted-foreground))]">Loading import…</p>
          ) : !importId ? (
            <p className="text-sm text-[hsl(var(--muted-foreground))]">
              Showing every evidence row in this workspace. Upload a file to extract more.
            </p>
          ) : null}
        </CardContent>
      </Card>

      <Card>
        <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-2">
          <CardTitle className="text-base">Evidences</CardTitle>
          <div className="flex flex-wrap gap-2 text-sm">
            {(["all", "draft", "accepted", "verified", "discarded", "archived"] as const).map((value) => (
              <Button
                key={value}
                type="button"
                size="sm"
                variant={statusFilter === value ? "default" : "outline"}
                onClick={() => setStatusFilter(value)}
              >
                {value}
              </Button>
            ))}
          </div>
        </CardHeader>
        <CardContent className="space-y-4">
          {loading && evidences.length === 0 ? (
            <p className="text-sm text-[hsl(var(--muted-foreground))]">Loading…</p>
          ) : null}
          {!loading && importRow?.status === "completed" && filtered.length === 0 ? (
            <p className="text-sm text-[hsl(var(--muted-foreground))]">No evidences match this filter.</p>
          ) : null}
          {!loading && filtered.length === 0 ? (
            <p className="text-sm text-[hsl(var(--muted-foreground))]">No evidences match this filter.</p>
          ) : null}
          {filtered.map((row) => (
            <div key={row.id} className="rounded-md border border-[hsl(var(--border))] p-4">
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div>
                  <p className="font-medium">{row.title}</p>
                  <p className="text-sm text-[hsl(var(--muted-foreground))]">{row.organization}</p>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  {row.status === "draft" ? <Badge variant="outline">Draft</Badge> : null}
                  <Badge variant="secondary">{row.status}</Badge>
                </div>
              </div>
              {row.summary ? <p className="mt-2 text-sm">{row.summary}</p> : null}
              {row.source_quote && row.source_quote !== row.summary ? (
                <p className="mt-2 text-xs text-[hsl(var(--muted-foreground))]">“{row.source_quote}”</p>
              ) : null}
              <div className="mt-3 flex flex-wrap gap-2">
                <Button type="button" size="sm" variant="outline" onClick={() => setEditing(row)}>
                  Edit
                </Button>
                <Button
                  type="button"
                  size="sm"
                  disabled={row.status === "verified"}
                  onClick={() => setVerifyTarget(row)}
                >
                  Verify
                </Button>
              </div>
            </div>
          ))}
        </CardContent>
      </Card>

      {editing ? (
        <EditEvidenceDialog
          row={editing}
          loading={loading}
          onClose={() => setEditing(null)}
          onSave={(body) => void submitReview(editing.id, body)}
        />
      ) : null}

      {verifyTarget ? (
        <ConfirmVerifyDialog
          row={verifyTarget}
          loading={loading}
          onClose={() => setVerifyTarget(null)}
          onConfirm={() => void submitReview(verifyTarget.id, { action: "verify" })}
        />
      ) : null}
    </div>
  );
}

function EditEvidenceDialog({
  row,
  loading,
  onClose,
  onSave,
}: {
  row: EvidenceResponse;
  loading: boolean;
  onClose: () => void;
  onSave: (body: EvidenceReviewBody) => void;
}) {
  const [title, setTitle] = useState(row.title);
  const [organization, setOrganization] = useState(row.organization);
  const [summary, setSummary] = useState(row.summary ?? "");
  const [sourceQuote, setSourceQuote] = useState(row.source_quote ?? "");

  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-base">Edit evidence</CardTitle>
      </CardHeader>
      <CardContent className="space-y-3">
        <div className="space-y-1">
          <Label htmlFor="ev-title">Title</Label>
          <Input id="ev-title" value={title} onChange={(e) => setTitle(e.target.value)} />
        </div>
        <div className="space-y-1">
          <Label htmlFor="ev-org">Organization</Label>
          <Input id="ev-org" value={organization} onChange={(e) => setOrganization(e.target.value)} />
        </div>
        <div className="space-y-1">
          <Label htmlFor="ev-summary">Summary</Label>
          <Textarea id="ev-summary" value={summary} onChange={(e) => setSummary(e.target.value)} rows={3} />
        </div>
        <div className="space-y-1">
          <Label htmlFor="ev-quote">Source quote</Label>
          <Textarea id="ev-quote" value={sourceQuote} onChange={(e) => setSourceQuote(e.target.value)} rows={2} />
        </div>
        <div className="flex gap-2">
          <Button type="button" variant="outline" onClick={onClose}>
            Cancel
          </Button>
          <Button
            type="button"
            disabled={loading}
            onClick={() =>
              onSave({
                action: "edit",
                title,
                organization,
                summary: summary || null,
                source_quote: sourceQuote || null,
              })
            }
          >
            Save changes
          </Button>
        </div>
      </CardContent>
    </Card>
  );
}

function ConfirmVerifyDialog({
  row,
  loading,
  onClose,
  onConfirm,
}: {
  row: EvidenceResponse;
  loading: boolean;
  onClose: () => void;
  onConfirm: () => void;
}) {
  return (
    <Card className="border-[hsl(var(--primary))]">
      <CardHeader>
        <CardTitle className="text-base">Verify evidence?</CardTitle>
      </CardHeader>
      <CardContent className="space-y-3">
        <p className="text-sm">
          Mark <span className="font-medium">{row.title}</span> at {row.organization} as verified. This affects
          downstream matching.
        </p>
        <div className="flex gap-2">
          <Button type="button" variant="outline" onClick={onClose}>
            Cancel
          </Button>
          <Button type="button" disabled={loading} onClick={onConfirm}>
            Confirm verify
          </Button>
        </div>
      </CardContent>
    </Card>
  );
}