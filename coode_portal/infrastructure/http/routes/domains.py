"""Authorized web domain endpoints."""
from typing import Literal

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, Field

from ....domain.domains import CONTROLS
from ..dependencies import RequestServices, User
from ..presentation import domain_response
from ..schemas import DomainResponse
from ..schemas import error_responses

TAG = "Verified Domains"
router = APIRouter(tags=[TAG])


class WebAssetInput(BaseModel):
    hostname: str = Field(min_length=1, max_length=254)
    authorized: bool = False


class RenewAuthorization(BaseModel):
    authorized: bool


class SelectionInput(BaseModel):
    controls: list[str] = Field(min_length=1, max_length=len(CONTROLS))
    mode: Literal["once", "watch"]


@router.get("/web-assets", summary="List company domains", response_model=list[DomainResponse], responses=error_responses(401, 403))
def list_web_assets(user: User, services: RequestServices):
    return [domain_response(asset) for asset in services.domains.list_for(user)]


@router.post("/web-assets", status_code=201, summary="Register a domain and generate its TXT challenge", response_model=DomainResponse, responses=error_responses(401, 403, 409, 415, 422))
def register_web_asset(body: WebAssetInput, request: Request, user: User, services: RequestServices):
    result = services.domains.add(user, body.hostname, body.authorized)
    request.state.result_id = result["id"]
    return domain_response(result)


@router.post("/web-assets/{asset_id}/verify", summary="Verify the DNS TXT record", response_model=DomainResponse, responses=error_responses(401, 403, 404, 409, 415, 503))
def verify_web_asset(asset_id: int, user: User, services: RequestServices):
    return domain_response(services.domains.verify(user, asset_id))


@router.post("/web-assets/{asset_id}/revoke", summary="Retire a domain", response_model=DomainResponse, responses=error_responses(401, 403, 404, 415))
def revoke_web_asset(asset_id: int, user: User, services: RequestServices):
    return domain_response(services.domains.retire(user, asset_id))


@router.post("/web-assets/{asset_id}/reauthorize", summary="Renew a domain's authorization", response_model=DomainResponse, responses=error_responses(401, 403, 404, 415, 422))
def reauthorize_web_asset(asset_id: int, body: RenewAuthorization, user: User, services: RequestServices):
    return domain_response(services.domains.renew(user, asset_id, body.authorized))


@router.post("/web-assets/{asset_id}/selection", status_code=201, summary="Confirm the domain's selected checks", response_model=DomainResponse, responses=error_responses(401, 403, 404, 409, 415, 422))
def select_web_controls(asset_id: int, body: SelectionInput, request: Request, user: User, services: RequestServices):
    result = services.domains.confirm(user, asset_id, body.controls, body.mode)
    certificate = result["selection"]["certificate_result"]
    request.state.check_count = int(certificate is not None)
    if certificate is not None:
        request.state.result_id = certificate["selection_id"]
        request.state.checks_to_review = int(certificate["status"] != "verificado")
    return domain_response(result)


@router.get(
    "/web-reports/{selection_id}", summary="Get the certificate PDF", response_class=Response,
    responses={**error_responses(401, 404), 200: {"content": {"application/pdf": {}}}},
)
def web_report(selection_id: int, user: User, services: RequestServices):
    return Response(
        services.domains.pdf(user, selection_id), media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="coode-c04-{selection_id}.pdf"'},
    )
