"""Store, inventory ingestion, and internal operations use cases."""
import secrets
from collections.abc import Callable
from datetime import datetime
from typing import Protocol
from uuid import uuid4

from ..domain.accounts import Actor
from ..domain.inventory import COMPONENT, DEMO_VERSIONS, InvalidReading, InventoryConflict, Snapshot, parse_snapshot
from ..domain.tokens import source_digest
from .identity import CompanyAccess
from .problems import ProblemKind as Kind
from .problems import ServiceProblem


class StoreRepository(Protocol):
    def list(self, actor: Actor) -> list[dict]: ...
    def detail(self, actor: Actor, asset_id: int) -> dict | None: ...
    def create(self, company_id: int, name: str, scenario: str, digest: str | None, initial: Snapshot | None) -> int: ...
    def simulate(self, actor: Actor, asset_id: int, snapshot: Snapshot) -> bool: ...
    def revoke(self, actor: Actor, asset_id: int, now: datetime) -> bool: ...
    def pdf(self, actor: Actor, observation_id: int) -> bytes | None: ...
    def woocommerce_pdf(self, actor: Actor, observation_id: int) -> bytes | None: ...
    def authorized_source(self, asset_id: int, digest: str) -> bool: ...
    def ingest(self, asset_id: int, digest: str, snapshot: Snapshot) -> tuple[int, str, bool] | None: ...
    def ingest_woocommerce(
        self, asset_id: int, digest: str, event_id: str, observed_at: datetime, data: dict,
    ) -> tuple[int, bool] | None: ...


class OperationsRepository(Protocol):
    def overview(self) -> dict: ...


class Stores:
    def __init__(self, repo: StoreRepository, companies: CompanyAccess, clock: Callable[[], datetime]):
        self.repo = repo
        self.companies = companies
        self.now = clock

    def list_for(self, actor: Actor):
        if actor.is_staff:
            raise ServiceProblem(Kind.FORBIDDEN, "use_operations_console", "Use the operations console to view stores.")
        return self.repo.list(actor)

    def connect(self, actor: Actor, name: str, scenario: str, authorized: bool):
        company = self.companies.find_company(actor)
        if company is None or company.owner_id != actor.id:
            raise ServiceProblem(Kind.FORBIDDEN, "store_authorization_required", "The company must authorize the connection.")
        name = name.strip()
        if not authorized or not name or (scenario and scenario not in DEMO_VERSIONS):
            raise ServiceProblem(
                Kind.INVALID, "invalid_store_connection", "Enter the store name, a valid source, and authorization.",
            )
        token = None if scenario else secrets.token_urlsafe(32)
        initial = Snapshot(uuid4(), self.now(), DEMO_VERSIONS[scenario]) if scenario else None
        asset_id = self.repo.create(company.id, name, scenario, source_digest(token) if token else None, initial)
        return asset_id, token

    def detail(self, actor: Actor, asset_id: int):
        detail = self.repo.detail(actor, asset_id)
        if detail is None:
            raise ServiceProblem(Kind.NOT_FOUND, "store_not_found", "Store not found.")
        return detail

    def simulate(self, actor: Actor, asset_id: int):
        if not self.repo.simulate(actor, asset_id, Snapshot(uuid4(), self.now(), "2.0.0")):
            raise ServiceProblem(Kind.NOT_FOUND, "demo_source_unavailable", "The demo source is unavailable.")

    def revoke(self, actor: Actor, asset_id: int):
        if not self.repo.revoke(actor, asset_id, self.now()):
            raise ServiceProblem(Kind.NOT_FOUND, "store_not_found", "Store not found.")

    def pdf(self, actor: Actor, observation_id: int):
        content = self.repo.pdf(actor, observation_id)
        if content is None:
            raise ServiceProblem(Kind.NOT_FOUND, "report_not_found", "Report not found.")
        return content

    def ingest(self, asset_id: int, token: str, body: dict):
        invalid_key = ServiceProblem(Kind.UNAUTHENTICATED, "source_key_required", "The inventory source requires a valid key.")
        if not token or len(token) > 128:
            raise invalid_key
        digest = source_digest(token)
        if not self.repo.authorized_source(asset_id, digest):
            raise invalid_key
        try:
            snapshot = parse_snapshot(body, self.now())
            result = self.repo.ingest(asset_id, digest, snapshot)
        except InvalidReading as error:
            raise ServiceProblem(Kind.BAD_REQUEST, "invalid_inventory_snapshot", str(error)) from error
        except InventoryConflict as error:
            raise ServiceProblem(
                Kind.CONFLICT, "retry_inventory_event", "Retry the delivery with the same event ID.",
            ) from error
        if result is None:
            raise invalid_key
        observation_id, status, created = result
        return {"observation": observation_id, "status": status, "component": COMPONENT}, created


    def ingest_woocommerce(self, asset_id: int, token: str, event_id: str, observed_at: datetime, data: dict):
        invalid_key = ServiceProblem(Kind.UNAUTHENTICATED, "source_key_required", "The inventory source requires a valid key.")
        if not token or len(token) > 128:
            raise invalid_key
        digest = source_digest(token)
        if not self.repo.authorized_source(asset_id, digest):
            raise invalid_key
        if observed_at.utcoffset() is None or observed_at > self.now():
            raise ServiceProblem(Kind.BAD_REQUEST, "invalid_inventory_snapshot", "Provide a valid observation time with a time zone.")
        try:
            result = self.repo.ingest_woocommerce(asset_id, digest, event_id, observed_at, data)
        except InvalidReading as error:
            raise ServiceProblem(Kind.BAD_REQUEST, "invalid_inventory_snapshot", str(error)) from error
        if result is None:
            raise invalid_key
        return result


    def woocommerce_pdf(self, actor: Actor, observation_id: int):
        content = self.repo.woocommerce_pdf(actor, observation_id)
        if content is None:
            raise ServiceProblem(Kind.NOT_FOUND, "report_not_found", "Report not found.")
        return content


class Operations:
    def __init__(self, repo: OperationsRepository):
        self.repo = repo

    def overview(self, actor: Actor):
        if not actor.is_staff:
            raise ServiceProblem(Kind.FORBIDDEN, "staff_access_required", "The operations console is for staff only.")
        return self.repo.overview()
