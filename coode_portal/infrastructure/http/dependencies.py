"""FastAPI dependencies for the browser adapter and request service scope."""
import os
from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, Request

from ...application.services import Services
from ...domain.accounts import Actor
from ..settings import WEB_ORIGIN
from .errors import ApiProblem

FRONTEND_ORIGINS = {WEB_ORIGIN} | {
    origin.strip() for origin in os.getenv(
        "COODE_PORTAL_ORIGINS", "http://localhost:4321,http://127.0.0.1:4321",
    ).split(",") if origin.strip()
}


def protect_browser_writes(request: Request):
    if request.method in {"GET", "HEAD"}:
        return
    origin = request.headers.get("origin")
    if origin and origin not in FRONTEND_ORIGINS:
        raise ApiProblem(403, "origin_not_allowed", "Request origin is not allowed.")
    if request.headers.get("content-type", "").split(";")[0] != "application/json":
        raise ApiProblem(415, "json_content_type_required", "Use Content-Type: application/json.")


def services(request: Request) -> Iterator[Services]:
    with request.app.state.service_scope(request.app.state.identity_provider) as scope:
        yield scope


RequestServices = Annotated[Services, Depends(services)]


def identity(request: Request, services: RequestServices) -> Actor:
    actor = services.auth.current_actor(
        request.session.get("account_id"), request.session.get("identity_binding"),
    )
    request.state.actor_id = actor.id
    return actor


User = Annotated[Actor, Depends(identity)]
