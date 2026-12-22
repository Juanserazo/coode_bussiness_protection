import json
import logging
import socket
from contextlib import contextmanager
from datetime import timedelta
from io import BytesIO
from uuid import uuid4

import pytest
from dns import exception, resolver
from fastapi.testclient import TestClient
from pypdf import PdfReader
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from coode_portal.infrastructure import network as web_adapters
from coode_portal.admin import grant_operator, link_identity
from coode_portal.api import ISSUER, app, create_app, oauth
from coode_portal.domain.accounts import ProviderIdentity
from coode_portal.db import Base, portal_engine, utc_now
from coode_portal.infrastructure.bootstrap import build_services
from coode_portal.models import Account, Company, ControlSelection
from coode_protection.models import UNVERIFIED, VERIFIED, Finding
from coode_protection.report_payload import ATTACHMENT_NAME
from coode_protection.web_checks import check_https


@pytest.fixture
def database(tmp_path):
    engine = portal_engine(f"sqlite:///{(tmp_path / 'portal.sqlite3').as_posix()}")
    Base.metadata.create_all(engine)

    @contextmanager
    def test_scope(provider):
        with Session(engine, expire_on_commit=False) as db:
            yield build_services(db, provider)

    original = app.state.service_scope
    app.state.service_scope = test_scope
    try:
        yield engine
    finally:
        app.state.service_scope = original
        engine.dispose()


def signed_in(monkeypatch, subject):
    async def verified_token(_request):
        return {"userinfo": {"iss": ISSUER, "sub": subject, "preferred_username": subject}}

    monkeypatch.setattr(oauth.keycloak, "authorize_access_token", verified_token)
    client = TestClient(app, base_url="http://localhost")
    response = client.get("/api/auth/callback", follow_redirects=False)
    assert response.status_code == 303
    assert "httponly" in response.headers["set-cookie"].lower()
    return client


def register(client, name):
    response = client.post("/api/register", json={"company_name": name})
    assert response.status_code == 201, response.text


def connect(client, scenario):
    response = client.post("/api/assets", json={
        "name": scenario or "Fuente", "scenario": scenario, "authorized": True,
    })
    assert response.status_code == 201, response.text
    return response.json()


def test_oidc_tenants_and_immutable_reports(database, monkeypatch):
    clients = [signed_in(monkeypatch, f"tienda-{number}") for number in range(3)]
    scenarios = ["affected", "patched", "unknown"]
    for number, client in enumerate(clients):
        register(client, f"Empresa {number}")
    urls = [f"/api/assets/{connect(client, scenario)['id']}" for client, scenario in zip(clients, scenarios)]
    initial = [client.get(url).json() for client, url in zip(clients, urls)]
    assert [entry["latest"]["status"] for entry in initial] == ["applies", "discarded", "unknown"]

    original_url = initial[0]["latest"]["report_url"]
    original = clients[0].get(original_url).content
    assert original.startswith(b"%PDF")
    assert clients[1].get(original_url).status_code == 404
    assert clients[1].get(urls[0]).status_code == 404
    assert clients[0].get("/api/operations").status_code == 403
    assert clients[0].post(urls[0] + "/demo-update", json={}, headers={
        "Origin": "https://external.example",
    }).status_code == 403

    operator = signed_in(monkeypatch, "operator")
    with Session(database) as db:
        account = db.scalar(select(Account).where(Account.subject == "operator"))
        account.is_staff = True
        db.commit()
    assert operator.get("/api/operations").json()["open_alerts"] == 1
    assert operator.post(urls[0] + "/demo-update", json={}).status_code == 404
    assert clients[0].post(urls[0] + "/demo-update", json={}).status_code == 200
    updated = clients[0].get(urls[0]).json()
    assert updated["alerts"] == [{"opened_version": "1.0.0", "closed_version": "2.0.0"}]
    assert updated["latest"]["report_url"] != original_url
    assert clients[0].get(original_url).content == original
    assert operator.get("/api/operations").json()["open_alerts"] == 0


