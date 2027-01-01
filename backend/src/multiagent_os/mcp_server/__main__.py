"""MCP server: stateless streamable HTTP on the internal network only."""

from __future__ import annotations

import asyncio
import json
import logging
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread

from multiagent_os.core.config import get_settings
from multiagent_os.mcp_server.app import create_mcp_server
from multiagent_os.mcp_server.health import build_mcp_health_payload

logger = logging.getLogger(__name__)


class _HealthHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        if self.path not in {"/healthz", "/health", "/health/mcp"}:
            self.send_response(404)
            self.end_headers()
            return
        if self.path == "/health/mcp":
            mcp = create_mcp_server()
            payload = asyncio.run(build_mcp_health_payload(mcp))
            body = json.dumps(payload).encode("utf-8")
        else:
            body = b'{"status":"ok"}'
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: object) -> None:
        return


def _serve_health(host: str, port: int) -> None:
    server = HTTPServer((host, port), _HealthHandler)
    logger.info("mcp health listening on %s:%s", host, port)
    server.serve_forever()


async def _run_mcp() -> None:
    settings = get_settings()
    mcp = create_mcp_server()
    health_thread = Thread(
        target=_serve_health,
        args=(settings.mcp_http_host, settings.mcp_health_port),
        daemon=True,
    )
    health_thread.start()
    await mcp.run_http_async(
        host=settings.mcp_http_host,
        port=settings.mcp_http_port,
        transport="streamable-http",
        stateless_http=True,
        show_banner=True,
    )


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    asyncio.run(_run_mcp())


if __name__ == "__main__":
    main()
