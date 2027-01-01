#!/usr/bin/env python
"""Fresh-stack smoke: seed is external; this logs in, checks the queue, runs HITL."""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

import httpx
from dotenv import load_dotenv

_REPO_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(_REPO_ROOT / ".env", override=True)

API = os.environ.get("SMOKE_API_URL", "http://127.0.0.1:8000")
ORIGIN = os.environ.get("APP_ORIGIN", "http://localhost:3000")
EMAIL = os.environ["SEED_ADMIN_EMAIL"]
PASSWORD = os.environ["SEED_ADMIN_PASSWORD"]


def _csrf(client: httpx.Client) -> str:
    values = [cookie.value for cookie in client.cookies.jar if cookie.name == "csrf_token"]
    if not values:
        raise SystemExit("csrf cookie missing after login")
    return values[-1]


def main() -> None:
    with httpx.Client(base_url=API, timeout=30.0, follow_redirects=True) as client:
        client.cookies.set("csrf_token", "bootstrap-csrf")
        login = client.post(
            "/auth/login",
            json={"email": EMAIL, "password": PASSWORD},
            headers={"Origin": ORIGIN, "X-CSRF-Token": "bootstrap-csrf"},
        )
        if login.status_code != 200:
            raise SystemExit(f"login failed: {login.status_code}")
        token = _csrf(client)
        queue = client.get("/approvals/queue")
        if queue.status_code != 200:
            raise SystemExit(f"approvals queue failed: {queue.status_code}")
        created = client.post(
            "/runs",
            json={
                "graph_name": "research_pipeline",
                "input": {
                    "company_name": "Nimbus Analytics",
                    "job_description_text": (
                        "Platform engineer for Nimbus Analytics. "
                        "Must know Python, SQL, and reporting pipelines."
                    ),
                    "user_urls": ["https://example.com/"],
                },
            },
            headers={"Origin": ORIGIN, "X-CSRF-Token": token},
        )
        if created.status_code != 200:
            raise SystemExit(f"create run failed: {created.status_code} {created.text}")
        run_id = created.json()["id"]
        status = ""
        for _ in range(60):
            row = client.get(f"/runs/{run_id}")
            row.raise_for_status()
            status = row.json()["status"]
            if status in {"waiting_approval", "failed", "completed"}:
                break
            time.sleep(1)
        if status != "waiting_approval":
            raise SystemExit(f"run did not reach HITL interrupt, status={status}")
        items = client.get("/approvals/queue")
        items.raise_for_status()
        pending = [item for item in items.json() if item.get("run_id") == run_id]
        if not pending:
            raise SystemExit("approval queue missing the waiting run")
        detail = client.get(f"/approvals/queue/{pending[0]['queue_id']}")
        detail.raise_for_status()
        body = detail.json()
        decision = client.post(
            f"/runs/{run_id}/approvals/{body['approval_id']}/decision",
            json={
                "action": "approve",
                "content_sha256": body["content_sha256"],
                "artifact_version": body["artifact_version"],
                "decision_idempotency_key": f"smoke-{run_id}",
            },
            headers={"Origin": ORIGIN, "X-CSRF-Token": _csrf(client)},
        )
        if decision.status_code != 200:
            raise SystemExit(f"approval failed: {decision.status_code} {decision.text}")
        for _ in range(60):
            row = client.get(f"/runs/{run_id}")
            row.raise_for_status()
            status = row.json()["status"]
            if status in {"completed", "failed"}:
                break
            time.sleep(1)
        if status != "completed":
            raise SystemExit(f"run did not resume to completed, status={status}")
        print("smoke ok: login, approvals queue, HITL interrupt, approve, resume")


if __name__ == "__main__":
    try:
        main()
    except KeyError as exc:
        print(f"missing env {exc}", file=sys.stderr)
        raise SystemExit(1) from exc
