import base64
import hashlib
import json
import sys
import zlib
from random import Random

import pytest
from pypdf import PdfWriter

from coode_protection.comparison import (
    CHANGED, NEW, PENDING, RESOLVED, UNCHANGED, compare_snapshots, read_snapshot,
)
from coode_protection.models import NEEDS_REVIEW, UNVERIFIED, VERIFIED
from coode_protection.report_payload import diagnostic_qr_payload
from scripts.compare_reports import main


def finding(control, status, evidence, **metadata):
    return {"control": control, "estado": status, "evidencia": evidence, **metadata}


def report(tmp_path, name, rows, *, host="www.example.com", domain="example.com", day=27):
    path = tmp_path / f"{name}.json"
    path.write_text(
        json.dumps({
            "dominio": domain,
            "sitio": host,
            "fecha_utc": f"2026-11-{day}T00:00:00+00:00",
            "hallazgos": rows,
        }),
        encoding="utf-8",
    )
    return path


def test_classifies_changes_and_reads_legacy_findings(tmp_path):
    old = report(tmp_path, "before", [
        finding("MX", VERIFIED, "10 mx.example.com."),
        finding("SPF", VERIFIED, "v=spf1 -all"),
        finding("DMARC", NEEDS_REVIEW, "Missing policy"),
        finding("TLS", VERIFIED, "Previous certificate"),
        finding("HTTPS", VERIFIED, "HTTP 200."),
    ])
    new = report(tmp_path, "after", [
        finding("MX", VERIFIED, "10   mx.example.com.", codigo_motivo="mx_records_found"),
        finding("SPF", NEEDS_REVIEW, "Duplicate policies"),
        finding("DMARC", VERIFIED, "v=DMARC1; p=reject",
                control_id="dmarc", objetivo="_dmarc.example.com"),
        finding("TLS", VERIFIED, "New certificate"),
        finding("HTTPS", UNVERIFIED, "Connection timeout"),
    ], day=28)

    changes = compare_snapshots(read_snapshot(old), read_snapshot(new))

    assert [(row.control_id, row.classification) for row in changes] == [
        ("mx", UNCHANGED), ("spf", NEW), ("dmarc", RESOLVED),
        ("tls", CHANGED), ("https", PENDING),
    ]
    assert changes[2].previous.target == changes[2].current.target == "_dmarc.example.com"


def test_keeps_missing_controls_and_changed_targets_pending(tmp_path):
    old = report(tmp_path, "before", [
        finding("DMARC", NEEDS_REVIEW, "Missing policy"),
        finding("TLS", NEEDS_REVIEW, "Certificate issue"),
        finding("HTTPS", VERIFIED, "HTTP 200."),
        finding("SPF", VERIFIED, "v=spf1 -all"),
    ])
    new = report(tmp_path, "after", [
        finding("DMARC", VERIFIED, "v=DMARC1; p=reject", objetivo="_dmarc.mail.example.com"),
        finding("TLS", VERIFIED, "Certificate valid"),
        finding("MX", VERIFIED, "10 mx.example.com."),
    ], host="example.com", day=28)

    changes = compare_snapshots(read_snapshot(old), read_snapshot(new))

    assert [change.classification for change in changes] == [PENDING] * 4 + [NEW]
    assert "nombres web distintos" in changes[1].note
    assert "no figura" in changes[3].note


def test_rejects_different_domains_and_reversed_dates(tmp_path):
    rows = [finding("MX", VERIFIED, "10 mx.example.com.")]
    baseline = read_snapshot(report(tmp_path, "before", rows))
    other = read_snapshot(report(tmp_path, "other", rows, domain="example.org", day=28))
    earlier = read_snapshot(report(tmp_path, "earlier", rows, day=26))

    with pytest.raises(ValueError, match="same email domain"):
        compare_snapshots(baseline, other)
    with pytest.raises(ValueError, match="earlier"):
        compare_snapshots(baseline, earlier)


def test_rejects_duplicate_controls(tmp_path):
    row = finding("MX", VERIFIED, "10 mx.example.com.")
    path = report(tmp_path, "duplicate", [row, row])
    with pytest.raises(ValueError, match="Duplicate control"):
        read_snapshot(path)


def test_cli_shows_both_observations(tmp_path, monkeypatch, capsys):
    old = report(tmp_path, "before", [finding("DMARC", NEEDS_REVIEW, "Missing policy")])
    new = report(tmp_path, "after", [finding("DMARC", VERIFIED, "v=DMARC1; p=reject")], day=28)
    monkeypatch.setattr(sys, "argv", ["compare_reports", str(old), str(new)])

    main()

    output = capsys.readouterr().out
    assert "DMARC | resuelto" in output
    assert "Before (_dmarc.example.com): requiere revisión. Missing policy" in output
    assert "Current (_dmarc.example.com): verificado. v=DMARC1; p=reject" in output


def test_cli_exports_portrait_pdf_with_resolution_and_pending_evidence(tmp_path, monkeypatch, capsys):
    from pypdf import PdfReader

    baseline = report(tmp_path, "before", [
        finding("DMARC", NEEDS_REVIEW, "No se encontró una política DMARC."),
        finding("TLS", NEEDS_REVIEW, "El certificado está próximo a vencer."),
    ])
    current = report(tmp_path, "after", [
        finding("DMARC", VERIFIED, "v=DMARC1; p=reject"),
        finding("TLS", UNVERIFIED, "Conexión inconclusa."),
    ], day=28)
    pdf_path = tmp_path / "reports" / "follow-up.pdf"
    monkeypatch.setattr(sys, "argv", [
        "compare_reports", str(baseline), str(current), "--pdf", str(pdf_path),
    ])

    main()

    pages = PdfReader(pdf_path).pages
    assert all((page.mediabox.width, page.mediabox.height) == (612, 792) for page in pages)
    cover = pages[0].extract_text()
    assert "Qué cambió desde la última revisión" in cover
    assert "2026-11-27" in cover and "2026-11-28" in cover
    details = " ".join(page.extract_text() for page in pages[1:])
    assert "Resuelto" in details and "Pendiente de confirmar" in details
    assert "p=reject" in details and "Conexión inconclusa." in details
    assert "Follow-up PDF" in capsys.readouterr().out

    original = pdf_path.read_bytes()
    with pytest.raises(SystemExit) as error:
        main()
    assert error.value.code == 2
    assert pdf_path.read_bytes() == original


def test_explains_how_to_compare_an_older_pdf_without_embedded_data(tmp_path):
    old = tmp_path / "old.pdf"
    writer = PdfWriter()
    writer.add_blank_page(width=612, height=792)
    writer.write(old)

    with pytest.raises(ValueError, match="Use the original JSON"):
        read_snapshot(old)


def test_comparison_qr_contains_compressed_json_or_a_fingerprint():
    small = b'{"dominio":"example.com"}'
    payload = diagnostic_qr_payload(small)
    prefix, encoding, encoded = payload.split(":", 2)
    assert (prefix, encoding) == ("COODE-DIAGNOSTIC-V1", "ZLIB")
    assert zlib.decompress(base64.urlsafe_b64decode(encoded)) == small

    large = json.dumps({"evidencia": Random(1).randbytes(1024).hex()}).encode()
    assert diagnostic_qr_payload(large) == (
        f"COODE-DIAGNOSTIC-V1:SHA256:{hashlib.sha256(large).hexdigest()}"
    )
