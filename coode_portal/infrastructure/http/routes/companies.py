"""Company profile and membership endpoints."""
from fastapi import APIRouter
from pydantic import BaseModel, Field

from ..dependencies import RequestServices, User
from ..schemas import InvitationResponse, RevokedResponse, SessionResponse, TeamResponse
from ..schemas import error_responses

TAG = "Companies and Access"
router = APIRouter(tags=[TAG])


class CompanyName(BaseModel):
    company_name: str = Field(min_length=1, max_length=120)


class InviteCode(BaseModel):
    code: str = Field(min_length=1, max_length=128)


@router.post("/register", status_code=201, summary="Register a company", response_model=SessionResponse, responses=error_responses(401, 403, 409, 415, 422))
def register(body: CompanyName, user: User, services: RequestServices):
    services.companies.register(user, body.company_name)
    return services.auth.describe(user)


@router.post("/company/name", summary="Rename the company", response_model=SessionResponse, responses=error_responses(401, 403, 415, 422))
def rename_company(body: CompanyName, user: User, services: RequestServices):
    services.companies.rename(user, body.company_name)
    return services.auth.describe(user)


@router.get("/team", summary="List members and invitations", response_model=TeamResponse, responses=error_responses(401, 403))
def team(user: User, services: RequestServices):
    return services.companies.team(user)


@router.post("/team/invitations", status_code=201, summary="Create an invitation", response_model=InvitationResponse, responses=error_responses(401, 403, 415))
def invite(user: User, services: RequestServices):
    return services.companies.invite(user)


@router.post("/team/invitations/{invite_id}/revoke", summary="Cancel an invitation", response_model=RevokedResponse, responses=error_responses(401, 403, 404, 415))
def cancel_invite(invite_id: int, user: User, services: RequestServices):
    services.companies.cancel_invite(user, invite_id)
    return {"revoked": True}


@router.post("/team/join", summary="Accept an invitation", response_model=SessionResponse, responses=error_responses(401, 403, 404, 409, 415, 422))
def join(body: InviteCode, user: User, services: RequestServices):
    services.companies.join(user, body.code)
    return services.auth.describe(user)


@router.post("/team/members/{member_id}/revoke", summary="Revoke a member's access", response_model=RevokedResponse, responses=error_responses(401, 403, 404, 415))
def revoke_member(member_id: int, user: User, services: RequestServices):
    services.companies.remove_member(user, member_id)
    return {"revoked": True}
