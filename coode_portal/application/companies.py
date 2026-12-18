"""Company profile and membership use cases."""
import secrets
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Protocol

from ..domain.accounts import Actor, Company
from ..domain.tokens import source_digest
from .identity import CompanyAccess
from .problems import ProblemKind as Kind
from .problems import ServiceProblem


class CompanyRepository(CompanyAccess, Protocol):
    def lock(self, actor: Actor) -> None: ...
    def legacy_username_exists(self, username: str) -> bool: ...
    def create(self, owner_id: int, name: str) -> bool: ...
    def rename(self, company_id: int, name: str) -> None: ...
    def team(self, company_id: int, now: datetime) -> dict: ...
    def invite(self, company_id: int, digest: str, expires_at: datetime) -> None: ...
    def cancel_invite(self, company_id: int, invite_id: int, now: datetime) -> bool: ...
    def redeem(self, actor_id: int, digest: str, now: datetime) -> bool: ...
    def remove_member(self, company_id: int, member_id: int) -> bool: ...


def require_company(repo: CompanyAccess, actor: Actor) -> Company:
    company = repo.find_company(actor)
    if company is None:
        raise ServiceProblem(Kind.FORBIDDEN, "company_membership_required", "Register your company or accept an invitation.")
    return company


def require_owner(repo: CompanyAccess, actor: Actor) -> Company:
    company = repo.find_company(actor)
    if company is None or company.owner_id != actor.id:
        raise ServiceProblem(Kind.FORBIDDEN, "company_owner_required", "Only the company owner can make this change.")
    return company


def normalized_name(value: str) -> str:
    name = value.strip()
    if not name:
        raise ServiceProblem(Kind.INVALID, "company_name_required", "Enter the company name.")
    return name


class Companies:
    def __init__(self, repository: CompanyRepository, clock: Callable[[], datetime]):
        self.repo = repository
        self.now = clock

    def register(self, actor: Actor, name: str):
        if actor.is_staff:
            raise ServiceProblem(Kind.FORBIDDEN, "customer_account_to_register_required", "Use a customer account to register a company.")
        self.repo.lock(actor)
        if self.repo.find_company(actor):
            raise ServiceProblem(Kind.CONFLICT, "company_already_linked", "Your account is already linked to a company.")
        if self.repo.legacy_username_exists(actor.username):
            raise ServiceProblem(
                Kind.CONFLICT, "legacy_account_link_required",
                "A legacy account uses this username. Ask COODE to link the identity.",
            )
        if not self.repo.create(actor.id, normalized_name(name)):
            raise ServiceProblem(Kind.CONFLICT, "company_already_registered", "The company is already registered.")

    def rename(self, actor: Actor, name: str):
        self.repo.rename(require_owner(self.repo, actor).id, normalized_name(name))

    def team(self, actor: Actor):
        return self.repo.team(require_owner(self.repo, actor).id, self.now())

    def invite(self, actor: Actor):
        company = require_owner(self.repo, actor)
        code = secrets.token_urlsafe(32)
        expires_at = self.now() + timedelta(hours=48)
        self.repo.invite(company.id, source_digest(code), expires_at)
        return {"code": code, "expires_at": expires_at}

    def cancel_invite(self, actor: Actor, invite_id: int):
        company = require_owner(self.repo, actor)
        if not self.repo.cancel_invite(company.id, invite_id, self.now()):
            raise ServiceProblem(Kind.NOT_FOUND, "pending_invitation_not_found", "Pending invitation not found.")

    def join(self, actor: Actor, code: str):
        if actor.is_staff:
            raise ServiceProblem(Kind.FORBIDDEN, "customer_account_to_join_required", "Use a customer account to join a company.")
        self.repo.lock(actor)
        if self.repo.find_company(actor):
            raise ServiceProblem(Kind.CONFLICT, "company_membership_exists", "Your account already belongs to a company.")
        if not self.repo.redeem(actor.id, source_digest(code.strip()), self.now()):
            raise ServiceProblem(Kind.NOT_FOUND, "invitation_unavailable", "The invitation is unavailable or expired.")

    def remove_member(self, actor: Actor, member_id: int):
        if not self.repo.remove_member(require_owner(self.repo, actor).id, member_id):
            raise ServiceProblem(Kind.NOT_FOUND, "member_not_found", "Member not found.")