def test_oidc_does_not_link_by_username_and_admin_can_link(database, monkeypatch):
    with Session(database) as db:
        legacy = Account(username="legacy", legacy_username="legacy", is_staff=False)
        db.add(legacy)
        db.flush()
        db.add(Company(owner_id=legacy.id, name="Empresa histórica"))
        db.commit()
    client = signed_in(monkeypatch, "legacy")
    assert client.get("/api/session").json()["company"] is None
    assert client.post("/api/register", json={"company_name": "Nueva"}).status_code == 409
    monkeypatch.setattr("coode_portal.infrastructure.persistence.administration.SessionLocal", sessionmaker(database))
    link_identity("legacy", ISSUER, "legacy")
    assert client.get("/api/session").status_code == 401
    assert signed_in(monkeypatch, "legacy").get("/api/session").json()["company"] == "Empresa histórica"
    with pytest.raises(ValueError):
        grant_operator(ISSUER, "legacy")


def test_source_authorization_idempotency_and_revocation(database, monkeypatch):
    client = signed_in(monkeypatch, "fuente")
    register(client, "Empresa")
    assert client.post("/api/assets", json={"name": "Sin permiso"}).status_code == 422
    source = connect(client, "")
    headers = {"Authorization": f"Bearer {source['token']}"}
    payload = {
        "event_id": str(uuid4()), "observed_at": (utc_now() - timedelta(seconds=2)).isoformat(),
        "component": "checkout-demo", "version": "1.0.0",
    }
    assert client.post(source["ingest_url"], json=payload).status_code == 401
    first = client.post(source["ingest_url"], json=payload, headers=headers)
    assert first.status_code == 201, first.text
    duplicate = client.post(source["ingest_url"], json=payload, headers=headers)
    assert duplicate.status_code == 200
    assert duplicate.json() == first.json()
    assert client.post(f'/api/assets/{source["id"]}/revoke', json={}).status_code == 200
    assert client.post(source["ingest_url"], json=payload, headers=headers).status_code == 401


def test_woocommerce_inventory_is_scoped_and_keeps_demo_findings_separate(database, monkeypatch):
    owner = signed_in(monkeypatch, "woocommerce-owner")
    other = signed_in(monkeypatch, "woocommerce-other")
    register(owner, "WooCommerce owner")
    register(other, "Another company")
    asset = connect(owner, "")
    route = f"/api/sources/{asset['id']}/woocommerce-inventory"
    detail_route = f"/api/assets/{asset['id']}"
    headers = {"Authorization": f"Bearer {asset['token']}"}
    now = utc_now()
    reading = {
        "event_id": str(uuid4()), "observed_at": (now - timedelta(seconds=1)).isoformat(),
        "php_version": "8.3.12", "wordpress_version": "6.8", "woocommerce_version": "10.0.0",
        "active_plugins": [{"key": "woocommerce/woocommerce.php", "name": "WooCommerce", "version": "10.0.0"}],
    }
    assert owner.post(route, json=reading).status_code == 401
    recorded = owner.post(route, json=reading, headers=headers)
    assert recorded.status_code == 201, recorded.text
    repeated = owner.post(route, json=reading, headers=headers)
    assert repeated.status_code == 200
    assert repeated.json() == recorded.json()
    changed = owner.post(route, json={**reading, "php_version": "8.4.0"}, headers=headers)
    assert changed.status_code == 400
    older = {**reading, "event_id": str(uuid4()), "observed_at": (now - timedelta(minutes=1)).isoformat(),
             "php_version": "8.2.0"}
    assert owner.post(route, json=older, headers=headers).status_code == 201
    detail = owner.get(detail_route).json()
    inventory = detail["woocommerce_inventory"]
    assert inventory["php_version"] == "8.3.12"
    assert inventory["active_plugins"] == reading["active_plugins"]
    assert inventory["evaluation"]["status"] == "applies"
    report_url = inventory["report_url"]
    first_pdf = owner.get(report_url)
    assert first_pdf.status_code == 200
    assert first_pdf.content.startswith(b"%PDF-")
    assert other.get(report_url).status_code == 404
    assert detail["history"] == []
    assert detail["alerts"] == []
    assert other.get(detail_route).status_code == 404
    newer = {**reading, "event_id": str(uuid4()), "observed_at": now.isoformat(), "woocommerce_version": "11.4.2"}
    assert owner.post(route, json=newer, headers=headers).status_code == 201
    updated = owner.get(detail_route).json()
    latest = updated["woocommerce_inventory"]
    assert latest["evaluation"]["status"] == "discarded"
    assert latest["report_url"] != report_url
    assert owner.get(latest["report_url"]).status_code == 200
    assert updated["woocommerce_reports"][0]["report_url"] == latest["report_url"]
    assert report_url in [report["report_url"] for report in updated["woocommerce_reports"]]
    assert owner.get(report_url).content == first_pdf.content
    assert owner.post(f"{detail_route}/revoke", json={}).status_code == 200
    assert owner.post(route, json=reading, headers=headers).status_code == 401


