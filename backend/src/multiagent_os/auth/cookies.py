"""HttpOnly auth cookie helpers."""

from __future__ import annotations

from typing import Literal

from fastapi import Response

from multiagent_os.auth.csrf import CSRF_COOKIE_NAME, new_csrf_token
from multiagent_os.core.config import get_settings

ACCESS_COOKIE = "access_token"
REFRESH_COOKIE = "refresh_token"


def set_auth_cookies(
    response: Response,
    *,
    access_token: str,
    refresh_token: str,
    csrf_token: str | None = None,
) -> str:
    secure = get_settings().auth_cookie_secure
    same_site: Literal["lax"] = "lax"
    response.set_cookie(
        ACCESS_COOKIE,
        access_token,
        httponly=True,
        secure=secure,
        samesite=same_site,
        path="/",
    )
    response.set_cookie(
        REFRESH_COOKIE,
        refresh_token,
        httponly=True,
        secure=secure,
        samesite=same_site,
        path="/",
    )
    token = csrf_token or new_csrf_token()
    response.set_cookie(
        CSRF_COOKIE_NAME,
        token,
        httponly=False,
        secure=secure,
        samesite=same_site,
        path="/",
    )
    return token


def clear_auth_cookies(response: Response) -> None:
    response.delete_cookie(ACCESS_COOKIE, path="/")
    response.delete_cookie(REFRESH_COOKIE, path="/")
    response.delete_cookie(CSRF_COOKIE_NAME, path="/", httponly=False)
