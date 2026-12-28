"""Store inventory endpoints and reports."""
from fastapi import APIRouter, Response
from pydantic import BaseModel, Field

from ..dependencies import RequestServices, User
from ..presentation import store_response
from ..schemas import RevokedResponse, StoreConnection, StoreDetail, StoreSummary, UpdatedResponse
from ..schemas import error_responses

TAG = "Stores and Inventory"
router = APIRouter(tags=[TAG])


class AssetInput(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    scenario: str = Field(default="", max_length=12)
    authorized: bool = False


@router.get("/assets", summary="List connected stores", response_model=list[StoreSummary], responses=error_responses(401, 403))
def list_owned_assets(user: User, services: RequestServices):
    return [store_response(asset) for asset in services.stores.list_for(user)]


@router.post("/assets", status_code=201, summary="Connect a store's inventory", response_model=StoreConnection, responses=error_responses(401, 403, 415, 422))
def connect(body: AssetInput, user: User, services: RequestServices):
    asset_id, token = services.stores.connect(user, body.name, body.scenario, body.authorized)
    return {"id": asset_id, "token": token, "ingest_url": f"/api/sources/{asset_id}/inventory"}


@router.get("/assets/{asset_id}", summary="Get a store, its diagnostics, and alerts", response_model=StoreDetail, responses=error_responses(401, 404))
def asset_detail(asset_id: int, user: User, services: RequestServices):
    return store_response(services.stores.detail(user, asset_id))


@router.post("/assets/{asset_id}/demo-update", summary="Simulate a store remediation", response_model=UpdatedResponse, responses=error_responses(401, 403, 404, 415))
def update_demo_source(asset_id: int, user: User, services: RequestServices):
    services.stores.simulate(user, asset_id)
    return {"updated": True}


@router.post("/assets/{asset_id}/revoke", summary="Revoke a store's inventory source", response_model=RevokedResponse, responses=error_responses(401, 403, 404, 415))
def revoke(asset_id: int, user: User, services: RequestServices):
    services.stores.revoke(user, asset_id)
    return {"revoked": True}


@router.get(
    "/reports/{observation_id}", summary="Get the store review PDF", response_class=Response,
    responses={**error_responses(401, 404), 200: {"content": {"application/pdf": {}}}},
)
def report(observation_id: int, user: User, services: RequestServices):
    return Response(
        services.stores.pdf(user, observation_id), media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="coode-c35-{observation_id}.pdf"'},
    )


@router.get(
    "/woocommerce-reports/{observation_id}", summary="Download a WooCommerce trial report", response_class=Response,
    responses={**error_responses(401, 404), 200: {"content": {"application/pdf": {}}}},
)
def woocommerce_report(observation_id: int, user: User, services: RequestServices):
    return Response(
        services.stores.woocommerce_pdf(user, observation_id), media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="coode-tienda-{observation_id}.pdf"'},
    )
