"""One-time diagnostic endpoints."""
from typing import Literal

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, Field

from ..dependencies import RequestServices, User
from ..presentation import diagnostic_response
from ..schemas import DiagnosticResponse
from ..schemas import error_responses

TAG = "On-Demand Diagnostics"
router = APIRouter(tags=[TAG])


class PublicDiagnosticInput(BaseModel):
    domain: str = Field(min_length=1, max_length=254)
    web_host: str = Field(default="", max_length=254)
    controls: list[Literal["mx", "spf", "dmarc", "tls", "https"]] = Field(min_length=1, max_length=5)


@router.get("/public-diagnostics", summary="List saved diagnostics", response_model=list[DiagnosticResponse], responses=error_responses(401, 403))
def public_diagnostics(user: User, services: RequestServices):
    return [diagnostic_response(item) for item in services.diagnostics.list_for(user)]


@router.post("/public-diagnostics", status_code=201, summary="Run an on-demand diagnostic", response_model=DiagnosticResponse, responses=error_responses(401, 403, 415, 422))
def run_public_diagnostic(body: PublicDiagnosticInput, request: Request, user: User, services: RequestServices):
    result = services.diagnostics.run(user, body.domain, body.web_host, body.controls)
    request.state.result_id = result["id"]
    request.state.check_count = len(result["hallazgos"])
    request.state.checks_to_review = sum(item["estado"] != "verificado" for item in result["hallazgos"])
    return diagnostic_response(result)


@router.get(
    "/public-diagnostics/{diagnostic_id}/pdf", summary="Get the diagnostic PDF", response_class=Response,
    responses={**error_responses(401, 404), 200: {"content": {"application/pdf": {}}}},
)
def public_diagnostic_pdf(diagnostic_id: int, user: User, services: RequestServices):
    return Response(
        services.diagnostics.pdf(user, diagnostic_id), media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="coode-diagnostico-{diagnostic_id}.pdf"'},
    )