def test_company_invitations_give_scoped_read_access_until_revoked(database, monkeypatch):
    owner, reader, outsider = [signed_in(monkeypatch, name) for name in ("owner", "reader", "outsider")]
    register(owner, "Empresa")
    store = connect(owner, "affected")
    store_url = f"/api/assets/{store['id']}"
    report_url = owner.get(store_url).json()["latest"]["report_url"]
    code = owner.post("/api/team/invitations", json={}).json()["code"]
    assert code not in owner.get("/api/team").text
    invitation = owner.get("/api/team").json()["invitations"][0]
    assert owner.post(f"/api/team/invitations/{invitation['id']}/revoke", json={}).status_code == 200
    assert reader.post("/api/team/join", json={"code": code}).status_code == 404
    code = owner.post("/api/team/invitations", json={}).json()["code"]
    assert reader.post("/api/team/join", json={"code": code}).json()["role"] == "viewer"
    assert outsider.post("/api/team/join", json={"code": code}).status_code == 404
    assert reader.post("/api/register", json={"company_name": "Otra empresa"}).status_code == 409

    assert len(reader.get("/api/assets").json()) == 1
    assert reader.get(store_url).json()["can_manage"] is False
    assert reader.get(report_url).content.startswith(b"%PDF")
    assert reader.post(store_url + "/demo-update", json={}).status_code == 404
    assert reader.post("/api/team/invitations", json={}).status_code == 403
    assert outsider.get(report_url).status_code == 404

    member_id = owner.get("/api/team").json()["members"][0]["id"]
    assert owner.post(f"/api/team/members/{member_id}/revoke", json={}).status_code == 200
    assert reader.get("/api/session").json()["company"] is None
    assert reader.get(report_url).status_code == 404


