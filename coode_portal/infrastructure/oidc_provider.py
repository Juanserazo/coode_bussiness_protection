"""Generic OpenID Connect adapter, configured for Keycloak by default."""
import os
from types import SimpleNamespace
from urllib.parse import urlencode

import httpx
from authlib.integrations.base_client import OAuthError
from authlib.integrations.starlette_client import OAuth

from ..application.identity import BrowserFlow
from ..application.problems import ProblemKind as Kind
from ..application.problems import ServiceProblem
from ..domain.accounts import ProviderIdentity

ISSUER = os.getenv("COODE_OIDC_ISSUER", "http://localhost:8080/realms/coode").rstrip("/")
CLIENT_ID = os.getenv("COODE_OIDC_CLIENT_ID", "coode-portal")
CLIENT_SECRET = os.getenv("COODE_OIDC_CLIENT_SECRET") or None
ACCOUNT_URL = os.getenv("COODE_OIDC_ACCOUNT_URL", f"{ISSUER}/account/" if "/realms/" in ISSUER else "")

oauth = OAuth()
oauth.register(
    # Keep the existing state namespace during the migration.
    name="keycloak",
    client_id=CLIENT_ID,
    client_secret=CLIENT_SECRET,
    server_metadata_url=f"{ISSUER}/.well-known/openid-configuration",
    client_kwargs={
        "scope": "openid profile email",
        "code_challenge_method": "S256",
        "token_endpoint_auth_method": os.getenv(
            "COODE_OIDC_TOKEN_AUTH_METHOD", "client_secret_basic" if CLIENT_SECRET else "none",
        ),
    },
)


def authlib_context(flow: BrowserFlow):
    return SimpleNamespace(query_params=flow.query, session=flow.state, scope={"method": "GET"})


class OpenIdConnectProvider:
    def __init__(self, client, *, issuer: str, client_id: str, account_url: str = ""):
        self.client = client
        self.issuer = issuer
        self.client_id = client_id
        self.profile_url = account_url

    async def begin(self, flow: BrowserFlow, callback_url: str) -> str:
        try:
            response = await self.client.authorize_redirect(authlib_context(flow), callback_url)
        except (OAuthError, httpx.HTTPError) as error:
            raise ServiceProblem(Kind.BAD_GATEWAY, "keycloak_unreachable", "Could not connect to the identity provider.") from error
        return response.headers["location"]

    async def complete(self, flow: BrowserFlow) -> ProviderIdentity:
        try:
            token = await self.client.authorize_access_token(authlib_context(flow))
        except (OAuthError, httpx.HTTPError) as error:
            raise ServiceProblem(Kind.UNAUTHENTICATED, "keycloak_login_failed", "The identity provider did not complete sign-in.") from error
        claims = token.get("userinfo") or {}
        subject = claims.get("sub")
        if claims.get("iss") != self.issuer or not isinstance(subject, str) or not subject or len(subject) > 255:
            raise ServiceProblem(
                Kind.UNAUTHENTICATED, "invalid_provider_identity", "The identity provider returned an invalid identity.",
            )
        username = str(claims.get("preferred_username") or subject)[:150]
        return ProviderIdentity(self.issuer, subject, username)

    async def logout_url(self, return_url: str) -> str | None:
        try:
            metadata = await self.client.load_server_metadata()
        except (OAuthError, httpx.HTTPError):
            return None
        endpoint = metadata.get("end_session_endpoint")
        if endpoint:
            return f"{endpoint}?{urlencode({'client_id': self.client_id, 'post_logout_redirect_uri': return_url})}"
        return None

    def account_url(self, issuer: str) -> str | None:
        if issuer != self.issuer:
            return None
        return self.profile_url or None


def default_identity_provider():
    return OpenIdConnectProvider(
        oauth.keycloak, issuer=ISSUER, client_id=CLIENT_ID, account_url=ACCOUNT_URL,
    )
