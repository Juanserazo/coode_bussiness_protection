# COODE BUSSINES PROTECTION

COODE BUSSINES PROTECTION is a managed cybersecurity project for small and midsize businesses in Colombia and Mexico. The MVP is a read-only Python CLI that assesses an authorized domain's email and website configuration and produces PDF and JSON reports.

## Installation

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and open PowerShell, Git Bash, or Bash on Linux, macOS, or WSL at the project root. Use Python 3.12, the version tested for this project. uv creates the virtual environment automatically.

```sh
uv sync --locked --python 3.12 --no-dev
```

`pyproject.toml` declares the dependencies. `uv.lock` records the resolved versions, including transitive dependencies. Commit both files when dependencies change.

PowerShell and Git Bash can share the Windows `.venv`. If you also use the same checkout from WSL, run `export UV_PROJECT_ENVIRONMENT=.venv-wsl` in the WSL shell before running `uv sync` or `uv run`. When configuring PyCharm, select `.venv\Scripts\python.exe` on Windows or `.venv/bin/python` on Linux and macOS. For the separate WSL environment, use `.venv-wsl/bin/python`.

## Console menu and commands

From the project root, use the same commands in Windows PowerShell, Git Bash, and Bash on Linux, macOS, or WSL.

```sh
uv run --locked --no-dev python entrypoint.py
```

Running `entrypoint.py` with no arguments opens the English console menu. Select **1** to enter a domain and website for the diagnostic, or **2** to compare two saved PDF or JSON diagnostic reports. In the second option, enter a PDF output path to save a follow-up report or press Enter to display the comparison in the console. Select **3** to manage a 30-day pilot or **0** to exit. You can also open the menu explicitly with `entrypoint.py menu`.

In PyCharm, run `entrypoint.py` with no script parameters, select the project's virtual environment, and set the working directory to the project root.

## Running the diagnostic

```sh
uv run --locked --no-dev python entrypoint.py diagnose example.com --output reports
uv run --locked --no-dev python entrypoint.py diagnose example.com --web-host www.example.com --output reports
uv run --locked --no-dev python entrypoint.py diagnose --interactive
```

In guided mode, press Enter to accept `example.com` as the email domain. Press Enter again to use the same name for TLS and HTTPS. Only assess domains you are authorized to test.

The standalone `coode_diagnostic.py` entry point remains available with the same arguments.

| Argument | Purpose |
|---|---|
| `DOMAIN` | DNS name for the email checks. Enter a hostname without a scheme, path, or port. |
| `--interactive` | Prompts for any missing domain or website name. |
| `--web-host` | DNS name for TLS and HTTPS. Defaults to the email domain in noninteractive mode. |
| `--output` | Output directory. Defaults to `reports/`. |
| `--timeout` | Timeout in seconds for queries and connections. Defaults to 5. It must be greater than 0 and no greater than 60. |

## Checks

| Control | Evidence |
|---|---|
| MX | Published mail servers or a null MX record indicating that the domain does not accept email. |
| SPF | Published SPF policy and whether multiple policies are present. |
| DMARC | Published DMARC policy and its `p` value. For example, `p=none` is flagged for review. |
| TLS | Certificate trust, hostname match, and expiration. A valid certificate expiring within 30 days is flagged for review. |
| HTTPS | First HTTP status from the website root. Redirect targets are outside the scope of the check. |

The DNS checks use `dnspython`. The web checks use `httpx` and Python's `ssl` and `socket` modules.

## Reading the reports

Each run creates a portrait PDF and a JSON file named after the email domain and a UTC timestamp. The PDF starts with a status summary and, when applicable, up to three priority actions. It lists the evidence for each email and web check in Spanish. It includes suggested actions and verification steps where applicable. The JSON retains the existing fields and status values. Each finding also includes `control_id`, `objetivo` (the name or URL that was checked), and `codigo_motivo` (a stable code for the outcome). DNS evidence distinguishes a missing DNS name, a missing record, a malformed policy version or DMARC disposition, and an inconclusive query.

| Status in the report | Meaning |
|---|---|
| `verificado` | The check obtained evidence that met its criteria. |
| `requiere revisión` | The check found a condition to review with the administrator. |
| `no verificado` | The query or connection could not complete. See the evidence for details. |

The report reflects public DNS records and the website response observed at the time of the run.

## Comparing saved reports

