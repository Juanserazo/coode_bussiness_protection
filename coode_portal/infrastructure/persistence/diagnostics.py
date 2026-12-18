"""SQLAlchemy adapter for saved standalone diagnostics."""
from sqlalchemy import select

from .models import Company, PublicDiagnostic
from .access import company_scope


def diagnostic_payload(diagnostic):
    return {
        "id": diagnostic.id, "observed_at": diagnostic.observed_at, **diagnostic.data,
    }


class SqlDiagnostics:
    def __init__(self, db):
        self.db = db

    def list(self, company_id):
        rows = self.db.scalars(select(PublicDiagnostic).where(
            PublicDiagnostic.company_id == company_id,
        ).order_by(PublicDiagnostic.id.desc()).limit(10))
        return [diagnostic_payload(row) for row in rows]

    def end_read(self):
        self.db.rollback()

    def save(self, company_id, result):
        diagnostic = PublicDiagnostic(
            company_id=company_id, observed_at=result.observed_at, data=result.data, pdf=result.pdf,
        )
        self.db.add(diagnostic)
        self.db.commit()
        return diagnostic_payload(diagnostic)

    def pdf(self, actor, diagnostic_id):
        query = select(PublicDiagnostic).where(PublicDiagnostic.id == diagnostic_id)
        if not actor.is_staff:
            query = query.join(Company).where(company_scope(actor))
        row = self.db.scalar(query)
        return row.pdf if row else None
