"""Inventory ingestion endpoints for authorized sources."""
from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Request, Response

from ..dependencies import RequestServices
from ..schemas import InventoryResponse, WooCommerceReceipt, WooCommerceVersions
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


class WooCommerceInput(WooCommerceVersions):
    event_id: UUID
    observed_at: datetime


@router.post(
    "/sources/{asset_id}/woocommerce-inventory", summary="Ingest authorized WooCommerce versions",
    response_model=WooCommerceReceipt,
    responses={**error_responses(400, 401, 415, 422), 201: {"model": WooCommerceReceipt}},
)
def ingest_woocommerce(
    asset_id: int, body: WooCommerceInput, request: Request, response: Response, services: RequestServices,
):
    prefix, _, token = request.headers.get("authorization", "").partition(" ")
    observation, created = services.stores.ingest_woocommerce(
        asset_id, token if prefix.lower() == "bearer" else "", str(body.event_id), body.observed_at,
        body.model_dump(exclude={"event_id", "observed_at"}),
    )
    request.state.result_id = observation
    response.status_code = 201 if created else 200
    return {"observation": observation}
