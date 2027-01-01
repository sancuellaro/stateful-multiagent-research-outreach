"use client";

import { useMemo, useState } from "react";

type Claim = { text: string; evidence_id?: string; company_source_url?: string };

type Segment = { text: string; claim?: Claim };

function buildSegments(body: string, claims: Claim[]): Segment[] {
  if (!body || !claims.length) {
    return [{ text: body }];
  }
  const sorted = [...claims].sort((a, b) => b.text.length - a.text.length);
  const segments: Segment[] = [];
  let i = 0;
  while (i < body.length) {
    let matched: { claim: Claim; index: number } | null = null;
    for (const claim of sorted) {
      const idx = body.indexOf(claim.text, i);
      if (idx === i) {
        matched = { claim, index: idx };
        break;
      }
      if (idx >= 0 && (matched === null || idx < matched.index)) {
        matched = { claim, index: idx };
      }
    }
    if (!matched || matched.index < i) {
      segments.push({ text: body.slice(i) });
      break;
    }
    if (matched.index > i) {
      segments.push({ text: body.slice(i, matched.index) });
    }
    segments.push({ text: matched.claim.text, claim: matched.claim });
    i = matched.index + matched.claim.text.length;
  }
  return segments.length ? segments : [{ text: body }];
}

export function ClaimHighlightedText({ body, claims }: { body: string; claims: Claim[] }) {
  const segments = useMemo(() => buildSegments(body, claims), [body, claims]);
  const [openId, setOpenId] = useState<string | null>(null);

  return (
    <p className="whitespace-pre-wrap text-sm leading-relaxed">
      {segments.map((seg, idx) => {
        if (!seg.claim) {
          return <span key={idx}>{seg.text}</span>;
        }
        const id = seg.claim.evidence_id || seg.claim.company_source_url || seg.claim.text;
        return (
          <span key={idx} className="relative inline">
            <button
              type="button"
              className="mx-0.5 border-b-2 border-dashed border-foreground bg-muted/60 px-0.5 underline decoration-wavy decoration-muted-foreground underline-offset-2"
              aria-describedby={openId === id ? `claim-pop-${id}` : undefined}
              onClick={() => setOpenId(openId === id ? null : id)}
            >
              {seg.text}
              <span className="sr-only"> (sourced claim, press for evidence)</span>
            </button>
            {openId === id ? (
              <span
                id={`claim-pop-${id}`}
                role="tooltip"
                className="absolute left-0 top-full z-10 mt-1 w-64 rounded-md border border-border bg-card p-2 text-xs shadow-sm"
              >
                {seg.claim.evidence_id ? (
                  <span>
                    Evidence id: <span className="font-mono">{seg.claim.evidence_id}</span>
                  </span>
                ) : (
                  <a
                    href={seg.claim.company_source_url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="text-accent underline"
                  >
                    Company source
                  </a>
                )}
              </span>
            ) : null}
          </span>
        );
      })}
    </p>
  );
}