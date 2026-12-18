"""Spanish customer-facing report output for inventory evaluations."""
from coode_protection.pdf_report import BODY, SUBHEADING, _paragraph, build_portrait_pdf

from ..domain.inventory import ADVISORY_ID, COMPONENT, CONTROL, Outcome, Status, Transition

STATUS_LABELS = {
    Status.APPLIES: "Aplica",
    Status.DISCARDED: "Descartado con evidencia",
    Status.UNKNOWN: "Por confirmar",
}

OUTCOME_TEXT = {
    Outcome.STALE: "El inventario perdió vigencia. Solicita una lectura reciente.",
    Outcome.UNKNOWN_VERSION: "La fuente no acredita una versión comparable del componente.",
    Outcome.AFFECTED: "La versión observada está en el rango del aviso de ensayo. Coordina la actualización.",
    Outcome.PATCHED: "La versión observada contiene la corrección del aviso de ensayo.",
}

TRANSITION_TEXT = {
    Transition.UNCHANGED: "Sin cambios en el caso.",
    Transition.OPEN: "Aviso abierto para revisión.",
    Transition.CLOSE: "Corrección verificada en una nueva lectura.",
    Transition.KEEP_OPEN: "El caso sigue abierto hasta obtener evidencia suficiente.",
}


def render_report(observation, baseline, transition):
    asset = observation.asset
    lines = [
        ("Empresa", asset.company.name),
        ("Activo", asset.name),
        ("Control", f"{CONTROL} · {ADVISORY_ID} · {COMPONENT}"),
        ("Fuente", "Inventario de ensayo" if asset.scenario else "Inventario enviado por la fuente autorizada"),
        ("Versión inicial", baseline.version or "Sin confirmar"),
        ("Versión actual", observation.version or "Sin confirmar"),
        ("Fecha de corte", observation.created_at.isoformat()),
        ("Inventario observado", observation.source_observed_at.isoformat()),
        ("Estado", STATUS_LABELS[observation.status]),
        ("Evidencia", observation.reason),
        ("Resultado del caso", transition),
    ]
    story = [_paragraph("Evaluación de componentes · C35", SUBHEADING)]
    story.extend(_paragraph(f"{label}: {value}", BODY) for label, value in lines)
    return build_portrait_pdf(story, title=asset.name, cover_title=("Evaluación de", "componentes"),
        subtitle="Seguridad 360 · aviso de ensayo", detail_title="Evidencia y seguimiento")
