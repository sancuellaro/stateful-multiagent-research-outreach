"""Error envelope and handlers."""

from __future__ import annotations

import json

import pytest
from fastapi.exceptions import RequestValidationError
from fastapi.testclient import TestClient
from starlette.requests import Request

from multiagent_os.api.app import create_app
from multiagent_os.core.errors import (
    error_envelope,
    unhandled_exception_handler,
    validation_exception_handler,
)
from multiagent_os.core.logging import redact_sensitive_data


def _fake_request(request_id: str = "req-12345678") -> Request:
    scope = {
        "type": "http",
        "method": "GET",
        "path": "/test",
        "headers": [],
        "query_string": b"",
        "client": None,
        "server": ("test", 80),
        "scheme": "http",
        "app": None,
    }
    request = Request(scope)
    request.state.request_id = request_id
    return request


def test_error_envelope_shape() -> None:
    body = error_envelope(
        code="NOT_FOUND",
        message="Missing",
        request_id="abcd1234",
        details={"field": "x"},
    )
    assert set(body.keys()) == {"error"}
    err = body["error"]
    assert err["code"] == "NOT_FOUND"
    assert err["message"] == "Missing"
    assert err["request_id"] == "abcd1234"
    assert err["details"] == {"field": "x"}


@pytest.mark.asyncio
async def test_unhandled_exception_hides_stack_from_client() -> None:
    request = _fake_request()
    response = await unhandled_exception_handler(request, RuntimeError("secret internal boom"))
    payload = json.loads(response.body.decode())
    assert payload["error"]["code"] == "INTERNAL_ERROR"
    assert "secret internal" not in payload["error"]["message"]
    assert "traceback" not in json.dumps(payload).lower()
    assert response.status_code == 500


def test_client_404_envelope(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SIGNUP_MODE", "invite")
    from multiagent_os.core.config import get_settings

    get_settings.cache_clear()
    client = TestClient(create_app())
    response = client.get("/nope")
    assert response.status_code == 404
    data = response.json()
    assert "error" in data
    assert data["error"]["code"] == "NOT_FOUND"
    assert data["error"]["request_id"]
    assert response.headers.get("X-Request-ID") == data["error"]["request_id"]


def test_client_401_envelope() -> None:
    client = TestClient(create_app())
    response = client.get("/auth/me")
    assert response.status_code == 401
    err = response.json()["error"]
    assert err["code"] == "UNAUTHORIZED"
    assert err["request_id"]


@pytest.mark.asyncio
async def test_validation_envelope_shape() -> None:
    request = _fake_request("validation-req1")
    exc = RequestValidationError(
        [{"type": "string_type", "loc": ("body", "email"), "msg": "Input should be a valid string"}]
    )
    response = await validation_exception_handler(request, exc)
    payload = json.loads(response.body.decode())
    err = payload["error"]
    assert err["code"] == "VALIDATION_ERROR"
    assert err["request_id"] == "validation-req1"
    assert err["details"] is not None


def test_request_id_propagation() -> None:
    client = TestClient(create_app())
    sent = "client-req-00000001"
    response = client.get("/healthz", headers={"X-Request-ID": sent})
    assert response.status_code == 200
    assert response.headers["X-Request-ID"] == sent


def test_redaction_masks_secrets() -> None:
    event = redact_sensitive_data(
        None,
        "info",
        {
            "level": "info",
            "password": "hunter2",
            "authorization": "Bearer abc.def",
            "api_key": "sk-test1234567890",
            "prompt": "do not show at info",
        },
    )
    assert event["password"] == "[REDACTED]"
    assert event["authorization"] == "[REDACTED]"
    assert event["api_key"] == "[REDACTED]"
    assert event["prompt"] == "[REDACTED]"
