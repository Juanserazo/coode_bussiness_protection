"""Evaluate an explicitly fictional notice against a real lab inventory."""

import re

NOTICE_ID = "COODE-LAB-WOO-001"
FIXED = (11, 4, 2)


def evaluate(data, previous):
    version = data["woocommerce_version"]
    matches = re.fullmatch(r"[0-9]{1,6}\.[0-9]{1,6}\.[0-9]{1,6}", version)
    if matches is None:
        status, label = "unknown", "Falta confirmar la versión"
        action = "Verifica la versión exacta de WooCommerce y vuelve a enviar el inventario."
    elif tuple(map(int, version.split("."))) < FIXED:
        status, label = "applies", "Requiere acción en el ensayo"
        action = "En el ejercicio, el responsable revisaría la versión y confirmaría el cambio con otra lectura."
    else:
        status, label = "discarded", "Sin acción para este aviso de prueba"
        action = "Conserva esta lectura como evidencia del resultado del ejercicio."

    if previous is None:
        changes = {"added": 0, "changed": 0, "removed": 0, "baseline": True}
    else:
        before = {plugin["key"]: plugin["version"] for plugin in previous["active_plugins"]}
        after = {plugin["key"]: plugin["version"] for plugin in data["active_plugins"]}
        changes = {
            "added": len(after.keys() - before.keys()),
            "changed": sum(after[key] != before[key] for key in before.keys() & after.keys()),
            "removed": len(before.keys() - after.keys()),
            "baseline": False,
        }
    return {
        "notice_id": NOTICE_ID, "revision": 1, "status": status, "label": label, "action": action,
        "version": version, "test_only": True, "plugin_changes": changes,
    }
