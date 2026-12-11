"""Render a portrait follow-up from two saved diagnostics."""

from collections import Counter
from collections.abc import Sequence
from datetime import timezone
from textwrap import shorten

from reportlab.platypus import PageBreak, Spacer, Table, TableStyle

from .comparison import CHANGED, NEW, PENDING, RESOLVED, UNCHANGED, Change, Snapshot
from .models import NEEDS_REVIEW, UNVERIFIED, VERIFIED
from .pdf_report import (
    BODY, CARD_TITLE, CONTENT_WIDTH, COUNT, FIELD, HEADING, PAPER, RULE, SMALL,
    STATUS_COLORS, SUBHEADING, VALUE, WHITE, _paragraph, build_portrait_pdf,
)


SUMMARY_LABELS = {
    NEW: "Nuevos",
    RESOLVED: "Resueltos",
    CHANGED: "Modificados",
    UNCHANGED: "Sin cambios",
    PENDING: "Pendientes",
}


def _table(rows, *, widths, style, repeat_rows=0):
    table = Table(rows, colWidths=widths, repeatRows=repeat_rows, splitInRow=1)
    table.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 11),
        ("RIGHTPADDING", (0, 0), (-1, -1), 11),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        *style,
    ]))
    return table


def _next_step(change: Change) -> str:
    if change.classification == PENDING:
        return "Repetir la comprobación sobre el mismo objetivo antes de cerrar el hallazgo."
    if change.current and change.current.status == NEEDS_REVIEW:
        return change.current.action or "Revisar el hallazgo con el administrador del activo."
    return ""


def _detail(change: Change) -> Table:
    fields = []
    for label, observation in (("Antes", change.previous), ("Después", change.current)):
        text = (
            f"{observation.target} | {observation.status}. {observation.evidence}"
            if observation else "Sin observación para esta ejecución."
        )
        fields.append((label, text))
    if change.note:
        fields.append(("Motivo", change.note))
    step = _next_step(change)
    if step:
        fields.append(("Próxima acción", step))
    if (
        change.classification != PENDING and change.current
        and change.current.status == NEEDS_REVIEW and change.current.verification
    ):
        fields.append(("Cómo verificar", change.current.verification))

    rows = [[
        _paragraph(change.control_id.upper(), CARD_TITLE),
        _paragraph(change.classification.capitalize(), FIELD),
    ]]
    rows.extend([_paragraph(label, FIELD), _paragraph(value, BODY)] for label, value in fields)
    state_color = {
        RESOLVED: STATUS_COLORS[VERIFIED][0],
        PENDING: STATUS_COLORS[UNVERIFIED][0],
        NEW: STATUS_COLORS[NEEDS_REVIEW][0],
        CHANGED: STATUS_COLORS[NEEDS_REVIEW][0],
        UNCHANGED: PAPER,
    }[change.classification]
    return _table(rows, widths=[105, CONTENT_WIDTH - 105], repeat_rows=1, style=[
        ("BACKGROUND", (0, 0), (-1, -1), WHITE),
        ("BACKGROUND", (0, 0), (-1, 0), state_color),
        ("LINEBELOW", (0, -1), (-1, -1), 0.7, RULE),
    ])


def render_follow_up(
    baseline: Snapshot,
    current: Snapshot,
    changes: Sequence[Change],
    *,
    pilot_metadata: Sequence[tuple[str, str]] = (),
    pilot_actions: Sequence[tuple[str, str]] = (),
) -> bytes:
    """Summarize changes on the cover and include full evidence in the detail."""
    metadata = [
        ("Dominio de correo", current.domain),
        ("Web base", baseline.web_host),
        ("Web actual", current.web_host),
        ("Diagnóstico base", f"{baseline.timestamp.astimezone(timezone.utc):%Y-%m-%d %H:%M} UTC"),
        ("Diagnóstico actual", f"{current.timestamp.astimezone(timezone.utc):%Y-%m-%d %H:%M} UTC"),
    ]
    counts = Counter(change.classification for change in changes)
    story = [
        _table(
            [[_paragraph(label, FIELD), _paragraph(value, VALUE)] for label, value in metadata],
            widths=[135, CONTENT_WIDTH - 135],
            style=[("BACKGROUND", (0, 0), (-1, -1), WHITE)],
        ),
        Spacer(1, 18),
        _paragraph("Qué cambió desde la última revisión", HEADING),
        Spacer(1, 9),
        _table(
            [[[_paragraph(label, SMALL), _paragraph(str(counts[key]), COUNT)]
              for key, label in SUMMARY_LABELS.items()]],
            widths=[CONTENT_WIDTH / len(SUMMARY_LABELS)] * len(SUMMARY_LABELS),
            style=[("BACKGROUND", (0, 0), (-1, -1), WHITE)],
        ),
    ]
    resolved = [change for change in changes if change.classification == RESOLVED]
    if resolved:
        story.extend([
            Spacer(1, 16), _paragraph("Correcciones verificadas", SUBHEADING), Spacer(1, 6),
            _table(
                [[_paragraph(change.control_id.upper(), FIELD),
                  _paragraph(shorten(change.current.evidence, width=115, placeholder="..."), SMALL)]
                 for change in resolved[:3] if change.current is not None],
                widths=[80, CONTENT_WIDTH - 80],
                style=[("BACKGROUND", (0, 0), (-1, -1), STATUS_COLORS[VERIFIED][0])],
            ),
        ])
    story.extend([Spacer(1, 16), _paragraph("Próximas acciones", SUBHEADING), Spacer(1, 6)])
    actions = [(change, step) for change in changes if (step := _next_step(change))]
    actions.sort(key=lambda item: (item[0].classification != PENDING, item[0].classification == UNCHANGED))
    if actions:
        story.append(_table(
            [[_paragraph(change.control_id.upper(), FIELD),
              _paragraph(shorten(step, width=130, placeholder="..."), SMALL)]
             for change, step in actions[:3]],
            widths=[80, CONTENT_WIDTH - 80],
            style=[("BACKGROUND", (0, 0), (-1, -1), WHITE)],
        ))
    else:
        story.append(_paragraph("La revisión actual no deja acciones pendientes.", BODY))
    if pilot_metadata:
        story.extend([PageBreak(), _paragraph("Seguimiento del piloto de 30 días", HEADING), Spacer(1, 12)])
        story.append(_table(
            [[_paragraph(label, FIELD), _paragraph(value, VALUE)] for label, value in pilot_metadata],
            widths=[135, CONTENT_WIDTH - 135],
            style=[("BACKGROUND", (0, 0), (-1, -1), WHITE)],
        ))
        story.extend([Spacer(1, 16), _paragraph("Acciones acordadas", SUBHEADING), Spacer(1, 6)])
        for title, detail in pilot_actions:
            story.extend([_paragraph(title, CARD_TITLE), _paragraph(detail, BODY), Spacer(1, 9)])
        if not pilot_actions:
            story.append(_paragraph("No hay acciones registradas.", BODY))

    story.extend([PageBreak(), _paragraph("Evidencia antes y después", HEADING), Spacer(1, 12)])
    for change in changes:
        story.extend([_detail(change), Spacer(1, 9)])

    return build_portrait_pdf(
        story, title=f"{current.domain} - Seguimiento",
        cover_title=("Seguimiento", "del diagnóstico"),
        subtitle="Comparación de dos ejecuciones",
        detail_title="Detalle del seguimiento",
    )
