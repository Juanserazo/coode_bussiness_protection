"""Isolated browser integration server using real FastAPI and fixture adapters.

The identity and DNS endpoints in this module exist only in this test process.
"""
import argparse
import os
import re
import secrets
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import parse_qs, urlencode

from fastapi import HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from pydantic import BaseModel
from starlette.staticfiles import StaticFiles
from uvicorn import run


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dist", type=Path, help="Astro build with the portal enabled")
    parser.add_argument("--port", type=int, default=4401)
    options = parser.parse_args()
    dist = options.dist.resolve(strict=True)
    if not (dist / "portal/index.html").is_file():
        parser.error("Build Astro with PUBLIC_PORTAL_ENABLED=true.")
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    origin = f"http://127.0.0.1:{options.port}"
    with TemporaryDirectory(prefix="coode-test-portal-") as directory:
        os.environ["COODE_DATABASE_URL"] = f"sqlite:///{(Path(directory) / 'browser.sqlite3').as_posix()}"
        os.environ["COODE_WEB_ORIGIN"] = origin
        os.environ["COODE_PORTAL_ORIGINS"] = origin
        os.environ["COODE_PORTAL_SECRET_KEY"] = secrets.token_urlsafe(48)

        from coode_portal.api import create_app
        from coode_portal.application.domains import TxtResult
        from coode_portal.application.problems import ProblemKind, ServiceProblem
        from coode_portal.domain.accounts import ProviderIdentity
        from coode_portal.infrastructure import dns, network
        from coode_portal.infrastructure.persistence.database import Base, engine
        from coode_protection.models import VERIFIED, Finding

        class BrowserTestProvider:
            async def begin(self, flow, callback_url):
                state = secrets.token_urlsafe(24)
                flow.state["browser_test_state"] = state
                return "/__e2e/provider?" + urlencode({"state": state})

            async def complete(self, flow):
                state = flow.state.pop("browser_test_state", None)
                code = flow.query.get("code", "")
                if not state or state != flow.query.get("state") or not re.fullmatch(r"ci-[a-zA-Z0-9]+", code):
                    raise ServiceProblem(ProblemKind.UNAUTHENTICATED, "invalid_provider_identity", "Invalid test identity.")
                return ProviderIdentity(origin, code, code)

            async def logout_url(self, return_url):
                return None

            def account_url(self, issuer):
                return None

        class DnsPublication(BaseModel):
            name: str
            value: str

        app = create_app(BrowserTestProvider())
        published_txt: dict[str, str] = {}

        def verify_txt(name, proof):
            value = published_txt.get(name)
            if value is None:
                return TxtResult.MISSING
            return TxtResult.MATCH if value == proof else TxtResult.MISMATCH

        def mail(domain, controls):
            return [
                Finding(
                    control.upper(), VERIFIED, "Registro de prueba.",
                    target=f"_dmarc.{domain}" if control == "dmarc" else domain,
                )
                for control in controls
            ]

        def web(hostname, controls):
            return [
                Finding(
                    control.upper(), VERIFIED, "Respuesta de prueba.",
                    target=hostname if control == "tls" else f"https://{hostname}/",
                )
                for control in controls
            ]

        dns.verify_txt = verify_txt
        network.probe_certificate = lambda hostname: web(hostname, ("tls",))[0]
        network.probe_public_mail = mail
        network.probe_public_web = web
        Base.metadata.create_all(engine)

        @app.get("/__e2e/provider", response_class=HTMLResponse, include_in_schema=False)
        def sign_in():
            return (
                '<!doctype html><html lang="en"><title>Test identity provider</title>'
                '<form method="post"><label>Username <input name="username" required></label>'
                '<button type="submit">Sign in</button></form></html>'
            )

        @app.post("/__e2e/provider", include_in_schema=False)
        async def sign_in_result(request: Request, state: str):
            data = parse_qs((await request.body()).decode("utf-8"))
            code = data.get("username", [""])[0]
            return RedirectResponse("/api/auth/callback?" + urlencode({"state": state, "code": code}), status_code=303)

        @app.post("/__e2e/dns", include_in_schema=False)
        def publish(request: Request, body: DnsPublication):
            if (
                request.headers.get("origin") != origin
                or not re.fullmatch(r"_coode-verification\.portal-[a-f0-9]{32}\.example\.com", body.name)
                or not body.value.startswith("coode=")
            ):
                raise HTTPException(400, "Invalid test TXT publication.")
            published_txt[body.name] = body.value
            return {"published": True}

        app.mount("/", StaticFiles(directory=dist, html=True))
        try:
            run(app, host="127.0.0.1", port=options.port, access_log=False)
        finally:
            engine.dispose()


if __name__ == "__main__":
    main()
