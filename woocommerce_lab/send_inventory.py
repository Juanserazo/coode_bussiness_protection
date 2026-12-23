"""Send only the active plugin and runtime versions from the local WooCommerce lab."""

import argparse
from datetime import UTC, datetime
from getpass import getpass
from time import monotonic, sleep
from uuid import uuid4

import httpx

SOURCE = "http://127.0.0.1:8082/wp-json/wc/v3/system_status"
PORTAL = "http://127.0.0.1:8766"
HEARTBEAT_SECONDS = 900


def read_versions(client, username, password):
    response = client.get(SOURCE, auth=(username, password))
    response.raise_for_status()
    report = response.json()
    environment = report["environment"]
    return {
        "event_id": str(uuid4()),
        "observed_at": datetime.now(UTC).isoformat(),
        "php_version": environment["php_version"],
        "wordpress_version": environment["wp_version"],
        "woocommerce_version": environment["version"],
        "active_plugins": sorted(
            (
                {"key": plugin["plugin"], "name": plugin["name"], "version": plugin["version"] or None}
                for plugin in report["active_plugins"]
            ),
            key=lambda plugin: plugin["key"],
        ),
    }


def deliver(client, asset_id, token, data):
    response = client.post(
        f"{PORTAL}/api/sources/{asset_id}/woocommerce-inventory",
        headers={"Authorization": f"Bearer {token}"}, json=data,
    )
    response.raise_for_status()
    print(f"Inventory recorded: PHP {data['php_version']}, {len(data['active_plugins'])} active plugin(s).", flush=True)


def inventory_content(data):
    return {key: value for key, value in data.items() if key not in {"event_id", "observed_at"}}


def watch(client, asset_id, token, username, password, interval):
    sent_content = None
    sent_at = 0
    pending = None
    print(f"Checking store {asset_id} every {interval} seconds. Press Ctrl+C to stop.", flush=True)
    while True:
        try:
            if pending is None:
                data = read_versions(client, username, password)
                if inventory_content(data) != sent_content or monotonic() - sent_at >= HEARTBEAT_SECONDS:
                    pending = data
            if pending is not None:
                deliver(client, asset_id, token, pending)
                sent_content = inventory_content(pending)
                sent_at = monotonic()
                pending = None
        except httpx.RequestError:
            print("Source or portal unavailable. Retrying on the next check.", flush=True)
        except httpx.HTTPStatusError as error:
            if error.response.status_code not in (429, 502, 503, 504):
                raise
            print("Source or portal temporarily unavailable. Retrying on the next check.", flush=True)
        sleep(interval)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("asset_id", type=int, help="Store identifier shown in the COODE portal")
    parser.add_argument("--watch", action="store_true", help="Keep checking the local shop")
    parser.add_argument("--interval", type=int, default=60, help="Seconds between checks in watch mode")
    args = parser.parse_args()
    if args.asset_id < 1:
        parser.error("The store identifier must be positive.")
    if args.interval < 5:
        parser.error("The interval must be at least five seconds.")
    username = input("WordPress username: ").strip()
    password = getpass("WordPress lab application password: ").strip()
    token = getpass("COODE inventory source key: ").strip()
    if not all((username, password, token)):
        parser.error("The WordPress username, application password, and COODE source key are required.")
    try:
        with httpx.Client(timeout=15, trust_env=False) as client:
            if args.watch:
                watch(client, args.asset_id, token, username, password, args.interval)
            else:
                deliver(client, args.asset_id, token, read_versions(client, username, password))
    except KeyboardInterrupt:
        print("\nInventory watcher stopped.")
    except httpx.HTTPStatusError as error:
        status = error.response.status_code
        host = error.request.url.port
        parser.exit(1, f"Inventory request to local port {host} returned HTTP {status}.\n")
    except (httpx.RequestError, KeyError, TypeError, ValueError):
        parser.exit(1, "Could not read or send the WooCommerce inventory. Check both services and retry.\n")


if __name__ == "__main__":
    main()