Run the comparison from the project root with the older diagnostic report first. Use two PDFs, two JSON files, or one of each. PDF inputs must be diagnostic reports generated with the embedded data. For earlier PDFs, select their companion JSON files.

New diagnostic PDFs include the complete report JSON as an attachment. The final QR code stores the compressed JSON when it fits the report's QR size limit. For larger reports, the QR stores a SHA-256 fingerprint of the attached JSON. The comparison reads the embedded file directly.

```sh
uv run --locked --no-dev python entrypoint.py compare reports/baseline.pdf reports/current.pdf --pdf reports/follow-up.pdf
```

The same comparison can also run with JSON inputs and show the results in the console:

```sh
uv run --locked --no-dev python entrypoint.py compare reports/baseline.json reports/current.json
```

The comparison runs offline and accepts older diagnostic JSON files. Both reports must use the same email domain. If the web hosts differ, TLS and HTTPS remain pending, while the email controls are still compared. The output shows new, resolved, changed, unchanged, and pending findings. A missing or unverified current observation remains pending.

To save a portrait follow-up PDF, add `--pdf` with a new output path. The PDF includes the dates of both runs, a change summary, priority next steps, and the evidence before and after.

```sh
uv run --locked --no-dev python entrypoint.py compare reports/baseline.json reports/current.json --pdf reports/follow-up.pdf
```

## Running a 30-day pilot

Start with a saved JSON generated by `diagnose` for the authorized email domain and website.
In PyCharm, run `entrypoint.py` and choose **3. Remediation tracking (30-day pilot)** to create the case, assign actions, record corrections and diagnostics, or export the PDF. From a shell, the same operations are available under `remediation`:

```sh
uv run --locked --no-dev python entrypoint.py remediation start reports/pilots/example-com.json reports/baseline.json
uv run --locked --no-dev python entrypoint.py remediation action add reports/pilots/example-com.json dmarc --owner "Email administrator" --due 2027-01-31
uv run --locked --no-dev python entrypoint.py remediation action ready reports/pilots/example-com.json dmarc
uv run --locked --no-dev python entrypoint.py remediation check reports/pilots/example-com.json reports/recheck.json
uv run --locked --no-dev python entrypoint.py remediation report reports/pilots/example-com.json --pdf reports/pilots/example-com-follow-up.pdf
```

- **Day 0.** Keep the first diagnosis as the baseline. Choose the priority controls to assign and enter a responsible person and due date. Replace the example due date with the date agreed for your pilot. Use `--description` to record the agreed action or use the suggestion from the diagnostic.
- **Days 7 and 14.** Mark an applied correction as ready when the owner confirms it, then run `diagnose` again and record the new JSON with `remediation check`. The case stores a copy of the observations with their timestamps. Use `--at` with an ISO 8601 timestamp and timezone to record a past correction or simulate one. A check must postdate the correction and verify the same control and target. An inconclusive check leaves the action pending. A finding that returns after verification reopens the action.
- **Day 30.** Run and record a fresh diagnosis. `remediation report` compares it with the baseline. The PDF includes the agreed actions, owners, due dates, and evidence. The report indicates whether the latest diagnosis reached the 30-day milestone. Omit `--pdf` to see the action summary in the console, or choose a new output filename to keep previous PDFs.

Use a later JSON from the same email domain and website for every check. Cases under `reports/pilots/` are excluded from Git. The analyst starts each review manually; the pilot keeps the diagnostic history and calculates the action status.

## Seguridad 360 local portal

