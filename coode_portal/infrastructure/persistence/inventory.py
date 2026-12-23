"""Inventory queries, persistence, and transactional C35 evidence."""
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import selectinload

from ...domain.inventory import InvalidReading, InventoryConflict, Transition, assess, case_transition
from ...domain.woocommerce_advisory import evaluate
from .models import Alert, Asset, Company, Observation, Report, WebAsset, WooCommerceInventory
from ..reporting import OUTCOME_TEXT, STATUS_LABELS, TRANSITION_TEXT
from ..woocommerce_reporting import render_woocommerce_report
from .access import company_scope
from .domains import web_asset_payload


def observation_payload(observation):
    return {
        "id": observation.id, "version": observation.version, "observed_at": observation.source_observed_at,
        "created_at": observation.created_at, "status": observation.status,
        "status_label": STATUS_LABELS[observation.status], "reason": observation.reason,
        "expired": observation.evidence_expired,
    }


def asset_payload(asset, latest):
    return {
        "id": asset.id, "name": asset.name, "company": asset.company.name, "scenario": asset.scenario,
        "authorized_at": asset.authorized_at, "revoked": asset.revoked_at is not None,
        "latest": observation_payload(latest) if latest is not None else None,
    }


def assets_for(user, *, read_only=False):
    query = select(Asset).options(selectinload(Asset.company), selectinload(Asset.observations))
    if read_only and user.is_staff:
        return query
    scope = company_scope(user) if read_only else Company.owner_id == user.id
    return query.join(Company).where(scope)


def lookup_asset(db, actor, asset_id, *, read_only=False):
    if actor.is_staff and not read_only:
        return None
    return db.scalar(assets_for(actor, read_only=read_only).where(Asset.id == asset_id))


def list_assets(assets):
    return [asset_payload(asset, next(iter(asset.observations), None)) for asset in assets]



