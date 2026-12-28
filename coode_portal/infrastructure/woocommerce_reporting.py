"""Client-facing visual summary for the WooCommerce trial."""

from datetime import timedelta, timezone

from reportlab.graphics.shapes import Drawing, Rect, String
from reportlab.platypus import Spacer, Table, TableStyle

from coode_protection.pdf_report import (
    BODY, BOLD_FONT, CONTENT_WIDTH, HEADING, INK, MUTED, PAPER, REGULAR_FONT, RULE, SMALL,
    SUBHEADING, TEAL_DARK, _paragraph, build_portrait_pdf,
)


def format_time(value):
    local = value.astimezone(timezone(timedelta(hours=-5)))
    return local.strftime("%d/%m/%Y %H:%M UTC-5")


def plugin_chart(changes):
    rows = (("Añadidos", "added"), ("Con otra versión", "changed"), ("Ya no activos", "removed"))
    maximum = max(1, *(changes[key] for _, key in rows))
    chart = Drawing(376, 78)
    for index, (label, key) in enumerate(rows):
        y = 59 - 24 * index
        count = changes[key]
        chart.add(String(0, y + 2, label, fontName=REGULAR_FONT, fontSize=9, fillColor=MUTED))
        chart.add(Rect(114, y, 221, 12, rx=3, ry=3, strokeColor=None, fillColor=RULE))
        if count:
            chart.add(Rect(114, y, 221 * count / maximum, 12, rx=3, ry=3, strokeColor=None, fillColor=TEAL_DARK))
        chart.add(String(345, y + 1, str(count), fontName=BOLD_FONT, fontSize=11, fillColor=INK))
    return chart


def render_woocommerce_report(name, data, observed_at, previous_at, evaluation):
    story = [
        _paragraph("Resultado de la revisión", HEADING),
        _paragraph(evaluation["label"], SUBHEADING),
        _paragraph(evaluation["action"], BODY),
        _paragraph("Boletín ficticio. El resultado sirve para la demostración y no indica una vulnerabilidad real.", SMALL),
        Spacer(1, 12),
    ]
    metrics = Table([[
        _paragraph(f"PHP {data['php_version']}", BODY),
        _paragraph(f"WooCommerce {data['woocommerce_version']}", BODY),
        _paragraph(f"{len(data['active_plugins'])} plugins activos", BODY),
    ]], colWidths=[CONTENT_WIDTH / 3] * 3)
    metrics.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), PAPER),
        ("TOPPADDING", (0, 0), (-1, -1), 10),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 10),
    ]))
    story.extend([metrics, Spacer(1, 16), _paragraph("Cambios en los plugins activos", SUBHEADING)])
    if previous_at is None:
        story.append(_paragraph("Primera lectura. Será la referencia para comparar cambios futuros.", BODY))
    else:
        story.extend([
            _paragraph(f"Comparación con la lectura del {format_time(previous_at)}.", SMALL),
            plugin_chart(evaluation["plugin_changes"]),
        ])
    story.extend([
        Spacer(1, 10),
        _paragraph("Evidencia y alcance", SUBHEADING),
        _paragraph(name, BODY),
        _paragraph(f"Inventario observado el {format_time(observed_at)} · WordPress {data['wordpress_version']}", BODY),
        _paragraph(f"{evaluation['notice_id']} · revisión {evaluation['revision']} · WooCommerce {evaluation['version']}", BODY),
        _paragraph("Regla del ensayo: versiones de WooCommerce anteriores a 11.4.2 requieren revisión simulada.", BODY),
        Spacer(1, 8),
        _paragraph("Plugins observados", SUBHEADING),
    ])
    story.extend(_paragraph(f"{plugin['name']} · {plugin['version'] or 'Versión sin confirmar'}", BODY)
                 for plugin in data["active_plugins"])
    return build_portrait_pdf(
        story, title=name, cover_title=("Revisión de", "tu tienda"),
        subtitle="Inventario real · boletín de prueba", detail_title="Inventario y evidencia",
    )
