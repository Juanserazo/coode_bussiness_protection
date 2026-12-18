"""Wire application ports to the configured infrastructure adapters."""
from contextlib import contextmanager
from functools import partial

from coode_protection.pdf_report import render_certificate_pdf
from coode_protection.reports import build_diagnostic_files

from ..application import certificate_review, diagnostics
from ..application.companies import Companies
from ..application.domains import Domains
from ..application.identity import Authentication, IdentityProvider
from ..application.inventory import Operations, Stores
from ..application.services import Services
from . import dns, network
from .persistence.access import SqlAccounts
from .persistence.companies import SqlCompanies
from .persistence.database import SessionLocal, utc_now
from .persistence.diagnostics import SqlDiagnostics
from .persistence.domains import SqlDomains
from .persistence.inventory import SqlOperations, SqlStores
from .reporting import render_report


def build_services(db, provider: IdentityProvider) -> Services:
    companies = SqlCompanies(db)
    certificate = partial(
        certificate_review.review_certificate, probe=network.probe_certificate,
        render_pdf=render_certificate_pdf, clock=utc_now,
    )
    public_diagnostic = partial(
        diagnostics.run, probe_mail=network.probe_public_mail, probe_web=network.probe_public_web,
        render=build_diagnostic_files, clock=utc_now,
    )
    return Services(
        auth=Authentication(provider, SqlAccounts(db), companies),
        companies=Companies(companies, utc_now),
        domains=Domains(SqlDomains(db), companies, dns.verify_txt, certificate, utc_now),
        diagnostics=diagnostics.Diagnostics(SqlDiagnostics(db), companies, public_diagnostic),
        stores=Stores(SqlStores(db, utc_now, render_report), companies, utc_now),
        operations=Operations(SqlOperations(db)),
    )


@contextmanager
def service_scope(provider: IdentityProvider):
    with SessionLocal() as db:
        yield build_services(db, provider)
