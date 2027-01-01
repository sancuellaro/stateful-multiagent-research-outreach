"""Load and validate golden JSONL datasets under backend/evals/datasets/."""

from __future__ import annotations

import hashlib
import json
import logging
from collections.abc import Iterable
from pathlib import Path

from multiagent_os.evals.dataset_schema import DatasetManifest, EvalCase

logger = logging.getLogger(__name__)

_DATASETS_DIR = Path(__file__).resolve().parents[3] / "evals" / "datasets"
_OUTPUT_QUALITY_FILE = "output_quality.jsonl"
_TRAJECTORY_FILE = "trajectory.jsonl"
_SECURITY_FILE = "security.jsonl"
_ALL_FILES = (_OUTPUT_QUALITY_FILE, _TRAJECTORY_FILE, _SECURITY_FILE)

_OUTPUT_SUITES = frozenset({"matching", "document_grounding", "outreach", "interview"})


def datasets_dir() -> Path:
    return _DATASETS_DIR


def _read_jsonl(path: Path) -> list[dict[str, object]]:
    lines: list[dict[str, object]] = []
    raw = path.read_text(encoding="utf-8").splitlines()
    for lineno, line in enumerate(raw, start=1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        try:
            row = json.loads(stripped)
        except json.JSONDecodeError as exc:
            msg = f"{path.name}:{lineno}: invalid JSON: {exc}"
            raise ValueError(msg) from exc
        if not isinstance(row, dict):
            msg = f"{path.name}:{lineno}: each row must be a JSON object"
            raise TypeError(msg)
        lines.append(row)
    return lines


def load_cases(path: Path | None = None) -> list[EvalCase]:
    if path is not None:
        return [EvalCase.model_validate(row) for row in _read_jsonl(path)]
    cases: list[EvalCase] = []
    for name in _ALL_FILES:
        cases.extend(load_cases(datasets_dir() / name))
    return cases


def compute_dataset_sha256(files: Iterable[str] | None = None) -> str:
    names = list(files) if files is not None else list(_ALL_FILES)
    digest = hashlib.sha256()
    for name in sorted(names):
        path = datasets_dir() / name
        digest.update(name.encode())
        digest.update(path.read_bytes())
    return digest.hexdigest()


def load_manifest() -> DatasetManifest:
    manifest_path = datasets_dir() / "MANIFEST.json"
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    return DatasetManifest.model_validate(data)


def validate_dataset_counts(cases: list[EvalCase]) -> dict[str, int]:
    by_file_suite: dict[str, int] = {}
    output_quality = [c for c in cases if c.suite in _OUTPUT_SUITES]
    trajectory = [c for c in cases if c.suite == "trajectory"]
    security = [c for c in cases if c.suite == "security"]
    by_file_suite["output_quality"] = len(output_quality)
    by_file_suite["trajectory"] = len(trajectory)
    by_file_suite["security"] = len(security)
    by_file_suite["matching"] = sum(1 for c in output_quality if c.suite == "matching")
    by_file_suite["document_grounding"] = sum(
        1 for c in output_quality if c.suite == "document_grounding"
    )
    by_file_suite["outreach"] = sum(1 for c in output_quality if c.suite == "outreach")
    by_file_suite["interview"] = sum(1 for c in output_quality if c.suite == "interview")
    manifest = load_manifest()
    if len(output_quality) != manifest.output_quality_total:
        msg = (
            f"expected {manifest.output_quality_total} output-quality cases, "
            f"got {len(output_quality)}"
        )
        raise ValueError(msg)
    if len(trajectory) < manifest.trajectory_min:
        msg = f"expected at least {manifest.trajectory_min} trajectory cases"
        raise ValueError(msg)
    if len(security) < manifest.security_min:
        msg = f"expected at least {manifest.security_min} security cases"
        raise ValueError(msg)
    if by_file_suite["matching"] != 8:
        raise ValueError("matching suite requires exactly 8 cases")
    if by_file_suite["document_grounding"] != 10:
        raise ValueError("document_grounding suite requires exactly 10 cases")
    if by_file_suite["outreach"] != 7:
        raise ValueError("outreach suite requires exactly 7 cases")
    if by_file_suite["interview"] != 5:
        raise ValueError("interview suite requires exactly 5 cases")
    human_empty = sum(1 for c in output_quality if c.human_label is None or c.human_label == "")
    if human_empty < 10:
        msg = "at least 10 output-quality cases must leave human_label empty"
        raise ValueError(msg)
    return by_file_suite


def maybe_upload_to_langfuse(cases: list[EvalCase]) -> None:
    """Optional sync to Langfuse datasets when configured; JSONL in repo stays canonical."""
    from multiagent_os.observability.client import ensure_langfuse_client, langfuse_enabled

    if not langfuse_enabled():
        return
    client = ensure_langfuse_client()
    if client is None:
        return
    create_ds = getattr(client, "create_dataset", None)
    if not callable(create_ds):
        logger.info("langfuse client has no create_dataset; skip upload")
        return
    by_suite: dict[str, list[EvalCase]] = {}
    for case in cases:
        by_suite.setdefault(case.suite, []).append(case)
    for suite, rows in by_suite.items():
        try:
            create_ds(name=f"golden-{suite}", description="Repo JSONL source of truth mirror")
        except (OSError, RuntimeError, TypeError, ValueError) as exc:
            logger.debug("langfuse dataset %s skipped: %s", suite, exc)
            continue
        create_item = getattr(client, "create_dataset_item", None)
        if not callable(create_item):
            continue
        for row in rows:
            try:
                create_item(
                    dataset_name=f"golden-{suite}",
                    input=row.input,
                    expected_output=row.expected.model_dump(mode="json"),
                    metadata={"id": row.id, "lang": row.lang, "tags": row.tags},
                )
            except (OSError, RuntimeError, TypeError, ValueError):
                continue