The portal uses FastAPI, SQLAlchemy and Alembic. Keycloak handles registration and sign-in via OpenID Connect with Authorization Code and PKCE. The [Astro frontend repository](https://github.com/Juanserazo/coode-bussines-protection-landing) provides the landing page, the customer portal and the COODE operations console. Use frontend and backend revisions that both include the WooCommerce lab changes to demonstrate that flow.

### Start the services

Install Python 3.12, `uv`, Docker with Compose, and the Node.js version required by the frontend repository. Clone both repositories and open a terminal in the backend root. On Windows, start Docker Desktop before running Compose.

| Component | Local URL | How it starts |
| --- | --- | --- |
| Keycloak | `http://localhost:8080` | Backend repository, `compose.keycloak.yml`. |
| FastAPI | `http://127.0.0.1:8766` | Uvicorn, with the portal database migrated first. |
| Astro | `http://localhost:4321` | Frontend repository, in a separate terminal. |
| WooCommerce lab | `http://127.0.0.1:8082` | Optional, see the [WooCommerce lab guide](woocommerce_lab/README.md). |

**Backend in Windows PowerShell**

```powershell
docker compose -f compose.keycloak.yml up -d
uv sync --locked --python 3.12

New-Item -ItemType Directory -Force 'demo_stores/.runtime/portal-local' | Out-Null
$env:COODE_DATABASE_URL = 'sqlite:///demo_stores/.runtime/portal-local/portal.sqlite3'

uv run --locked alembic upgrade head
uv run --locked alembic current
uv run --locked python -m uvicorn coode_portal.asgi:app --host 127.0.0.1 --port 8766
```

**Backend in Bash (Linux, macOS, WSL or Git Bash)**

```bash
docker compose -f compose.keycloak.yml up -d
uv sync --locked --python 3.12

mkdir -p demo_stores/.runtime/portal-local
export COODE_DATABASE_URL=sqlite:///demo_stores/.runtime/portal-local/portal.sqlite3

uv run --locked alembic upgrade head
uv run --locked alembic current
uv run --locked python -m uvicorn coode_portal.asgi:app --host 127.0.0.1 --port 8766
```

Keep `COODE_DATABASE_URL` consistent in Uvicorn, Alembic and the operator commands. Run them with the backend repository root as the working directory. The isolated example keeps prior test data when you restart it. Use a new subdirectory for a clean run. When the variable is unset, FastAPI and Alembic default to `.portal-fastapi.sqlite3` in the backend root. After the lab migrations, `alembic current` should report `c3a1e5db8472 (head)`.

**PyCharm.** Select the backend `.venv` interpreter. Create a Python configuration with module `uvicorn`, parameters `coode_portal.asgi:app --host 127.0.0.1 --port 8766` and the backend root as the working directory. Set the same database explicitly in **Environment variables**, for example `PYTHONUNBUFFERED=1;COODE_DATABASE_URL=sqlite:///demo_stores/.runtime/portal-local/portal.sqlite3`. Run Alembic with that setting before starting the API. If the virtual environment is already synced and `uv` is unavailable in PowerShell, use `.\.venv\Scripts\python.exe -m alembic upgrade head`.

If Docker is unavailable, install a supported Java release and use the Keycloak distribution. Copy `keycloak/coode-realm.json` into the distribution's `data/import/` directory, then run `bin/kc.bat start-dev --import-realm --http-host=127.0.0.1 --hostname=http://localhost:8080` on Windows.

**Frontend.** In a separate terminal at the Astro repository root, run `npm.cmd ci --include=dev` and `npm.cmd run dev` in Windows PowerShell. In Bash, use `npm ci --include=dev` and `npm run dev`. Astro proxies `/api` to `http://127.0.0.1:8766` by default. Open [the customer portal](http://localhost:4321/portal/) using `localhost:4321`, since that host and port match the callback in the local Keycloak realm.

After signing in, create a company or join an existing one with a single-use invitation. The owner can issue 48-hour invitations, cancel unused invitations, and revoke read-only access. Each account belongs to one company in this version.

### Choose a store demonstration

| Flow | What it proves | Instructions |
| --- | --- | --- |
| WooCommerce lab | Read the real PHP, WordPress and WooCommerce versions and active plugins from a local store. Poll for inventory changes and generate a PDF for a fictional notice. | [Connect the WooCommerce lab and run the collector](woocommerce_lab/README.md). |
| Santiago's three stores | Send simulated readings to the existing API, reproduce the three outcomes and verify the case A closure with the before-and-after PDFs. | [Run the three-store demo](demo_stores/README.md). |
| Portal-only case A | Open **Tiendas**, connect a store with **Tienda A · pendiente de corrección**, open its first PDF, and choose **Simular actualización de la fuente**. The second reading closes the case and produces another PDF. | Use a company owner in the local portal. |

The WooCommerce collector can run every 15 seconds for a live demo. It runs while its terminal is open. A plugin change updates the inventory and the chart. The trial notice evaluates the WooCommerce version, so toggling an unrelated plugin does not close an example case. Use the case A flow to demonstrate a verified closure. Registering or revising a bulletin to trigger reevaluation, and demonstrating the provider patch evidence for store B, remain separate P0 work.

### Stop or restart the local suite

Press **Ctrl+C** in the collector, Astro and Uvicorn terminals, or stop Uvicorn from PyCharm. Run `docker compose -f compose.keycloak.yml stop` to stop the local Keycloak service. If you started the WooCommerce lab, run `docker compose --env-file woocommerce_lab/.env -f woocommerce_lab/compose.yaml stop`. Starting them again with the same settings keeps the WordPress installation and Keycloak identities. To reset only the portal, point both Alembic and FastAPI at a new SQLite file and apply the migrations. Keep prior databases and Docker volumes if you still need the data.

### Run a public diagnostic from the portal

In **Diagnóstico puntual**, sign in as a company owner, enter a domain such as example.com, optionally enter a different web hostname, and select MX, SPF, DMARC, TLS, or HTTPS. Select **Ejecutar diagnóstico**. This read-only run uses a public DNS resolver and public web addresses. It does not require a DNS proof. Each run stores the selected findings and a single portrait PDF with the same embedded JSON used by the CLI comparison. The company's read-only members can view its saved diagnostics and PDFs.

### Manage your company and domains

Users can see their username and company role in **Mi cuenta**. **Gestionar acceso en Keycloak** opens the identity provider's account console. **Empresa** contains a separate company profile and the owner's membership controls. The owner can update the company name there. In **Dominios**, use **Gestionar autorización** and **Retirar dominio** to remove a domain from the active list while retaining its reports. To restore the asset, open **Dominios retirados** and choose **Volver a autorizar**. The portal issues a fresh TXT value and requires verification before any scoped review.

### Verify an asset for a scoped review

In **Activos de mi empresa**, add an authorized hostname. Publish the displayed TXT value at the displayed DNS name and choose **Verificar DNS**. Once verified, choose controls and a mode, review the selection, and confirm it. Select **Certificado y vigencia** and **Una vez**, then confirm the scope to run C04. The portal stores the TLS finding and its PDF together and shows the result to the company and the COODE console. An inconclusive connection still produces evidence and a PDF. The public diagnostic supports the five Base controls. Scheduled monitoring remains pending. The C35 store demo runs separately.

The portal uses a small ports-and-adapters design for C04. FastAPI authenticates and scopes the request, and SQLAlchemy saves the observation and PDF. The certificate use case takes the TLS probe, clock, and PDF renderer as dependencies. Its network adapter connects to a resolved public address while keeping the original hostname for certificate validation. The CLI and portal reuse the same TLS check and portrait layout.

### Enable the local COODE operations console

[The COODE console](http://localhost:4321/operacion/) requires a separate internal account. Use a separate browser profile or private window, sign in once with a second Keycloak identity through the customer portal and leave the registration screen without creating or joining a company. In a terminal using the same `COODE_DATABASE_URL` as FastAPI, look up that identity and use its issuer and subject to grant access.

```sh
uv run --locked python -m coode_portal.admin list-accounts
uv run --locked python -m coode_portal.admin grant-operator http://localhost:8080/realms/coode <subject>
```

Reload the console with the operator session to see the registered companies, stores, domains and open cases. The customer session remains scoped to its own company. The final value on each row of `list-accounts` is the subject. Replace `<subject>` with the value for the second account before running the command.

### Import data from the previous portal

Stop the previous portal before importing. The importer reads `.portal.sqlite3` in read-only mode and copies into an empty database after `alembic upgrade head`. The default new file is `.portal-fastapi.sqlite3`. It preserves company and asset identifiers, observations, alerts, and the original PDF bytes. It leaves legacy credentials and sessions behind.

```sh
uv run --locked python -m coode_portal.admin import-django .portal.sqlite3
```

After the owner signs in once with Keycloak, use `list-accounts` to identify the legacy username and the verified Keycloak subject. Link those accounts only after validating who owns the existing company.

```sh
uv run --locked python -m coode_portal.admin link-account <legacy-username> http://localhost:8080/realms/coode <subject>
```

The owner signs out and back in to access the imported company. A matching username alone never grants access to imported data.

For a hosted frontend, proxy `/api` to FastAPI and set `COODE_WEB_ORIGIN`, `COODE_OIDC_ISSUER`, `COODE_OIDC_CLIENT_ID`, `COODE_OIDC_CLIENT_SECRET` for a confidential client, `COODE_PORTAL_HOSTS`, `COODE_PORTAL_SECRET_KEY` and `COODE_DATABASE_URL` as appropriate. Use a deployed Keycloak realm with the exact production callback and logout URLs, not the development realm.

## API documentation

Open [Swagger UI](http://localhost:8766/api/docs) or [the OpenAPI schema](http://localhost:8766/api/openapi.json). Routes are grouped by account and session, company access, verified domains, public diagnostics, stores, inventory sources, and internal operations. Sign in to the portal on the same hostname first to try session-protected endpoints from Swagger. Inventory sources use their own credentials.

API documentation and error details are in English. The portal uses stable error codes to render Spanish messages. Customer evidence and PDFs retain their Spanish wording and the diagnostic JSON format used by the CLI comparison.

The FastAPI routers in coode_portal/infrastructure/http/routes expose the existing API contract. The composition root in coode_portal/api.py selects the identity adapter, and coode_portal/infrastructure/bootstrap.py wires request-scoped application services.

### Backend architecture

- coode_portal/domain contains framework-free account identities, domain rules, and the C35 inventory evaluation.
- coode_portal/application coordinates use cases for authentication, companies, domains, diagnostics, stores, and operations. Repository and provider interfaces are declared alongside their consumers.
- coode_portal/infrastructure contains the inbound FastAPI adapter and the outbound SQLAlchemy, OIDC, DNS, web, and PDF adapters. The command-line diagnostic and the portal reuse the same checks and report rendering.

### Switching the sign-in provider

For a compatible OpenID Connect provider, configure COODE_OIDC_ISSUER, COODE_OIDC_CLIENT_ID, COODE_OIDC_CLIENT_SECRET when required, and COODE_OIDC_TOKEN_AUTH_METHOD when the provider uses a different client authentication method. Set COODE_OIDC_ACCOUNT_URL if the provider exposes an account console. Register the existing callback path /api/auth/callback and the portal's post-logout location in the provider. For a different protocol, implement the IdentityProvider port in coode_portal/application/identity.py and supply the adapter to create_app.

Accounts are scoped by issuer and subject. An account from a different provider starts without company access, even if its username matches an existing account. To retain a company's existing account, verify the replacement identity and use python -m coode_portal.admin relink-identity with the old issuer, old subject, new issuer, and new subject, before the replacement identity is linked to another local account. This retains the local account ID and invalidates sessions bound to the old identity.

### Tracing requests

The API adds a new X-Request-ID header to each response and writes a JSON completion event. Keep that header when reporting a failed operation. The event records the endpoint template, operation, HTTP status, duration, and available local actor and resource IDs. Diagnostic events include the number of checks and how many need attention. The logs omit bodies, credentials, cookies, query parameters, TXT values, and diagnostic evidence. Start Uvicorn with --no-access-log to use only the application request logs.

### Portal browser integration

The landing workflow runs the browser suite on desktop and mobile with deterministic API fixtures. The backend **Portal Browser Integration** workflow runs the same portal suite against FastAPI and an isolated SQLite database, using a test identity provider and simulated DNS and network responses. Run it manually with a landing ref that contains the portal suite, or set the PORTAL_E2E_FRONTEND_REF repository variable to run it on pull requests.
The integration server lives under tests and creates a new database on each start. It serves an Astro build created with PUBLIC_PORTAL_ENABLED=true and generates real PDFs through the production renderer.

## Project layout

| Path | Purpose |
|---|---|
| `entrypoint.py` | Orchestrator for the console menu, diagnostics, and follow-up reports. |
| `coode_diagnostic.py` | CLI entry point for the Base diagnostic. |
| `coode_protection/` | Shared finding model, DNS and web checks, orchestration, and report generation. |
| `coode_portal/` | FastAPI application, use cases, identity, persistence, and portal reports. |
| `alembic/` | Portal database migrations. |
| `demo_stores/` | Santiago's reproducible three-store scenario with synthetic readings. |
| `woocommerce_lab/` | Local WooCommerce shop and inventory collector. |
| `scripts/` | Internal tools. Run them from the project root with `python -m scripts.module_name`. |
| `tests/` | Automated tests with simulated network responses. |
| `reports/` | Local PDF and JSON output. Override the directory with `--output`. |

New tools can reuse `run_diagnostic` from `coode_protection.diagnostic` and `write_reports` from `coode_protection.reports`. Git ignores local reports, virtual environments, caches, and PyCharm project settings.

## Running the tests

The development environment includes pytest. The suite covers all five controls, the CLI, and the report formats with simulated network responses.

```sh
uv sync --locked --python 3.12
uv run --locked pytest -v
uv run --locked ruff check .
```

Use `example.com` for a separate live test. Check the statuses in the report to see which network checks completed.
