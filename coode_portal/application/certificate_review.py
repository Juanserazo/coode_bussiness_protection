"""Application use case for the point-in-time certificate review."""
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from coode_protection.models import Finding


@dataclass(frozen=True)
class CertificateReview:
    observed_at: datetime
    finding: Finding
    pdf: bytes


def review_certificate(
    hostname: str,
    *,
    probe: Callable[[str], Finding],
    render_pdf: Callable[[str, datetime, Finding], bytes],
    clock: Callable[[], datetime],
) -> CertificateReview:
    finding = probe(hostname)
    observed_at = clock()
    return CertificateReview(observed_at, finding, render_pdf(hostname, observed_at, finding))