def test_web_asset_requires_dns_proof_and_limits_scope_to_the_company(database, monkeypatch):
    owner, other, reader, operator = [
        signed_in(monkeypatch, name) for name in ("owner", "other", "reader", "operator")
    ]
    register(owner, "Empresa")
    register(other, "Otra")
    with Session(database) as db:
        db.scalar(select(Account).where(Account.subject == "operator")).is_staff = True
        db.commit()
    code = owner.post("/api/team/invitations", json={}).json()["code"]
    assert reader.post("/api/team/join", json={"code": code}).status_code == 200
    domains = "/api/web-assets"
    definition = {"hostname": " Tienda.Example.com. ", "authorized": True}
    assert owner.post(domains, json={**definition, "authorized": False}).status_code == 422
    assert owner.post(domains, json={**definition, "hostname": "https://example.com/path"}).status_code == 422
    response = owner.post(domains, json=definition)
    assert response.status_code == 201, response.text
    asset = response.json()
    assert asset["hostname"] == "tienda.example.com"
    assert owner.post(domains, json=definition).status_code == 409
    assert other.get(domains).json() == []
    assert reader.get(domains).json()[0]["challenge"] is None
    assert operator.get("/api/operations").json()["web_assets"][0]["challenge"] is None
    detail = f"{domains}/{asset['id']}"
    selection = {"controls": ["C05", "C04"], "mode": "watch"}
    assert reader.post(detail + "/verify", json={}).status_code == 403
    assert other.post(detail + "/verify", json={}).status_code == 404
    assert owner.post(detail + "/selection", json=selection).status_code == 409

    def unavailable(*_args, **_kwargs):
        raise exception.Timeout

    monkeypatch.setattr(resolver, "resolve", unavailable)
    assert owner.post(detail + "/verify", json={}).status_code == 503

    class Record:
        strings = [b"some-other-token"]

    def lookup(name, record_type, *, lifetime):
        assert (name, record_type, lifetime) == ("_coode-verification.tienda.example.com.", "TXT", 5)
        return [Record()]

    monkeypatch.setattr(resolver, "resolve", lookup)
    assert owner.post(detail + "/verify", json={}).status_code == 409
    proof = asset["challenge"]["value"].encode("ascii")
    Record.strings = [proof[:10], proof[10:]]
    assert owner.post(detail + "/verify", json={}).json()["verified_at"]

    assert owner.post(detail + "/selection", json={**selection, "controls": ["C04", "BAD"]}).status_code == 422
    response = owner.post(detail + "/selection", json=selection)
    assert response.status_code == 201, response.text
    assert response.json()["selection"]["controls"] == ["C04", "C05"]
    assert reader.get(domains).json()[0]["selection"]["mode"] == "watch"
    assert operator.get("/api/operations").json()["web_assets"][0]["selection"]["mode"] == "watch"
    assert owner.post(detail + "/selection", json={"controls": ["C17"], "mode": "once"}).status_code == 201
    assert owner.post(detail + "/revoke", json={}).json()["revoked_at"]
    assert owner.post(detail + "/selection", json=selection).status_code == 404
    with Session(database) as db:
        assert len(list(db.scalars(select(ControlSelection)))) == 2


def test_once_certificate_stores_a_scoped_observation_and_pdf(database, monkeypatch):
    owner, reader, outsider = [signed_in(monkeypatch, name) for name in ("owner", "reader", "outsider")]
    register(owner, "Empresa")
    register(outsider, "Otra empresa")
    code = owner.post("/api/team/invitations", json={}).json()["code"]
    assert reader.post("/api/team/join", json={"code": code}).status_code == 200
    asset = owner.post("/api/web-assets", json={"hostname": "tienda.example.com", "authorized": True}).json()
    path = f"/api/web-assets/{asset['id']}"

    class Txt:
        strings = [asset["challenge"]["value"].encode("ascii")]

    monkeypatch.setattr(resolver, "resolve", lambda *_args, **_kwargs: [Txt()])
    calls = []

    def probe(hostname):
        calls.append(hostname)
        return Finding("TLS", VERIFIED, "Certificado vigente hasta 2027-10-01.", target=hostname)

    monkeypatch.setattr(web_adapters, "probe_certificate", probe)
    once = {"controls": ["C04", "C05"], "mode": "once"}
    assert owner.post(path + "/selection", json=once).status_code == 409
    assert not calls
    assert owner.post(path + "/verify", json={}).json()["verified_at"]
    assert reader.post(path + "/selection", json=once).status_code == 403
    assert owner.post(path + "/selection", json={**once, "mode": "watch"}).json()["selection"]["certificate_result"] is None
    assert not calls

    response = owner.post(path + "/selection", json=once)
    assert response.status_code == 201, response.text
    result = response.json()["selection"]["certificate_result"]
    assert calls == ["tienda.example.com"]
    assert result["status"] == VERIFIED
    assert reader.get("/api/web-assets").json()[0]["selection"]["certificate_result"] == result
    assert outsider.get(result["report_url"]).status_code == 404
    pdf_response = reader.get(result["report_url"])
    assert pdf_response.headers["content-type"] == "application/pdf"
    pdf = PdfReader(BytesIO(pdf_response.content))
    page = pdf.pages[0]
    assert page.mediabox.height > page.mediabox.width
    content = page.extract_text()
    assert "COODE BUSSINES PROTECTION" in content
    assert "Certificado vigente hasta 2027-10-01." in content
    assert "Dominio de correo" not in content

    monkeypatch.setattr(web_adapters, "probe_certificate", lambda hostname: Finding(
        "TLS", UNVERIFIED, "La conexión TLS quedó inconclusa.", target=hostname,
    ))
    second = owner.post(path + "/selection", json=once).json()["selection"]["certificate_result"]
    assert second["status"] == UNVERIFIED
    assert second["report_url"] != result["report_url"]
    assert owner.get(second["report_url"]).content.startswith(b"%PDF")
    assert owner.get(result["report_url"]).content == pdf_response.content


