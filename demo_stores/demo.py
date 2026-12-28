"""Seed, remediate, and verify the three fictional demo stores (notice COODE-DEMO-001).

Companies and store connections go through the application services, because the portal
only exposes them to signed-in browsers. Inventory goes through the public HTTP API.
"""
import argparse
import io
import json
import os
import sys
from datetime import UTC, datetime
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

import httpx  # noqa: E402
from pypdf import PdfReader  # noqa: E402

from coode_portal.application.problems import ServiceProblem  # noqa: E402
from coode_portal.domain.accounts import Actor, ProviderIdentity  # noqa: E402
from coode_portal.domain.inventory import COMPONENT  # noqa: E402
from coode_portal.domain.tokens import source_digest  # noqa: E402
from coode_portal.infrastructure.bootstrap import service_scope  # noqa: E402
from coode_portal.infrastructure.oidc_provider import ISSUER  # noqa: E402
from coode_portal.infrastructure.persistence.access import SqlAccounts  # noqa: E402
from coode_portal.infrastructure.persistence.administration import list_accounts  # noqa: E402
from coode_portal.infrastructure.persistence.database import SessionLocal  # noqa: E402

# Synthetic owners. No provider serves this issuer, so nobody can sign in as them.
DEMO_ISSUER = "https://demo.example.com"
RUNTIME = Path(os.getenv("DEMO_RUNTIME_DIR") or HERE / ".runtime").resolve()
STATE = RUNTIME / "state.json"
PDF_DIR = RUNTIME / "pdf"
STORES = json.loads((HERE / "stores.json").read_text(encoding="utf-8"))


class DemoError(Exception):
    pass


def check(condition, message):
    if not condition:
        raise DemoError(message)
    print(f"  ok  {message}")


def load_state():
    return json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {}


def save_state(state):
    RUNTIME.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(state, indent=2), encoding="utf-8")


def actor_for(issuer, subject, username):
    with SessionLocal() as db:
        return SqlAccounts(db).resolve_identity(ProviderIdentity(issuer, subject, username))


def owner_of(entry) -> Actor:
    return actor_for(entry["issuer"], entry["subject"], entry["username"])


def portal_identity(username):
    """Find the account created by signing in to the portal once."""
    matches = [
        (issuer, subject, name) for _, name, _, issuer, subject in list_accounts()
        if issuer == ISSUER and name.lower() == username.lower()
    ]
    if len(matches) != 1:
        raise DemoError(f"Sign in to the portal once as '{username}' (without creating a company), then seed again.")
    return matches[0]


def is_current(entry):
    """A saved entry is stale when the database was reset after it was written."""
    with service_scope(None) as services:
        return services.stores.repo.authorized_source(entry["asset_id"], source_digest(entry["token"]))


def reading(store, sequence, version):
    return {
        "event_id": str(uuid5(NAMESPACE_URL, f"{DEMO_ISSUER}/{store['store']}/reading-{sequence}")),
        "observed_at": datetime.now(UTC).isoformat(),
        "component": COMPONENT,
        "version": version,
    }


def send(api, entry, body, token=None):
    return httpx.post(
        f"{api}/api/sources/{entry['asset_id']}/inventory", json=body,
        headers={"Authorization": f"Bearer {token or entry['token']}"}, timeout=30,
    )


def deliver(api, store, entry, name):
    response = send(api, entry, entry["readings"][name])
    if response.status_code not in (200, 201):
        raise DemoError(f"Inventory for {store['store']} was rejected ({response.status_code}): {response.text}")
    result = response.json()
    entry["observations"][name] = result["observation"]
    delivery = "recorded" if response.status_code == 201 else "already recorded"
    print(f"{store['store']}: {result['status']} ({delivery}, observation {result['observation']})")


def save_pdf(entry, observation_id, filename):
    with service_scope(None) as services:
        content = services.stores.pdf(owner_of(entry), observation_id)
    PDF_DIR.mkdir(parents=True, exist_ok=True)
    (PDF_DIR / filename).write_bytes(content)
    print(f"PDF saved: {PDF_DIR / filename}")


def connect_store(store, portal_user):
    if portal_user:
        issuer, subject, username = portal_identity(portal_user)
    else:
        issuer, subject = DEMO_ISSUER, f"owner-{store['key']}"
        username = subject
    actor = actor_for(issuer, subject, username)
    with service_scope(None) as services:
        company = services.auth.companies.find_company(actor)
        if company is None:
            services.companies.register(actor, store["company"])
        elif company.name != store["company"] or services.stores.list_for(actor):
            raise DemoError(f"'{username}' already has data that this run cannot reuse. Reset the database (see README).")
        asset_id, token = services.stores.connect(actor, store["store"], "", True)
    return {
        "issuer": issuer, "subject": subject, "username": username,
        "asset_id": asset_id, "token": token, "readings": {}, "observations": {},
    }


