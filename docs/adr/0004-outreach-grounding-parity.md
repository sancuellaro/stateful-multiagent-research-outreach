# ADR 0004: Outreach grounding uses the shared claim check

## Status

Accepted

## Context

The CV verifier already runs a deterministic layer-1 check against the verified evidence catalog. Outreach `ground_check` called `lint_draft` without that catalog. A claim whose evidence id was outside the verified id list was dropped. If another claim remained, the draft could still be saved. The eval grader did pass the catalog, so the offline suite and the production path were not the same check.

## Decision

- Move the deterministic claim-text check to `claims/deterministic.py`. The CV verifier and outreach lint both call that module.
- `ground_check` loads the verified catalog for the workspace from the authenticated run context. Tests may inject a catalog on the run context.
- A cited claim with no catalog, an unknown evidence id, or a layer-1 mismatch blocks the draft. The lint errors name the reason.
- A human edit of an outreach draft runs the same lint with the verified catalog loaded for that workspace.
- Golden outreach cases include one unsupported number and one evidence id outside the verified catalog. Both must block.

## Alternatives considered

- **Keep dropping unsupported evidence ids.** The draft could survive with the bad claim removed, and the saved text could still contain the unsupported sentence.
- **Call the CV verifier module directly from outreach.** That reuses the check, but the claim-text rules would still live inside the CV package. The shared module is the single implementation.
- **Run the optional LLM judge on outreach claims.** The default graph does not inject that judge. The required gate stays deterministic.

## Tradeoffs

- Layer 1 still does not prove every sentence is true. It blocks missing evidence and the structural mismatches the CV verifier already checks.
- `verify_outreach_claim_sentence` remains unused by the production outreach path. The production path calls the shared layer-1 function through `lint_draft`.
- Unit tests that run the outreach graph inject a catalog. A live run loads verified rows for the run workspace only.
