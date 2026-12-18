"""Internal operations overview endpoint."""
from fastapi import APIRouter

from ..dependencies import RequestServices, User
from ..presentation import domain_response, store_response
from ..schemas import OperationsResponse
from ..schemas import error_responses

TAG = "Internal Operations"
router = APIRouter(tags=[TAG])


@router.get("/operations", summary="Get the COODE operations overview", response_model=OperationsResponse, responses=error_responses(401, 403))
def operations(user: User, services: RequestServices):
    overview = services.operations.overview(user)
    return {
        **overview,
        "assets": [store_response(asset) for asset in overview["assets"]],
        "web_assets": [domain_response(asset) for asset in overview["web_assets"]],
    }
