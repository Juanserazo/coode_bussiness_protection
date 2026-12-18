"""Authorized web domain lifecycle and execution of the certificate control."""
import secrets
from collections.abc import Callable
from datetime import datetime
from enum import StrEnum
from typing import Protocol

from ..domain.accounts import Actor
from ..domain.domains import CONTROLS, DomainAsset, InvalidHostname, normalize_hostname
from .certificate_review import CertificateReview
from .companies import require_company, require_owner
from .identity import CompanyAccess
from .problems import ProblemKind as Kind
from .problems import ServiceProblem


class TxtResult(StrEnum):
    MATCH = "match"
    MISSING = "missing"
    UNAVAILABLE = "unavailable"
    MISMATCH = "mismatch"


class TxtVerifier(Protocol):
    def __call__(self, record_name: str, value: str) -> TxtResult: ...


class DomainRepository(Protocol):
    def list_domains(self, company_id: int, *, include_proof: bool) -> list[dict]: ...
    def get(self, company_id: int, asset_id: int) -> DomainAsset | None: ...
    def get_by_hostname(self, company_id: int, hostname: str) -> DomainAsset | None: ...
    def view(self, company_id: int, asset_id: int, *, include_proof: bool = False) -> dict: ...
    def add(self, company_id: int, hostname: str, proof: str) -> int | None: ...
    def retire(self, company_id: int, asset_id: int, now: datetime) -> bool: ...
    def renew(self, company_id: int, asset_id: int, proof: str, now: datetime) -> bool: ...
    def end_read(self) -> None: ...
    def verify(self, company_id: int, asset: DomainAsset, now: datetime) -> bool: ...
    def save_selection(
        self, company_id: int, asset: DomainAsset, actor_id: int,
        controls: list[str], mode: str, result: CertificateReview | None,
    ) -> dict | None: ...
    def pdf(self, actor: Actor, selection_id: int) -> bytes | None: ...


def checked_hostname(value: str) -> str:
    try:
        return normalize_hostname(value)
    except InvalidHostname as error:
        raise ServiceProblem(Kind.INVALID, error.code, str(error)) from error


class Domains:
    def __init__(
        self, repo: DomainRepository, companies: CompanyAccess, verify_txt: TxtVerifier,
        review_certificate: Callable[[str], CertificateReview], clock: Callable[[], datetime],
    ):
        self.repo = repo
        self.companies = companies
        self.verify_txt = verify_txt
        self.review_certificate = review_certificate
        self.now = clock

    def list_for(self, actor: Actor):
        company = require_company(self.companies, actor)
        return self.repo.list_domains(company.id, include_proof=company.owner_id == actor.id)

    def add(self, actor: Actor, hostname: str, authorized: bool):
        company = require_owner(self.companies, actor)
        if not authorized:
            raise ServiceProblem(Kind.INVALID, "domain_authorization_required", "Confirm that you are authorized to register this domain.")
        name = checked_hostname(hostname)
        asset_id = self.repo.add(company.id, name, self.new_proof())
        if asset_id is None:
            existing = self.repo.get_by_hostname(company.id, name)
            if existing and existing.revoked_at is not None:
                raise ServiceProblem(Kind.CONFLICT, "domain_retired", "The domain is retired. Renew its authorization to restore it.")
            raise ServiceProblem(Kind.CONFLICT, "domain_already_registered", "The domain is already registered to your company.")
        return self.repo.view(company.id, asset_id, include_proof=True)

    def retire(self, actor: Actor, asset_id: int):
        company = require_owner(self.companies, actor)
        if not self.repo.retire(company.id, asset_id, self.now()):
            raise ServiceProblem(Kind.NOT_FOUND, "authorized_asset_not_found", "Authorized asset not found.")
        return self.repo.view(company.id, asset_id)

    def renew(self, actor: Actor, asset_id: int, authorized: bool):
        company = require_owner(self.companies, actor)
        if not authorized:
            raise ServiceProblem(Kind.INVALID, "domain_renewal_required", "Confirm that you are authorized to review the domain again.")
        if not self.repo.renew(company.id, asset_id, self.new_proof(), self.now()):
            raise ServiceProblem(Kind.NOT_FOUND, "retired_domain_not_found", "Retired domain not found.")
        return self.repo.view(company.id, asset_id, include_proof=True)

    def verify(self, actor: Actor, asset_id: int):
        company, asset = self.active_asset(actor, asset_id)
        if asset.verified_at is None:
            self.repo.end_read()
            outcome = self.verify_txt(asset.challenge_name, asset.proof)
            if outcome == TxtResult.MISSING:
                raise ServiceProblem(Kind.CONFLICT, "dns_txt_missing", "The TXT record was not found. Check that it was published.")
            if outcome == TxtResult.UNAVAILABLE:
                raise ServiceProblem(Kind.UNAVAILABLE, "dns_query_incomplete", "The DNS query could not be completed. Try again.")
            if outcome == TxtResult.MISMATCH:
                raise ServiceProblem(Kind.CONFLICT, "dns_txt_mismatch", "The TXT record does not contain the expected verification value.")
            if not self.repo.verify(company.id, asset, self.now()):
                raise ServiceProblem(Kind.CONFLICT, "domain_authorization_changed", "Authorization changed. Open the domain again.")
        return self.repo.view(company.id, asset_id)

    def confirm(self, actor: Actor, asset_id: int, controls: list[str], mode: str):
        company, asset = self.active_asset(actor, asset_id)
        if asset.verified_at is None:
            raise ServiceProblem(Kind.CONFLICT, "domain_verification_required", "Verify the domain before confirming the scope.")
        selected = set(controls)
        if len(selected) != len(controls) or selected.difference(CONTROLS):
            raise ServiceProblem(Kind.INVALID, "unique_catalog_controls_required", "Select unique controls from the catalog.")
        review = None
        if mode == "once" and "C04" in selected:
            self.repo.end_read()
            review = self.review_certificate(asset.hostname)
        current = self.repo.save_selection(
            company.id, asset, actor.id, [control for control in CONTROLS if control in selected], mode, review,
        )
        if current is None:
            raise ServiceProblem(Kind.CONFLICT, "domain_reverification_required", "Authorization changed. Verify the domain again.")
        return current

    def pdf(self, actor: Actor, selection_id: int):
        content = self.repo.pdf(actor, selection_id)
        if content is None:
            raise ServiceProblem(Kind.NOT_FOUND, "report_not_found", "Report not found.")
        return content

    def active_asset(self, actor: Actor, asset_id: int):
        company = require_owner(self.companies, actor)
        asset = self.repo.get(company.id, asset_id)
        if asset is None or asset.revoked_at is not None:
            raise ServiceProblem(Kind.NOT_FOUND, "authorized_asset_not_found", "Authorized asset not found.")
        return company, asset

    @staticmethod
    def new_proof():
        return f"coode={secrets.token_urlsafe(24)}"
