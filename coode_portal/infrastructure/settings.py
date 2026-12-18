"""Portal settings independent of the identity adapter."""
import os
import secrets

from starlette.middleware.sessions import SessionMiddleware

WEB_ORIGIN = os.getenv("COODE_WEB_ORIGIN", "http://localhost:4321").rstrip("/")
SECURE_COOKIE = WEB_ORIGIN.startswith("https://")
SESSION_SECRET = os.getenv("COODE_PORTAL_SECRET_KEY")
if SECURE_COOKIE and not SESSION_SECRET:
    raise RuntimeError("Set COODE_PORTAL_SECRET_KEY before using a public HTTPS origin.")


def install_session_middleware(app):
    app.add_middleware(
        SessionMiddleware,
        secret_key=SESSION_SECRET or secrets.token_urlsafe(48),
        session_cookie="coode_oidc",
        max_age=8 * 60 * 60,
        same_site="lax",
        https_only=SECURE_COOKIE,
        path="/api",
    )