def test_portal_certificate_only_dials_resolved_public_addresses(monkeypatch):
    addresses = ["2606:4700::1111", "93.184.215.14"]

    def getaddrinfo(hostname, port, *, type):
        assert (hostname, port, type) == ("tienda.example.com.", 443, socket.SOCK_STREAM)
        return [(None, None, None, None, (address, port)) for address in addresses]

    calls = []

    def check_tls(hostname, timeout, *, address):
        calls.append((hostname, timeout, address))
        return Finding("TLS", VERIFIED, "Certificado válido.")

    monkeypatch.setattr(socket, "getaddrinfo", getaddrinfo)
    monkeypatch.setattr(web_adapters, "check_tls", check_tls)
    assert web_adapters.probe_certificate("tienda.example.com").status == VERIFIED
    assert calls == [("tienda.example.com", 4, "93.184.215.14")]
    addresses[:] = ["93.184.215.14", "127.0.0.1"]
    assert web_adapters.probe_certificate("tienda.example.com").status == UNVERIFIED
    addresses[:] = ["2002:7f00:1::1"]
    assert web_adapters.probe_certificate("tienda.example.com").status == UNVERIFIED
    assert len(calls) == 1


def test_public_diagnostic_selects_controls_and_generates_one_comparable_pdf(database, monkeypatch, caplog):
    owner, reader, outsider = [signed_in(monkeypatch, name) for name in ("owner", "reader", "outsider")]
    register(owner, "Empresa")
    register(outsider, "Otra")
    code = owner.post("/api/team/invitations", json={}).json()["code"]
    assert reader.post("/api/team/join", json={"code": code}).status_code == 200

    calls = []

    def mail(domain, controls):
        calls.append((domain, controls))
        return [
            Finding(control.upper(), VERIFIED, "Registro DNS observado.",
                    target=f"_dmarc.{domain}" if control == "dmarc" else domain)
            for control in controls
        ]

    def web(host, controls):
        calls.append((host, controls))
        return [
            Finding(control.upper(), UNVERIFIED, "Conexión inconclusa.",
                    target=f"https://{host}/" if control == "https" else host)
            for control in controls
        ]

    monkeypatch.setattr(web_adapters, "probe_public_mail", mail)
    monkeypatch.setattr(web_adapters, "probe_public_web", web)
    endpoint = "/api/public-diagnostics"
    request = {"domain": "example.com", "web_host": "WWW.EXAMPLE.COM.", "controls": ["https", "tls", "spf", "mx", "dmarc"]}
    assert reader.post(endpoint, json=request).status_code == 403
    assert owner.post(endpoint, json={**request, "controls": []}).status_code == 422
    assert owner.post(endpoint, json={**request, "controls": ["mx", "mx"]}).status_code == 422
    assert owner.post(endpoint, json={**request, "web_host": "https://example.com/"}).status_code == 422
    assert not calls

    with caplog.at_level(logging.INFO, logger="uvicorn.error.coode"):
        response = owner.post(endpoint, json=request)
    assert response.status_code == 201, response.text
    result = response.json()
    request_id = response.headers["X-Request-ID"]
    entries = [json.loads(record.getMessage()) for record in caplog.records if record.name == "uvicorn.error.coode"]
    trace = next(entry for entry in entries if entry["request_id"] == request_id)
    assert trace["operation"] == "run_public_diagnostic"
    assert trace["route"] == endpoint
    assert trace["status"] == 201 and trace["result_id"] == result["id"]
    assert trace["actor_id"] > 0
    assert trace["check_count"] == 5 and trace["checks_to_review"] == 2
    assert "example.com" not in caplog.text
    assert calls == [("example.com", ("mx", "spf", "dmarc")), ("www.example.com", ("tls", "https"))]
    assert [item["control"] for item in result["hallazgos"]] == ["MX", "SPF", "DMARC", "TLS", "HTTPS"]
    assert reader.get(endpoint).json()[0] == result
    assert outsider.get(endpoint).json() == []
    assert outsider.get(result["report_url"]).status_code == 404

    pdf_response = reader.get(result["report_url"])
    assert pdf_response.headers["content-type"] == "application/pdf"
    pdf = PdfReader(BytesIO(pdf_response.content))
    attachment = json.loads(pdf.attachments[ATTACHMENT_NAME][0])
    assert attachment["hallazgos"] == result["hallazgos"]
    assert attachment["dominio"] == "example.com"
    assert attachment["sitio"] == "www.example.com"
    assert all(page.mediabox.height > page.mediabox.width for page in pdf.pages)
    assert owner.get("/api/web-assets").json() == []

    calls.clear()
    partial = owner.post(endpoint, json={"domain": "example.com", "controls": ["mx"]})
    assert partial.status_code == 201, partial.text
    assert [item["control"] for item in partial.json()["hallazgos"]] == ["MX"]
    assert calls == [("example.com", ("mx",))]