def seed(api, portal_user):
    state = load_state()
    if state and not all(is_current(entry) for entry in state.values()):
        print("The database was reset. Discarding the previous runtime state.")
        state = {}
    if not state:
        for stale in PDF_DIR.glob("tienda-*.pdf"):
            stale.unlink()
    elif portal_user and "a" in state and state["a"]["username"].lower() != portal_user.lower():
        raise DemoError("Store A already has a different owner. Reset the database to change it.")

    for store in STORES:
        key = store["key"]
        if key not in state:
            state[key] = connect_store(store, portal_user if key == "a" else None)
            save_state(state)
        entry = state[key]
        entry["readings"].setdefault("first", reading(store, 1, store["version"]))
        save_state(state)
        deliver(api, store, entry, "first")
        save_state(state)
    save_pdf(state["a"], state["a"]["observations"]["first"], "tienda-a-antes.pdf")


def seeded_state():
    state = load_state()
    if not all(state.get(store["key"], {}).get("observations", {}).get("first") for store in STORES):
        raise DemoError("Run 'seed' first.")
    if not all(is_current(entry) for entry in state.values()):
        raise DemoError("The database was reset after the last seed. Run 'seed' again.")
    return state


def close_a(api):
    state = seeded_state()
    store, entry = STORES[0], state["a"]
    entry["readings"].setdefault("followup", reading(store, 2, store["followup_version"]))
    save_state(state)
    deliver(api, store, entry, "followup")
    save_state(state)
    save_pdf(entry, entry["observations"]["followup"], "tienda-a-despues.pdf")


def pdf_text(filename):
    pages = PdfReader(io.BytesIO((PDF_DIR / filename).read_bytes())).pages
    return " ".join(" ".join(page.extract_text() for page in pages).split())


def is_hidden(call):
    try:
        call()
    except ServiceProblem:
        return True
    return False


def verify(api):
    state = seeded_state()
    closed = "followup" in state["a"]["observations"]
    for store in STORES:
        entry = state[store["key"]]
        with service_scope(None) as services:
            detail = services.stores.detail(owner_of(entry), entry["asset_id"])
        latest, alerts = detail["latest"], detail["alerts"]
        expected, alert_count = store["expected_status"], int(store["key"] == "a")
        if store["key"] == "a" and closed:
            expected = "discarded"
        check(detail["company"] == store["company"], f"{store['store']} belongs to {store['company']}")
        check(latest["status"] == expected, f"{store['store']} is {expected}")
        check(len(alerts) == alert_count, f"{store['store']} has {alert_count} case(s)")
        if alerts:
            expected_close = store["followup_version"] if closed else None
            check(alerts[0]["closed_version"] == expected_close, f"case A is {'closed' if closed else 'open'}")
        if latest["expired"]:
            print(f"  note: the last reading of {store['store']} is older than 24 h")

    a, b = state["a"], state["b"]
    outsider = owner_of(b)
    with service_scope(None) as services:
        check(is_hidden(lambda: services.stores.detail(outsider, a["asset_id"])), "company B cannot read store A")
        check(
            is_hidden(lambda: services.stores.pdf(outsider, a["observations"]["first"])),
            "company B cannot download the PDF of store A",
        )
    rejected = send(api, a, a["readings"]["first"], token=b["token"]).status_code
    check(rejected == 401, "the source key of store B cannot write to store A")

    check("Aviso abierto para revisión" in pdf_text("tienda-a-antes.pdf"), "first PDF of A shows the open case")
    if closed:
        check(
            "Corrección verificada en una nueva lectura" in pdf_text("tienda-a-despues.pdf"),
            "second PDF of A shows the verified correction",
        )
    print("All checks passed." + ("" if closed else " Case A is still open: run 'close-a'."))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--api", default=os.getenv("DEMO_API_URL", "http://127.0.0.1:8766"), help="API base URL")
    commands = parser.add_subparsers(dest="command", required=True)
    seeding = commands.add_parser("seed", help="create the three companies and send their first inventory")
    seeding.add_argument("--portal-user", help="give store A to this signed-in portal account")
    commands.add_parser("close-a", help="send the corrected reading of store A and save the new PDF")
    commands.add_parser("verify", help="check statuses, the case of store A, isolation, and PDFs")
    args = parser.parse_args()

    # Never write demo companies into the development database by accident.
    if not os.getenv("COODE_DATABASE_URL"):
        parser.error("Set COODE_DATABASE_URL to the database used by the demo API (see README).")
    api = args.api.rstrip("/")
    try:
        if args.command == "seed":
            seed(api, args.portal_user)
        elif args.command == "close-a":
            close_a(api)
        else:
            verify(api)
    except (DemoError, ServiceProblem, httpx.HTTPError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
