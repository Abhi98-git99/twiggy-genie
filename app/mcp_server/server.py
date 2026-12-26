"""The MCP server: Streamable HTTP, stateless, one bearer token per user."""

from mcp.server import MCPServer
from mcp.server.auth.provider import AccessToken, TokenVerifier
from mcp.server.auth.settings import AuthSettings
from mcp.server.transport_security import TransportSecuritySettings

from app.config import settings


class TwiggyTokenVerifier(TokenVerifier):
    async def verify_token(self, token: str) -> AccessToken | None:
        return None  # no tokens are issued yet


mcp = MCPServer(
    "twiggy",
    token_verifier=TwiggyTokenVerifier(),
    auth=AuthSettings(
        issuer_url=settings.public_origin,
        resource_server_url=f"{settings.public_origin}/mcp",
        validate_token_resource=False,  # our tokens are opaque and only valid here
    ),
)


@mcp.tool()
def ping() -> str:
    """Check that the server is reachable."""
    return "pong"


def build_mcp_app():
    return mcp.streamable_http_app(
        stateless_http=True,
        json_response=True,
        transport_security=TransportSecuritySettings(
            enable_dns_rebinding_protection=True,
            allowed_hosts=settings.allowed_hosts,
            allowed_origins=[settings.public_origin],
        ),
    )