def test_public_https_uses_pinned_address_and_preserves_hostname(monkeypatch):
    from contextlib import contextmanager

    class Client:
        def __init__(self, **options):
            assert options["follow_redirects"] is False
            assert options["trust_env"] is False

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            pass

        @contextmanager
        def stream(self, method, url, **options):
            assert (method, url) == ("GET", "https://[2606:4700::1111]/")
            assert options == {
                "headers": {"Host": "example.com"}, "extensions": {"sni_hostname": "example.com"},
            }
            yield type("Redirect", (), {"status_code": 302})

    monkeypatch.setattr("coode_protection.web_checks.httpx.Client", Client)
    finding = check_https("example.com", 4, address="2606:4700::1111")
    assert finding.target == "https://example.com/"
    assert finding.reason_code == "https_redirect"

    blocked = web_adapters.web_findings("example.com", ("tls", "https"), lambda _: ["192.168.1.1"])
    assert [finding.status for finding in blocked] == [UNVERIFIED, UNVERIFIED]
    assert [finding.target for finding in blocked] == ["example.com", "https://example.com/"]


def test_owners_rename_the_company_and_members_see_the_new_name(database, monkeypatch):
    owner, member, other = [signed_in(monkeypatch, name) for name in ("owner", "member", "other")]
    register(owner, "Empresa anterior")
    register(other, "Otra empresa")
    code = owner.post("/api/team/invitations", json={}).json()["code"]
    assert member.post("/api/team/join", json={"code": code}).status_code == 200

    endpoint = "/api/company/name"
    assert member.post(endpoint, json={"company_name": "Sin permiso"}).status_code == 403
    assert owner.post(endpoint, json={"company_name": "   "}).status_code == 422
    assert owner.post(endpoint, json={"company_name": "  Empresa actualizada  "}).json()["company"] == "Empresa actualizada"
    profile = member.get("/api/session").json()
    assert profile["company"] == "Empresa actualizada"
    assert profile["username"] == "member"
    assert profile["role"] == "viewer"
    assert profile["account_url"] == f"{ISSUER}/account/"
    assert other.get("/api/session").json()["company"] == "Otra empresa"


