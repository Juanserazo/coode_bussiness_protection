"""Output the Base diagnostic reports as PDF and JSON."""

import json
import os
from collections.abc import Sequence
from datetime import datetime, timezone
from pathlib import Path

from .models import Finding
from .pdf_report import render_pdf
from .report_payload import diagnostic_qr_payload, embed_diagnostic_json


def build_diagnostic_files(
    domain: str, web_host: str, timestamp: datetime, findings: Sequence[Finding],
) -> tuple[bytes, bytes]:
    """Build a comparable JSON and a portrait PDF with the same embedded evidence."""
    data = {
        "dominio": domain,
        "sitio": web_host,
        "fecha_utc": timestamp.isoformat(),
        "hallazgos": [
            {
                "control": finding.control,
                "estado": finding.status,
                "evidencia": finding.evidence,
                "accion": finding.action,
                "verificacion": finding.verification,
                "control_id": finding.control.lower(),
                "objetivo": finding.target or None,
                "codigo_motivo": finding.reason_code or None,
            }
            for finding in findings
        ],
    }
    json_text = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    json_content = json_text.replace("\n", os.linesep).encode("utf-8")
    pdf_content = render_pdf(domain, web_host, timestamp, findings, qr_payload=diagnostic_qr_payload(json_content))
    return json_content, embed_diagnostic_json(pdf_content, json_content)


def write_reports(
    domain: str, web_host: str, findings: Sequence[Finding], folder: Path
) -> tuple[Path, Path]:
    """Write JSON and PDF without overwriting existing reports."""
    timestamp = datetime.now(timezone.utc)
    json_content, pdf_content = build_diagnostic_files(domain, web_host, timestamp, findings)
    base = f"{domain}_{timestamp:%Y%m%dT%H%M%S%fZ}"
    json_path = folder / f"{base}.json"
    pdf_path = folder / f"{base}.pdf"
    contents = (
        (json_path, json_content),
        (pdf_path, pdf_content),
    )
    folder.mkdir(parents=True, exist_ok=True)
    created = []
    try:
        for path, content in contents:
            with path.open("xb") as file:
                created.append(path)
                file.write(content)
    except OSError:
        for path in created:
            path.unlink(missing_ok=True)
        raise
    return json_path, pdf_path
