"""Builds the Streamable HTTP MCP ASGI app mounted at exactly ``/mcp``."""
from __future__ import annotations

from mcp.server.mcpserver import MCPServer
from mcp.server.transport_security import TransportSecuritySettings
from starlette.types import ASGIApp

from app.mcp_server.auth import MCPAuthGate
from app.mcp_server.tools import build_server

mcp_server: MCPServer = build_server()


def build_mcp_asgi() -> ASGIApp:
    inner = mcp_server.streamable_http_app(
        streamable_http_path="/",
        # Stateless: every request is authenticated and handled independently; no server-side session
        # can be hijacked with a stolen Mcp-Session-Id. Works behind load balancers / multiple replicas.
        stateless_http=True,
        json_response=True,
        # Host/Origin checks are done in MCPAuthGate against the configured allow-list.
        transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
    )
    return MCPAuthGate(inner)