def test_retired_domain_can_be_reauthorized_with_a_fresh_dns_record(database, monkeypatch):
    owner, other, reader = [signed_in(monkeypatch, name) for name in ("owner", "other", "reader")]
    register(owner, "Empresa")
    register(other, "Otra")
    code = owner.post("/api/team/invitations", json={}).json()["code"]
    assert reader.post("/api/team/join", json={"code": code}).status_code == 200
    definition = {"hostname": "example.com", "authorized": True}
    created = owner.post("/api/web-assets", json=definition).json()
    endpoint = f"/api/web-assets/{created['id']}"
    old_proof = created["challenge"]["value"]

    class Record:
        strings = [old_proof.encode("ascii")]

    monkeypatch.setattr(resolver, "resolve", lambda *_args, **_kwargs: [Record()])
    monkeypatch.setattr(web_adapters, "probe_certificate", lambda name: Finding("TLS", VERIFIED, "Válido", target=name))
    controls = {"mode": "once", "controls": ["C04"]}
    assert owner.post(endpoint + "/verify", json={}).json()["verified_at"]
    prior = owner.post(endpoint + "/selection", json=controls).json()["selection"]["certificate_result"]
    pdf = owner.get(prior["report_url"]).content
    assert pdf.startswith(b"%PDF")

    assert owner.post(endpoint + "/revoke", json={}).json()["revoked_at"]
    duplicate = owner.post("/api/web-assets", json=definition)
    assert duplicate.status_code == 409 and duplicate.json() == {
        "code": "domain_retired", "detail": "The domain is retired. Renew its authorization to restore it.",
    }
    renewal = endpoint + "/reauthorize"
    assert other.post(renewal, json={"authorized": True}).status_code == 404
    assert reader.post(renewal, json={"authorized": True}).status_code == 403
    assert owner.post(renewal, json={"authorized": False}).status_code == 422
    renewed = owner.post(renewal, json={"authorized": True}).json()
    assert renewed["challenge"]["value"] != old_proof
    assert renewed["id"] == created["id"]
    assert renewed["verified_at"] is None
    assert renewed["revoked_at"] is None
    assert renewed["selection"] is None
    assert renewed["certificate_history"] == [prior]
    assert reader.get(prior["report_url"]).content == pdf
    assert owner.post(endpoint + "/verify", json={}).status_code == 409
    assert owner.post(endpoint + "/selection", json=controls).status_code == 409
    Record.strings = [renewed["challenge"]["value"].encode("ascii")]
    assert owner.post(endpoint + "/verify", json={}).json()["verified_at"]
    assert owner.post(endpoint + "/selection", json=controls).status_code == 201


def test_openapi_groups_each_operation_and_labels_pdf_downloads():
    schema = app.openapi()
    registered = {section["name"] for section in schema["tags"]}
    assert registered == {
        "Authentication and Sessions", "Companies and Access", "Verified Domains", "On-Demand Diagnostics",
        "Stores and Inventory", "Inventory Sources", "Internal Operations",
    }
    for operations in schema["paths"].values():
        for operation in operations.values():
            assert len(operation["tags"]) == 1
            assert operation["tags"][0] in registered
    for path in ("/api/auth/login", "/api/auth/callback", "/api/session", "/api/logout"):
        operation, = schema["paths"][path].values()
        assert operation["tags"] == ["Authentication and Sessions"]
    pdf = schema["paths"]["/api/public-diagnostics/{diagnostic_id}/pdf"]["get"]
    assert "application/pdf" in pdf["responses"]["200"]["content"]


