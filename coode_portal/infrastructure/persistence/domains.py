"""SQLAlchemy adapter for web domains and certificate history."""
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError

from ...domain.domains import DomainAsset
from .models import CertificateResult, Company, ControlSelection, WebAsset
from .access import company_scope


def certificate_payload(result):
    if result is None:
        return None
    return {
        "status": result.status, "evidence": result.evidence, "action": result.action,
        "verification": result.verification, "reason_code": result.reason_code, "observed_at": result.observed_at,
        "selection_id": result.selection_id,
    }


def web_asset_payload(db, asset, *, include_proof=False, selection=None):
    if selection is None:
        selection = db.scalar(select(ControlSelection).where(
            ControlSelection.asset_id == asset.id, ControlSelection.confirmed_at >= asset.authorized_at,
        ).order_by(ControlSelection.id.desc()).limit(1))
    reports = select(CertificateResult).join(ControlSelection).where(ControlSelection.asset_id == asset.id)
    if selection is not None:
        reports = reports.where(CertificateResult.selection_id != selection.id)
    history = db.scalars(reports.order_by(CertificateResult.selection_id.desc()).limit(10))
    return {
        "id": asset.id, "hostname": asset.hostname, "verified_at": asset.verified_at,
        "revoked_at": asset.revoked_at,
        "certificate_history": [certificate_payload(result) for result in history],
        "challenge": {"name": f"_coode-verification.{asset.hostname}", "value": asset.proof}
        if include_proof and not asset.verified_at and not asset.revoked_at else None,
        "selection": {
            "controls": selection.controls, "mode": selection.mode, "confirmed_at": selection.confirmed_at,
            "certificate_result": certificate_payload(selection.certificate_result),
        } if selection else None,
    }


def asset_state(asset):
    return DomainAsset(asset.id, asset.hostname, asset.proof, asset.verified_at, asset.revoked_at) if asset else None


class SqlDomains:
    def __init__(self, db):
        self.db = db

    def select_asset(self, company_id, asset_id):
        return select(WebAsset).where(WebAsset.id == asset_id, WebAsset.company_id == company_id)

    def list_domains(self, company_id, *, include_proof):
        assets = self.db.scalars(select(WebAsset).where(WebAsset.company_id == company_id).order_by(WebAsset.hostname))
        return [web_asset_payload(self.db, asset, include_proof=include_proof) for asset in assets]

    def get(self, company_id, asset_id):
        return asset_state(self.db.scalar(self.select_asset(company_id, asset_id)))

    def get_by_hostname(self, company_id, hostname):
        return asset_state(self.db.scalar(select(WebAsset).where(
            WebAsset.company_id == company_id, WebAsset.hostname == hostname,
        )))

    def view(self, company_id, asset_id, *, include_proof=False):
        return web_asset_payload(self.db, self.db.scalar(self.select_asset(company_id, asset_id)), include_proof=include_proof)

    def add(self, company_id, hostname, proof):
        asset = WebAsset(company_id=company_id, hostname=hostname, proof=proof)
        self.db.add(asset)
        try:
            self.db.commit()
        except IntegrityError:
            self.db.rollback()
            if self.get_by_hostname(company_id, hostname) is None:
                raise
            return None
        return asset.id

    def end_read(self):
        self.db.rollback()

    def retire(self, company_id, asset_id, now):
        changed = self.db.execute(update(WebAsset).where(
            WebAsset.id == asset_id, WebAsset.company_id == company_id, WebAsset.revoked_at.is_(None),
        ).values(revoked_at=now))
        self.db.commit()
        return bool(changed.rowcount)

    def renew(self, company_id, asset_id, proof, now):
        changed = self.db.execute(update(WebAsset).where(
            WebAsset.id == asset_id, WebAsset.company_id == company_id, WebAsset.revoked_at.is_not(None),
        ).values(proof=proof, authorized_at=now, verified_at=None, revoked_at=None))
        self.db.commit()
        return bool(changed.rowcount)

    def verify(self, company_id, asset, now):
        self.db.execute(update(WebAsset).where(
            WebAsset.id == asset.id, WebAsset.company_id == company_id, WebAsset.revoked_at.is_(None),
            WebAsset.verified_at.is_(None), WebAsset.proof == asset.proof,
        ).values(verified_at=now))
        current = self.get(company_id, asset.id)
        self.db.commit()
        return bool(current and not current.revoked_at and current.verified_at and current.proof == asset.proof)

    def save_selection(self, company_id, asset, actor_id, controls, mode, result):
        # Serialize this write with a concurrent domain withdrawal or renewal.
        locked = self.db.execute(update(WebAsset).where(
            WebAsset.id == asset.id, WebAsset.company_id == company_id, WebAsset.revoked_at.is_(None),
            WebAsset.verified_at.is_not(None), WebAsset.proof == asset.proof,
        ).values(id=WebAsset.id))
        if not locked.rowcount:
            return None
        current = self.db.scalar(self.select_asset(company_id, asset.id))
        selection = ControlSelection(asset_id=asset.id, confirmed_by_id=actor_id, controls=controls, mode=mode)
        if result is not None:
            finding = result.finding
            selection.certificate_result = CertificateResult(
                observed_at=result.observed_at, status=finding.status, evidence=finding.evidence,
                action=finding.action, verification=finding.verification, reason_code=finding.reason_code, pdf=result.pdf,
            )
        self.db.add(selection)
        self.db.commit()
        return web_asset_payload(self.db, current, selection=selection)

    def pdf(self, actor, selection_id):
        query = select(CertificateResult).join(ControlSelection).join(WebAsset).where(
            CertificateResult.selection_id == selection_id,
        )
        if not actor.is_staff:
            query = query.join(Company).where(company_scope(actor))
        result = self.db.scalar(query)
        return result.pdf if result else None
