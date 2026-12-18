"""Browser redirects and portal sessions."""
from fastapi import APIRouter, Request
from fastapi.responses import RedirectResponse

from ....application.identity import BrowserFlow
from ..dependencies import RequestServices, User
from ..schemas import SessionResponse, SignOutResponse
from ..schemas import error_responses

TAG = "Authentication and Sessions"
router = APIRouter(tags=[TAG])


@router.get("/auth/login", response_class=RedirectResponse, status_code=302, summary="Sign in with the identity provider", responses=error_responses(502))
async def login(request: Request, services: RequestServices):
    request.session.clear()
    request.session["operations"] = request.query_params.get("area") == "operations"
    flow = BrowserFlow(request.query_params, request.session)
    url = await services.auth.begin(flow, f"{request.app.state.web_origin}/api/auth/callback")
    return RedirectResponse(url, status_code=302)


@router.get("/auth/callback", response_class=RedirectResponse, status_code=303, summary="Complete sign-in", responses=error_responses(401))
async def callback(request: Request, services: RequestServices):
    flow = BrowserFlow(request.query_params, request.session)
    actor, operations = await services.auth.complete(flow, bool(request.session.get("operations")))
    request.session.clear()
    request.session.update(account_id=actor.id, identity_binding=actor.session_binding)
    request.state.actor_id = actor.id
    area = "operacion" if operations else "portal"
    return RedirectResponse(f"{request.app.state.web_origin}/{area}/", status_code=303)


@router.get("/session", summary="Get the current session", response_model=SessionResponse, responses=error_responses(401))
def current_session(user: User, services: RequestServices):
    return services.auth.describe(user)


@router.post("/logout", summary="Sign out", response_model=SignOutResponse, responses=error_responses(403, 415))
async def logout(request: Request, services: RequestServices):
    request.state.actor_id = request.session.get("account_id")
    request.session.clear()
    url = await services.auth.end(f"{request.app.state.web_origin}/portal/")
    return {"signed_out": True, "logout_url": url}
