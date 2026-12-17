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

## Project layout

| Path | Purpose |
|---|---|
| `entrypoint.py` | Orchestrator for the console menu, diagnostics, and follow-up reports. |
| `coode_diagnostic.py` | CLI entry point for the Base diagnostic. |
| `coode_protection/` | Shared finding model, DNS and web checks, orchestration, and report generation. |
| `scripts/` | Internal tools. Run them from the project root with `python -m scripts.module_name`. |
| `tests/` | Automated tests with simulated network responses. |
| `reports/` | Local PDF and JSON output. Override the directory with `--output`. |

New tools can reuse `run_diagnostic` from `coode_protection.diagnostic` and `write_reports` from `coode_protection.reports`. Git ignores local reports, virtual environments, caches, and PyCharm project settings.

## Running the tests

The development environment includes pytest. The suite covers all five controls, the CLI, and the report formats with simulated network responses.

```sh
uv sync --locked --python 3.12
uv run --locked pytest -v
```

Use `example.com` for a separate live test. Check the statuses in the report to see which network checks completed.
