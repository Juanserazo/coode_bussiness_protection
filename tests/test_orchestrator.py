import io
from pathlib import Path
import sys
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import Mock

from pypdf import PdfReader
import pytest

import entrypoint
import coode_diagnostic
from coode_protection import reports
from coode_protection.models import Finding, NEEDS_REVIEW, VERIFIED
from coode_protection.report_payload import ATTACHMENT_NAME


def test_diagnose_command_reuses_diagnostic_options(tmp_path, monkeypatch, capsys):
    run = Mock(return_value=[])
    save = Mock(return_value=[tmp_path / "diagnostic.pdf"])
    monkeypatch.setattr(coode_diagnostic, "run_diagnostic", run)
    monkeypatch.setattr(coode_diagnostic, "write_reports", save)

    assert entrypoint.main([
        "diagnose", "example.com", "--web-host", "www.example.com",
        "--timeout", "2", "--output", str(tmp_path),
    ]) == 0

    run.assert_called_once_with("example.com", "www.example.com", 2)
    save.assert_called_once_with("example.com", "www.example.com", [], tmp_path)
    assert "diagnostic.pdf" in capsys.readouterr().out


@pytest.mark.parametrize("argv", [[], ["menu"]])
def test_menu_runs_guided_diagnostic_and_returns_to_menu(argv, monkeypatch, capsys):
    monkeypatch.setattr(sys, "stdin", io.StringIO("bad\n1\n\n\n0\n"))
    run = Mock(return_value=[])
    save = Mock(return_value=[])
    monkeypatch.setattr(coode_diagnostic, "run_diagnostic", run)
    monkeypatch.setattr(coode_diagnostic, "write_reports", save)

    assert entrypoint.main(argv) == 0

    captured = capsys.readouterr()
    assert captured.out.count("Choose an option") == 3
    assert "Invalid option" in captured.err
    run.assert_called_once_with("example.com", "example.com", 5)
    save.assert_called_once_with("example.com", "example.com", [], Path("reports"))


@pytest.mark.parametrize("menu", [False, True])
@pytest.mark.parametrize("formats", [("json", "json"), ("pdf", "pdf"), ("pdf", "json")])
def test_comparison_exports_follow_up_pdf_from_both_interfaces(menu, formats, tmp_path, monkeypatch, capsys):
    clock = iter([datetime(2026, 12, day, 15, tzinfo=UTC) for day in (1, 7)])
    monkeypatch.setattr(reports, "datetime", SimpleNamespace(now=lambda zone: next(clock)))
    paths = []
    for kind, status in zip(formats, (NEEDS_REVIEW, VERIFIED), strict=True):
        json_path, pdf_path = reports.write_reports(
            "example.com", "www.example.com", [Finding("DMARC", status, status)], tmp_path
        )
        pdf = PdfReader(pdf_path)
        assert pdf.attachments[ATTACHMENT_NAME] == [json_path.read_bytes()]
        assert "Código QR del diagnóstico" in pdf.pages[-1].extract_text()
        paths.append(pdf_path if kind == "pdf" else json_path)
        if kind == "pdf":
            json_path.unlink()
    output = tmp_path / "follow up.pdf"

    if menu:
        monkeypatch.setattr(sys, "stdin", io.StringIO(f'2\n"{paths[0]}"\n"{paths[1]}"\n"{output}"\n0\n'))
        args = []
    else:
        args = ["compare", str(paths[0]), str(paths[1]), "--pdf", str(output)]

    assert entrypoint.main(args) == 0

    assert "DMARC | resuelto" in capsys.readouterr().out
    assert "Correcciones verificadas" in PdfReader(output).pages[0].extract_text()


def test_menu_handles_failed_operation_and_exits(monkeypatch, capsys):
    monkeypatch.setattr(sys, "stdin", io.StringIO("2\nmissing-base.json\nmissing-current.json\n\n0\n"))

    assert entrypoint.main([]) == 0

    captured = capsys.readouterr()
    assert captured.out.count("Choose an option") == 2
    assert "missing-base.json" in captured.err