class SqlStores:
    def __init__(self, db, clock, render_pdf):
        self.db = db
        self.now = clock
        self.render_pdf = render_pdf

    def list(self, actor):
        return list_assets(self.db.scalars(assets_for(actor, read_only=True)))

    def detail(self, actor, asset_id):
        asset = lookup_asset(self.db, actor, asset_id, read_only=True)
        if asset is None:
            return None
        history = asset.observations
        inventory = self.db.scalar(select(WooCommerceInventory).where(
            WooCommerceInventory.asset_id == asset.id,
        ).order_by(WooCommerceInventory.observed_at.desc(), WooCommerceInventory.id.desc()).limit(1))
        recent_reviews = self.db.execute(select(
            WooCommerceInventory.id, WooCommerceInventory.observed_at, WooCommerceInventory.evaluation,
        ).where(
            WooCommerceInventory.asset_id == asset.id, WooCommerceInventory.evaluation.is_not(None),
        ).order_by(WooCommerceInventory.observed_at.desc(), WooCommerceInventory.id.desc()).limit(10))
        alerts = self.db.scalars(select(Alert).where(Alert.asset_id == asset.id).order_by(Alert.id.desc()))
        return {
            **asset_payload(asset, history[0] if history else None),
            "can_manage": not actor.is_staff and asset.company.owner_id == actor.id and asset.revoked_at is None,
            "history": [observation_payload(observation) for observation in history],
            "woocommerce_inventory": {
                **inventory.data, "id": inventory.id, "observed_at": inventory.observed_at,
                "evaluation": inventory.evaluation,
            } if inventory else None,
            "woocommerce_reports": [
                {"observed_at": observed_at, "label": evaluation["label"], "report_url": f"/api/woocommerce-reports/{row_id}"}
                for row_id, observed_at, evaluation in recent_reviews
            ],
            "alerts": [{
                "opened_version": alert.opened_by.version,
                "closed_version": alert.closed_by.version if alert.closed_by else None,
            } for alert in alerts],
        }

    def create(self, company_id, name, scenario, digest, initial):
        asset = Asset(company_id=company_id, name=name, scenario=scenario, source_key_digest=digest)
        self.db.add(asset)
        self.db.flush()
        if initial is not None:
            self.record(asset, initial)
        self.db.commit()
        return asset.id

    def simulate(self, actor, asset_id, snapshot):
        asset = lookup_asset(self.db, actor, asset_id)
        if asset is None or asset.revoked_at or asset.scenario != "affected":
            return False
        if asset.observations[0].version != snapshot.version:
            self.record(asset, snapshot)
            self.db.commit()
        return True

    def revoke(self, actor, asset_id, now):
        asset = lookup_asset(self.db, actor, asset_id)
        if asset is None:
            return False
        if asset.revoked_at is None:
            asset.revoked_at = now
            asset.source_key_digest = None
            self.db.commit()
        return True

    def pdf(self, actor, observation_id):
        query = select(Report).where(Report.observation_id == observation_id)
        if not actor.is_staff:
            query = query.join(Observation).join(Asset).join(Company).where(company_scope(actor))
        document = self.db.scalar(query)
        return document.pdf if document else None

    def authorized_source(self, asset_id, digest):
        return self.db.scalar(select(Asset.id).where(
            Asset.id == asset_id, Asset.source_key_digest == digest, Asset.revoked_at.is_(None),
        )) is not None

    def ingest_woocommerce(self, asset_id, digest, event_id, observed_at, data):
        lock = self.db.execute(update(Asset).where(
            Asset.id == asset_id, Asset.source_key_digest == digest, Asset.revoked_at.is_(None),
            Asset.scenario == "",
        ).values(id=Asset.id))
        if not lock.rowcount:
            return None
        existing = self.db.scalar(select(WooCommerceInventory).where(
            WooCommerceInventory.asset_id == asset_id, WooCommerceInventory.event_id == event_id,
        ))
        if existing:
            if (existing.observed_at, existing.data) != (observed_at, data):
                raise InvalidReading("The event ID has already been used with different data.")
            self.db.commit()
            return existing.id, False
        previous = self.db.scalar(select(WooCommerceInventory).where(
            WooCommerceInventory.asset_id == asset_id, WooCommerceInventory.observed_at < observed_at,
        ).order_by(WooCommerceInventory.observed_at.desc(), WooCommerceInventory.id.desc()).limit(1))
        evaluation = evaluate(data, previous.data if previous else None)
        report = render_woocommerce_report(
            self.db.get(Asset, asset_id).name, data, observed_at,
            previous.observed_at if previous else None, evaluation,
        )
        reading = WooCommerceInventory(
            asset_id=asset_id, event_id=event_id, observed_at=observed_at, data=data,
            evaluation=evaluation, report=report,
        )
        self.db.add(reading)
        self.db.commit()
        return reading.id, True

    def woocommerce_pdf(self, actor, observation_id):
        query = select(WooCommerceInventory.report).where(WooCommerceInventory.id == observation_id)
        if not actor.is_staff:
            query = query.join(Asset).join(Company).where(company_scope(actor))
        return self.db.scalar(query)

    def ingest(self, asset_id, digest, snapshot):
        lock = self.db.execute(update(Asset).where(
            Asset.id == asset_id, Asset.source_key_digest == digest, Asset.revoked_at.is_(None),
        ).values(id=Asset.id))
        if not lock.rowcount:
            return None
        try:
            observation, created = self.record(self.db.get(Asset, asset_id), snapshot)
            self.db.commit()
        except IntegrityError as error:
            self.db.rollback()
            raise InventoryConflict from error
        return observation.id, observation.status, created

    def record(self, asset, snapshot):
        event = str(snapshot.event_id)
        seen = self.db.scalar(select(Observation).where(Observation.asset_id == asset.id, Observation.event_id == event))
        if seen:
            if (seen.source_observed_at, seen.version) != (snapshot.observed_at, snapshot.version):
                raise InvalidReading("The event ID has already been used with different data.")
            return seen, False
        baseline = self.db.scalar(select(Observation).where(Observation.asset_id == asset.id).order_by(
            Observation.source_observed_at, Observation.id,
        ).limit(1))
        latest = self.db.scalar(select(Observation).where(Observation.asset_id == asset.id).order_by(
            Observation.source_observed_at.desc(), Observation.id.desc(),
        ).limit(1))
        if latest and snapshot.observed_at <= latest.source_observed_at:
            raise InvalidReading("The reading must be newer than the latest recorded observation.")

        outcome = assess(snapshot.version, snapshot.observed_at, self.now())
        observation = Observation(
            asset=asset, event_id=event, source_observed_at=snapshot.observed_at, version=snapshot.version,
            status=outcome.status.value, reason=OUTCOME_TEXT[outcome],
        )
        self.db.add(observation)
        self.db.flush()
        alert = self.db.scalar(select(Alert).where(Alert.asset_id == asset.id, Alert.closed_by_id.is_(None)))
        transition = case_transition(outcome.status, alert is not None)
        if transition is Transition.OPEN:
            self.db.add(Alert(asset_id=asset.id, opened_by=observation))
        elif transition is Transition.CLOSE:
            alert.closed_by = observation
        self.db.add(Report(
            observation_id=observation.id, pdf=self.render_pdf(observation, baseline or observation, TRANSITION_TEXT[transition]),
        ))
        return observation, True


class SqlOperations:
    def __init__(self, db):
        self.db = db

    def overview(self):
        assets = self.db.scalars(select(Asset).options(selectinload(Asset.company), selectinload(Asset.observations)))
        return {
            "companies": list(self.db.scalars(select(Company.name).order_by(Company.name, Company.id))),
            "open_alerts": self.db.scalar(select(func.count()).select_from(Alert).where(Alert.closed_by_id.is_(None))),
            "assets": list_assets(assets),
            "web_assets": [{
                **web_asset_payload(self.db, asset), "company": company,
            } for asset, company in self.db.execute(
                select(WebAsset, Company.name).join(Company).order_by(Company.name, WebAsset.hostname)
            )],
        }
