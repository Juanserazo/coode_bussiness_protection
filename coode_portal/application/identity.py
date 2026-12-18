"""Portal sign-in, independent of the HTTP framework and identity provider."""
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Protocol

from ..domain.accounts import Actor, Company, ProviderIdentity
from .problems import ProblemKind as Kind
from .problems import ServiceProblem


@dataclass(frozen=True)
class BrowserFlow:
    query: Mapping[str, str]
    state: dict


class IdentityProvider(Protocol):
    async def begin(self, flow: BrowserFlow, callback_url: str) -> str: ...
    async def complete(self, flow: BrowserFlow) -> ProviderIdentity: ...
    async def logout_url(self, return_url: str) -> str | None: ...
    def account_url(self, issuer: str) -> str | None: ...


class Accounts(Protocol):
    def get(self, account_id: int) -> Actor | None: ...
    def resolve_identity(self, identity: ProviderIdentity) -> Actor: ...


class CompanyAccess(Protocol):
    def find_company(self, actor: Actor) -> Company | None: ...


class Authentication:
    def __init__(self, provider: IdentityProvider, accounts: Accounts, companies: CompanyAccess):
        self.provider = provider
        self.accounts = accounts
        self.companies = companies

    async def begin(self, flow: BrowserFlow, callback_url: str) -> str:
        return await self.provider.begin(flow, callback_url)

    async def complete(self, flow: BrowserFlow, requested_operations: bool) -> tuple[Actor, bool]:
        identity = await self.provider.complete(flow)
        actor = self.accounts.resolve_identity(identity)
        return actor, actor.is_staff or requested_operations

    def current_actor(self, account_id: int | None, binding: str | None) -> Actor:
        actor = self.accounts.get(account_id) if account_id is not None else None
        if actor is None or actor.session_binding != binding:
            raise ServiceProblem(Kind.UNAUTHENTICATED, "session_required", "Sign in to Seguridad 360.")
        return actor

    def describe(self, actor: Actor):
        company = self.companies.find_company(actor)
        return {
            "username": actor.username, "is_staff": actor.is_staff,
            "company": company.name if company else None,
            "role": company.role_for(actor) if company else None,
            "account_url": self.provider.account_url(actor.issuer),
        }

    async def end(self, return_url: str) -> str | None:
        return await self.provider.logout_url(return_url)
