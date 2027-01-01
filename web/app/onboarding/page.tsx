"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

import { PageHeader } from "@/components/page-header";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import {
  createResearchRun,
  fetchVaultSecretCount,
} from "@/lib/api/dashboard";
import { apiFetch, type EvidenceResponse } from "@/lib/api/client";
import { runStartErrorMessage } from "@/lib/api/errors";
import {
  defaultOnboarding,
  loadOnboarding,
  saveOnboarding,
  type OnboardingState,
} from "@/lib/onboarding";
import { startProductTour } from "@/lib/tour";

const IMPORT_KEY = "evidence_import_id";

export default function OnboardingPage() {
  const [state, setState] = useState<OnboardingState>(defaultOnboarding);
  const [runId, setRunId] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setState(loadOnboarding());
  }, []);

  const persist = useCallback((patch: Partial<OnboardingState>) => {
    setState((prev) => {
      const next = { ...prev, ...patch };
      saveOnboarding(next);
      return next;
    });
  }, []);

  const refreshEvidenceCount = useCallback(async () => {
    const importId = localStorage.getItem(IMPORT_KEY);
    if (!importId) {
      persist({ verifiedEvidenceCount: 0 });
      return;
    }
    const rows = await apiFetch<EvidenceResponse[]>(`/imports/${importId}/evidences`);
    const verified = rows.filter((r) => r.status === "verified").length;
    persist({ verifiedEvidenceCount: verified });
  }, [persist]);

  useEffect(() => {
    void refreshEvidenceCount();
  }, [refreshEvidenceCount, state.step]);

  const step1Ready = state.demoMode || state.keysConfigured;

  const onCheckKeys = async () => {
    setBusy(true);
    setError(null);
    try {
      const count = await fetchVaultSecretCount();
      persist({ keysConfigured: count > 0 || state.demoMode });
    } catch {
      setError("Could not reach the API. Start the stack with make up or enable demo mode.");
    } finally {
      setBusy(false);
    }
  };

  const onLaunchRun = async () => {
    if (!state.opportunityText.trim() || !state.companyName.trim()) {
      setError("Paste a job description and the company name.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const run = await createResearchRun(state.opportunityText.trim(), state.companyName.trim());
      setRunId(run.id);
      persist({ completed: true, step: 3 });
    } catch (err) {
      setError(runStartErrorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="mx-auto max-w-2xl">
      <PageHeader
        title="Onboarding"
        description="Three steps to your first research run. Progress is saved in this browser."
        actions={
          <Button type="button" variant="outline" onClick={() => startProductTour()}>
            Replay guided tour
          </Button>
        }
      />

      <ol className="mb-6 flex gap-2 text-xs font-medium">
        {[1, 2, 3].map((n) => (
          <li
            key={n}
            className={`flex-1 rounded-md border px-2 py-2 text-center ${
              state.step === n ? "border-accent bg-muted" : "border-border"
            }`}
          >
            Step {n}
          </li>
        ))}
      </ol>

      {error ? <p className="mb-4 text-sm text-destructive">{error}</p> : null}

      {state.step === 1 ? (
        <Card>
          <CardHeader>
            <CardTitle className="text-base">Model key or demo mode</CardTitle>
          </CardHeader>
          <CardContent className="space-y-4 text-sm">
            <p className="text-muted-foreground">
              Add an LLM provider key in Settings, or enable demo mode to explore the UI without live
              model calls.
            </p>
            <label className="flex items-center gap-2">
              <input
                type="checkbox"
                checked={state.demoMode}
                onChange={(e) => persist({ demoMode: e.target.checked, keysConfigured: e.target.checked })}
              />
              <span>Demo mode (mock — no provider key required)</span>
            </label>
            <div className="flex flex-wrap gap-2">
              <Button type="button" variant="outline" asChild>
                <Link href="/settings/keys">Configure API keys</Link>
              </Button>
              <Button type="button" disabled={busy} onClick={() => void onCheckKeys()}>
                Verify keys
              </Button>
              <Button
                type="button"
                disabled={!step1Ready}
                onClick={() => persist({ step: 2 })}
              >
                Continue
              </Button>
            </div>
          </CardContent>
        </Card>
      ) : null}

      {state.step === 2 ? (
        <Card>
          <CardHeader>
            <CardTitle className="text-base">Evidence vault</CardTitle>
          </CardHeader>
          <CardContent className="space-y-4 text-sm">
            <p className="text-muted-foreground">
              Import a CV or document and verify at least three evidence rows before tailoring.
            </p>
            <p>
              Verified evidences: <strong>{state.verifiedEvidenceCount}</strong> / 3
            </p>
            <div className="flex flex-wrap gap-2">
              <Button type="button" variant="outline" asChild>
                <Link href="/evidence">Open Evidence Vault</Link>
              </Button>
              <Button type="button" onClick={() => void refreshEvidenceCount()}>
                Refresh count
              </Button>
              <Button
                type="button"
                disabled={state.verifiedEvidenceCount < 3}
                onClick={() => persist({ step: 3 })}
              >
                Continue
              </Button>
            </div>
            <Button type="button" variant="ghost" onClick={() => persist({ step: 1 })}>
              Back
            </Button>
          </CardContent>
        </Card>
      ) : null}

      {state.step === 3 ? (
        <Card>
          <CardHeader>
            <CardTitle className="text-base">First opportunity</CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="space-y-2">
              <Label htmlFor="company">Company name</Label>
              <input
                id="company"
                className="flex h-10 w-full rounded-md border border-border bg-[hsl(var(--surface))] px-3 text-sm"
                value={state.companyName}
                onChange={(e) => persist({ companyName: e.target.value })}
                placeholder="Company name from the listing"
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="jd">Job description or opportunity</Label>
              <Textarea
                id="jd"
                rows={8}
                value={state.opportunityText}
                onChange={(e) => persist({ opportunityText: e.target.value })}
                placeholder="Paste the role description here…"
              />
            </div>
            <div className="flex flex-wrap gap-2">
              <Button type="button" disabled={busy} onClick={() => void onLaunchRun()}>
                Launch research run
              </Button>
              <Button type="button" variant="outline" asChild>
                <Link href="/dashboard">Go to dashboard</Link>
              </Button>
            </div>
            {runId ? (
              <p className="font-mono text-xs text-muted-foreground">Run started: {runId}</p>
            ) : null}
            <Button type="button" variant="ghost" onClick={() => persist({ step: 2 })}>
              Back
            </Button>
          </CardContent>
        </Card>
      ) : null}
    </div>
  );
}