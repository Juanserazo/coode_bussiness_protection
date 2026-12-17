"""Compare saved diagnostics without making network requests."""

import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from .models import NEEDS_REVIEW, UNVERIFIED, VERIFIED
from .report_payload import read_diagnostic_json


NEW = "nuevo"
RESOLVED = "resuelto"
CHANGED = "modificado"
UNCHANGED = "sin cambios"
PENDING = "pendiente de confirmar"
WEB_CONTROLS = {"tls", "https"}


@dataclass(frozen=True)
class Observation:
    target: str
    status: str
    evidence: str
    reason_code: str | None
    action: str = ""
    verification: str = ""


@dataclass(frozen=True)
class Snapshot:
    domain: str
    web_host: str
    timestamp: datetime
    observations: dict[str, Observation]


@dataclass(frozen=True)
class Change:
    control_id: str
    classification: str
    previous: Observation | None
    current: Observation | None
    note: str = ""


def _text(fields: dict, key: str) -> str:
    value = fields.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"El campo {key} debe contener texto.")
    return value.strip()


def read_snapshot(path: Path) -> Snapshot:
    """Load a diagnostic JSON from a separate file or an embedded PDF attachment."""
    try:
        report = json.loads(read_diagnostic_json(path).decode("utf-8-sig"))
        if not isinstance(report, dict):
            raise ValueError("Se esperaba un objeto JSON de diagnóstico.")
        domain = _text(report, "dominio").lower().removesuffix(".")
        web_host = _text(report, "sitio").lower().removesuffix(".")
        timestamp = datetime.fromisoformat(_text(report, "fecha_utc"))
        if timestamp.utcoffset() is None:
            raise ValueError("La fecha del diagnóstico debe indicar una zona horaria.")
        rows = report.get("hallazgos")
        if not isinstance(rows, list) or not rows:
            raise ValueError("El informe debe incluir al menos un hallazgo.")

        legacy_targets = {
            "mx": domain,
            "spf": domain,
            "dmarc": f"_dmarc.{domain}",
            "tls": web_host,
            "https": f"https://{web_host}/",
        }
        observations = {}
        for row in rows:
            if not isinstance(row, dict):
                raise ValueError("Cada hallazgo debe ser un objeto JSON.")
            control_id = _text(row, "control_id" if "control_id" in row else "control").lower()
            if control_id in observations:
                raise ValueError(f"Control duplicado en el informe: {control_id}.")
            target = (
                _text(row, "objetivo") if row.get("objetivo") is not None
                else legacy_targets.get(control_id)
            )
            if not target:
                raise ValueError(f"El control {control_id} necesita un objetivo.")
            if "://" not in target:
                target = target.lower().removesuffix(".")
            status = _text(row, "estado")
            if status not in {VERIFIED, NEEDS_REVIEW, UNVERIFIED}:
                raise ValueError(f"Estado desconocido para {control_id}: {status}.")
            reason = _text(row, "codigo_motivo") if row.get("codigo_motivo") is not None else None
            action = _text(row, "accion") if row.get("accion") else ""
            verification = _text(row, "verificacion") if row.get("verificacion") else ""
            observations[control_id] = Observation(
                target, status, _text(row, "evidencia"), reason, action, verification
            )
    except (OSError, ValueError) as error:
        raise ValueError(f"{path}: {error}") from error
    return Snapshot(domain, web_host, timestamp, observations)


def compare_snapshots(baseline: Snapshot, current: Snapshot) -> list[Change]:
    if baseline.domain != current.domain:
        raise ValueError("Los informes deben corresponder al mismo dominio de correo.")
    if baseline.timestamp > current.timestamp:
        raise ValueError("El informe base debe ser anterior o de la misma fecha que el actual.")

    controls = dict.fromkeys([*baseline.observations, *current.observations])
    changes = []
    for control in controls:
        before = baseline.observations.get(control)
        after = current.observations.get(control)
        classification, note = _classify(
            before, after, control in WEB_CONTROLS and baseline.web_host != current.web_host
        )
        changes.append(Change(control, classification, before, after, note))
    return changes


def _classify(before: Observation | None, after: Observation | None, different_web_host: bool):
    if different_web_host:
        return PENDING, "Las ejecuciones usaron nombres web distintos."
    if after is None:
        return PENDING, "El control no figura en el informe actual."
    if before is not None and before.target != after.target:
        return PENDING, "El objetivo del control cambió entre ejecuciones."
    if after.status == UNVERIFIED:
        return PENDING, "La ejecución actual no pudo verificar el control."
    if before is None or (before.status == VERIFIED and after.status == NEEDS_REVIEW):
        return NEW, ""
    if before.status == NEEDS_REVIEW and after.status == VERIFIED:
        return RESOLVED, ""
    if (
        before.status != after.status
        or before.evidence.split() != after.evidence.split()
        or (before.reason_code and after.reason_code and before.reason_code != after.reason_code)
    ):
        return CHANGED, ""
    return UNCHANGED, ""
