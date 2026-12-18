"""Inventory ingestion endpoints for authorized sources."""
from fastapi import APIRouter, Request, Response

from ..dependencies import RequestServices
from ..schemas import InventoryResponse
from ..schemas import error_responses

TAG = "Inventory Sources"
router = APIRouter(tags=[TAG])


@router.post(
    "/sources/{asset_id}/inventory", summary="Ingest data from an authorized source",
    response_model=InventoryResponse,
    responses={**error_responses(400, 401, 403, 409, 415), 201: {"model": InventoryResponse, "description": "New observation recorded"}},
)
def ingest(asset_id: int, body: dict, request: Request, response: Response, services: RequestServices):
    prefix, _, token = request.headers.get("authorization", "").partition(" ")
    result, created = services.stores.ingest(asset_id, token if prefix.lower() == "bearer" else "", body)
    request.state.result_id = result['observation']
    response.status_code = 201 if created else 200
    return result
