"""FastAPI composition root for the portal."""
import os
from collections.abc import Callable
from contextlib import AbstractContextManager

from fastapi import APIRouter, Depends, FastAPI
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .application.identity import IdentityProvider
from .application.problems import ServiceProblem
from .application.services import Services
from .infrastructure.bootstrap import service_scope as default_service_scope
from .infrastructure.http.dependencies import identity as identity
from .infrastructure.http.dependencies import protect_browser_writes
from .infrastructure.http.errors import ApiProblem, handle_api_problem, handle_service_problem
from .infrastructure.http.schemas import ErrorResponse
from .infrastructure.http.tracing import API_PREFIX, protect_uvicorn_access_logs, trace_request
from .infrastructure.http.routes import auth, companies, diagnostics, domains, operations, sources, stores
from .infrastructure.oidc_provider import ISSUER as ISSUER
from .infrastructure.oidc_provider import default_identity_provider
from .infrastructure.oidc_provider import oauth as oauth
from .infrastructure.settings import WEB_ORIGIN, install_session_middleware

API_SECTIONS = (
    (auth, "Provider sign-in, sign-out, and the current account."),
    (companies, "Company registration, profile, invitations, and member access."),
    (domains, "Asset registration, DNS verification, and certificate checks."),
    (diagnostics, "Public email and website checks, with downloadable PDF reports."),
    (stores, "Store inventory, C35 evaluations, alerts, and reports."),
    (sources, "Inventory ingestion with source credentials."),
    (operations, "Companies, assets, and alerts for COODE staff."),
)

def create_app(
    identity_provider: IdentityProvider | None = None,
    *,
    service_scope: Callable[[IdentityProvider], AbstractContextManager[Services]] = default_service_scope,
) -> FastAPI:
    app = FastAPI(
        title="COODE Security 360",
        description="Portal endpoints use an identity-provider session. Inventory sources authenticate with a source key.",
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
        openapi_tags=[{"name": module.TAG, "description": description} for module, description in API_SECTIONS],
        swagger_ui_parameters={"docExpansion": "none", "filter": True},
    )
    app.state.identity_provider = default_identity_provider() if identity_provider is None else identity_provider
    app.state.web_origin = WEB_ORIGIN
    app.state.service_scope = service_scope
    app.add_exception_handler(ApiProblem, handle_api_problem)
    app.add_exception_handler(ServiceProblem, handle_service_problem)
    install_session_middleware(app)
    app.add_middleware(
        TrustedHostMiddleware,
        allowed_hosts=os.getenv("COODE_PORTAL_HOSTS", "localhost,127.0.0.1,[::1]").split(","),
    )

    protect_uvicorn_access_logs()
    app.middleware("http")(trace_request)

    router = APIRouter(
        prefix=API_PREFIX, dependencies=[Depends(protect_browser_writes)],
        responses={500: {"model": ErrorResponse, "description": "Unexpected server failure"}},
    )
    for module, _ in API_SECTIONS:
        router.include_router(module.router)
    app.include_router(router)
    return app


app = create_app()