def test_api_can_use_another_identity_provider_without_changing_routes(database, monkeypatch):
    original = signed_in(monkeypatch, "same-subject")
    register(original, "Original company")

    class AlternateProvider:
        async def begin(self, flow, callback_url):
            assert callback_url.endswith("/api/auth/callback")
            flow.state["alternate_state"] = "expected"
            return "https://identity.example.test/sign-in"

        async def complete(self, flow):
            assert flow.query["state"] == flow.state.pop("alternate_state")
            return ProviderIdentity("https://identity.example.test", "same-subject", "same-subject")

        async def logout_url(self, return_url):
            assert return_url.endswith("/portal/")
            return "https://identity.example.test/sign-out"

        def account_url(self, issuer):
            assert issuer == "https://identity.example.test"
            return "https://identity.example.test/profile"

    alternate = create_app(AlternateProvider(), service_scope=app.state.service_scope)
    with TestClient(alternate, base_url="http://localhost", follow_redirects=False) as client:
        assert client.get("/api/auth/login").headers["location"] == "https://identity.example.test/sign-in"
        assert client.get("/api/auth/callback", params={"state": "expected"}).status_code == 303
        profile = client.get("/api/session").json()
        assert profile == {
            "username": "same-subject", "company": None, "role": None, "is_staff": False,
            "account_url": "https://identity.example.test/profile",
        }
        register(client, "Independent company")
        assert client.post("/api/logout", json={}).json()["logout_url"] == "https://identity.example.test/sign-out"
        assert client.get("/api/session").status_code == 401

    assert original.get("/api/session").json()["company"] == "Original company"


def test_relink_preserves_company_and_invalidates_the_old_session(database, monkeypatch):
    from coode_portal.infrastructure.persistence.administration import relink_identity

    owner = signed_in(monkeypatch, "old-account")
    register(owner, "Retained company")
    monkeypatch.setattr("coode_portal.infrastructure.persistence.administration.SessionLocal", sessionmaker(database))
    relink_identity(ISSUER, "old-account", "https://alternate.example.test", "replacement-account")
    assert owner.get("/api/session").status_code == 401
    with Session(database) as db:
        account = db.scalar(select(Account).where(Account.subject == "replacement-account"))
        assert account.issuer == "https://alternate.example.test"
        assert db.scalar(select(Company).where(Company.owner_id == account.id)).name == "Retained company"


def test_trace_omits_query_and_credentials_and_correlates_errors(database, caplog):
    client = TestClient(app, base_url="http://localhost")
    response = client.get("/api/session?code=private-callback-value", headers={
        "Authorization": "Bearer private-source-token", "Cookie": "coode_oidc=private-cookie",
        "X-Request-ID": "untrusted-correlation-id",
    })
    assert response.status_code == 401
    record = next(record for record in caplog.records if record.name == "uvicorn.error.coode")
    logged = json.loads(record.getMessage())
    assert logged["request_id"] == response.headers["X-Request-ID"]
    assert logged["problem_code"] == "session_required"
    assert logged["route"] == "/api/session"
    assert logged["status"] == 401 and logged["duration_ms"] >= 0
    for value in ("private-callback-value", "private-source-token", "private-cookie", "untrusted-correlation-id"):
        assert value not in record.getMessage()


def test_openapi_describes_every_json_response_and_pdf_downloads():
    schema = app.openapi()
    json_operations = 0
    pdf_operations = 0
    for operations in schema["paths"].values():
        for operation in operations.values():
            for status, response in operation["responses"].items():
                if status not in {"200", "201"}:
                    continue
                content = response["content"]
                if "application/pdf" in content:
                    pdf_operations += 1
                    continue
                json_schema = content["application/json"]["schema"]
                assert "$ref" in json_schema or json_schema["type"] == "array" and "$ref" in json_schema["items"]
                json_operations += 1
    assert (json_operations, pdf_operations) == (27, 4)
