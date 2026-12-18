"""Application use case for a one-time diagnostic of public records."""
import json
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import datetime
from typing import Protocol

from coode_protection.models import Finding

from ..domain.accounts import Actor
from .companies import require_company, require_owner
from .domains import checked_hostname
from .identity import CompanyAccess
from .problems import ProblemKind as Kind
from .problems import ServiceProblem

MAIL_CONTROLS = ("mx", "spf", "dmarc")
WEB_CONTROLS = ("tls", "https")
CONTROLS = MAIL_CONTROLS + WEB_CONTROLS


@dataclass(frozen=True)
class Diagnostic:
    observed_at: datetime
    data: dict
    pdf: bytes


def run(
    domain: str,
    web_host: str,
    controls: tuple[str, ...],
    *,
    probe_mail: Callable[[str, tuple[str, ...]], list[Finding]],
    probe_web: Callable[[str, tuple[str, ...]], list[Finding]],
    render: Callable[[str, str, datetime, list[Finding]], tuple[bytes, bytes]],
    clock: Callable[[], datetime],
) -> Diagnostic:
    mail = tuple(control for control in MAIL_CONTROLS if control in controls)
    web = tuple(control for control in WEB_CONTROLS if control in controls)
    findings = probe_mail(domain, mail) if mail else []
    if web:
        findings.extend(probe_web(web_host, web))
    # Limit unusually large public DNS text in the portal and its report.
    findings = [
        replace(finding, evidence=finding.evidence[:1500] + "…") if len(finding.evidence) > 1500 else finding
        for finding in findings
    ]
    observed_at = clock()
    data, pdf = render(domain, web_host, observed_at, findings)
    return Diagnostic(observed_at, json.loads(data), pdf)


class DiagnosticRepository(Protocol):
    def list(self, company_id: int) -> list[dict]: ...
    def end_read(self) -> None: ...
    def save(self, company_id: int, result: Diagnostic) -> dict: ...
    def pdf(self, actor: Actor, diagnostic_id: int) -> bytes | None: ...


class Diagnostics:
    def __init__(
        self, repository: DiagnosticRepository, companies: CompanyAccess,
        execute: Callable[[str, str, tuple[str, ...]], Diagnostic],
    ):
        self.repo = repository
        self.companies = companies
        self.execute = execute

    def list_for(self, actor: Actor):
        return self.repo.list(require_company(self.companies, actor).id)

    def run(self, actor: Actor, domain: str, web_host: str, controls: list[str]):
        company = require_owner(self.companies, actor)
        domain = checked_hostname(domain)
        web_host = checked_hostname(web_host) if web_host.strip() else domain
        if not controls or len(controls) != len(set(controls)) or set(controls).difference(CONTROLS):
            raise ServiceProblem(Kind.INVALID, "duplicate_controls", "Select each valid control only once.")
        self.repo.end_read()
        result = self.execute(domain, web_host, tuple(controls))
        if require_owner(self.companies, actor).id != company.id:
            raise ServiceProblem(
                Kind.FORBIDDEN, "diagnostic_company_changed", "The associated company changed while the diagnostic was running.",
            )
        return self.repo.save(company.id, result)

    def pdf(self, actor: Actor, diagnostic_id: int):
        content = self.repo.pdf(actor, diagnostic_id)
        if content is None:
            raise ServiceProblem(Kind.NOT_FOUND, "report_not_found", "Report not found.")
        return content
