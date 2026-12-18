import json
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest
from pypdf import PdfReader

import entrypoint
from scripts import remediation_tracking_cli
from coode_protection.models import NEEDS_REVIEW, UNVERIFIED, VERIFIED


def snapshot(folder, name, when, dmarc, spf=NEEDS_REVIEW, web="www.example.com"):
    path = folder / f"{name}.json"
    path.write_text(json.dumps({
        "dominio": "example.com", "sitio": web, "fecha_utc": f"{when}T12:00:00Z",
        "hallazgos": [
            {"control": control, "estado": status, "evidencia": f"{control} day {name}: {status}",
             "accion": f"Review {control}", "verificacion": f"Verify {control}."}
            for control, status in (
                ("MX", VERIFIED), ("SPF", spf), ("DMARC", dmarc),
                ("TLS", VERIFIED), ("HTTPS", VERIFIED),
            )
        ],
    }), encoding="utf-8")
    return path


def command(*arguments):
    return entrypoint.main(["remediation", *map(str, arguments)])


def test_30_day_pilot_reopens_regression_and_exports_evidence(tmp_path, capsys):
    base = snapshot(tmp_path, "0", "2026-01-01", NEEDS_REVIEW)
    first = snapshot(tmp_path, "7", "2026-01-08", VERIFIED, VERIFIED)
    second = snapshot(tmp_path, "14", "2026-01-15", UNVERIFIED, VERIFIED)
    final = snapshot(tmp_path, "30", "2026-01-31", NEEDS_REVIEW, VERIFIED)
    case = tmp_path / "pilots" / "example-com.json"
    pdf = case.with_suffix(".pdf")
    assert command("start", case, base) == 0
    for control in ("DMARC", "SPF"):
        assert command("action", "add", case, control, "--owner", "IT", "--due", "2026-01-31") == 0
        assert command("action", "ready", case, control, "--at", "2026-01-07T12:00:00Z") == 0

    assert command("report", case) == 0
    assert "DMARC | pendiente de verificar" in capsys.readouterr().out
    assert command("check", case, first) == 0
    first.unlink()
    assert command("report", case) == 0
    progress = capsys.readouterr().out
    assert "Revisión de avance" in progress
    assert "DMARC | verificada" in progress
    assert "SPF | verificada" in progress

    assert command("check", case, second) == 0
    assert command("report", case) == 0
    assert "DMARC | pendiente de verificar" in capsys.readouterr().out

    assert command("check", case, final) == 0
    assert command("report", case, "--pdf", pdf) == 0
    result = capsys.readouterr().out
    assert "Revisión de día 30" in result
    assert "Diagnósticos registrados: 4" in result
    assert "DMARC | reabierta" in result
    assert "SPF | verificada" in result

    pages = PdfReader(pdf).pages
    assert all(page.mediabox.height > page.mediabox.width for page in pages)
    content = "\n".join(page.extract_text() for page in pages)
    assert "COODE BUSSINES PROTECTION" in content
    assert "Seguimiento del piloto de 30 días" in content
    assert "DMARC | reabierta" in content
    assert "SPF day 30" in content


def test_invalid_updates_leave_the_pilot_unchanged(tmp_path, capsys):
    case = tmp_path / "example.json"
    base = snapshot(tmp_path, "0", "2026-01-01", NEEDS_REVIEW)
    invalid_web = snapshot(tmp_path, "7", "2026-01-08", VERIFIED, web="example.com")
    command("start", case, base)
    original = case.read_bytes()
    for arguments, error in [
        (("start", case, base), "case already exists"),
        (("check", case, base), "newer than the last recorded"),
        (("check", case, invalid_web), "same email domain and web hostname"),
        (("action", "add", case, "tls", "--owner", "IT", "--due", "2026-01-31"), "pending observation"),
    ]:
        with pytest.raises(SystemExit):
            command(*arguments)
        assert error in capsys.readouterr().err
        assert case.read_bytes() == original


def test_menu_records_pilot_and_reports_without_network(tmp_path, monkeypatch, capsys):
    base = snapshot(tmp_path, "0", "2026-01-01", NEEDS_REVIEW)
    latest = snapshot(tmp_path, "30", "2026-01-31", VERIFIED)
    case = tmp_path / "case with spaces.json"
    pdf = tmp_path / "pilot with spaces.pdf"
    simulated_clock = SimpleNamespace(now=lambda zone: datetime(2026, 1, 7, tzinfo=timezone.utc))
    monkeypatch.setattr(remediation_tracking_cli, "datetime", simulated_clock)
    answers = iter([
        "3", "1", f'"{case}"', str(base),
        "3", "2", str(case), "DMARC", "IT", "2026-01-31", "",
        "3", "3", str(case), "DMARC",
        "3", "4", str(case), str(latest),
        "3", "5", str(case), str(pdf), "0",
    ])
    monkeypatch.setattr("builtins.input", lambda prompt: next(answers))
    assert entrypoint.main([]) == 0
    assert pdf.exists()
    console = capsys.readouterr().out
    assert "\nRemediation tracking\n" in console
    assert "DMARC | verificada" in console


def test_same_time_or_older_evidence_does_not_verify_an_action(tmp_path, capsys):
    case = tmp_path / "case.json"
    baseline = snapshot(tmp_path, "0", "2026-01-01", NEEDS_REVIEW)
    latest = snapshot(tmp_path, "7", "2026-01-08", VERIFIED)
    command("start", case, baseline)
    command("action", "add", case, "DMARC", "--owner", "IT", "--due", "2026-01-30")
    command("check", case, latest)
    command("action", "ready", case, "DMARC", "--at", "2026-01-08T12:00:00Z")
    command("report", case)
    assert "Falta un diagnóstico posterior a la corrección" in capsys.readouterr().out
