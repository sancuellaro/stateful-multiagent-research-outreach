# Golden eval datasets

Canonical **JSONL** files define what “good” means for output quality, trajectories, and security. All personas, employers, and metrics are fictional.

| File | Cases |
|------|-------|
| `output_quality.jsonl` | 30 (8 matching, 10 CV grounding, 7 outreach, 5 interview) |
| `trajectory.jsonl` | 8+ tool/HITL/run_event assertions |
| `security.jsonl` | 6+ injection, SSRF, tenant, and no-send cases |

- **Schema:** `multiagent_os.evals.dataset_schema`
- **Validator:** `pytest tests/unit/test_eval_datasets.py` (hash in `MANIFEST.json`)
- **Regenerate after edits:** `python evals/datasets/_generate.py` from `backend/`
- **Langfuse:** optional mirror via `maybe_upload_to_langfuse()` when `LANGFUSE_*` is set; JSONL here remains source of truth.
- **Runner:** `multiagent_os.evals.runner` scores golden JSONL fixtures. `make eval` also runs `tests/unit/test_graph_evals.py`, which executes the real graph, claim verifier, and SSRF guardrail with `LLM_PROVIDER=mock`. Live model evals are `make eval-live` only.

No `human_label` values are published. Replay grades deterministic assertions and recorded traces. Graph-execution cases in `tests/unit/test_graph_evals.py` run the real `research_pipeline` with the mock LLM provider. `make eval-live` is a separate retrieval check and is not part of CI.