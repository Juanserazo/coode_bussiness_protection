"""Command and menu for tracking remediation during a pilot."""

import argparse
from datetime import date, datetime, timezone
from pathlib import Path

from coode_protection.comparison import compare_snapshots
from coode_protection.follow_up_pdf import render_follow_up
from coode_protection.remediation_tracking import Pilot, timestamp


COMMAND = "remediation"


def add_arguments(parser: argparse.ArgumentParser) -> None:
    commands = parser.add_subparsers(dest="operation", required=True)
    start = commands.add_parser("start", help="crear el expediente desde un diagnóstico base")
    start.add_argument("case", type=Path, metavar="EXPEDIENTE")
    start.add_argument("baseline", type=Path, metavar="JSON_BASE")

    action = commands.add_parser("action", help="asignar una acción o registrar su corrección")
    actions = action.add_subparsers(dest="action", required=True)
    add = actions.add_parser("add", help="asignar un hallazgo a un responsable")
    ready = actions.add_parser("ready", help="marcar una corrección para verificar")
    for command in (add, ready):
        command.add_argument("case", type=Path, metavar="EXPEDIENTE")
        command.add_argument("control", type=str.lower, metavar="CONTROL")
    add.add_argument("--owner", required=True, help="responsable")
    add.add_argument("--due", type=date.fromisoformat, required=True, metavar="AAAA-MM-DD")
    add.add_argument("--description", default="", help="acción acordada; por defecto usa la sugerencia del diagnóstico")
    ready.add_argument("--at", type=timestamp, help="fecha ISO 8601 con zona horaria; por defecto usa la hora actual")

    check = commands.add_parser("check", help="registrar un diagnóstico posterior")
    check.add_argument("case", type=Path, metavar="EXPEDIENTE")
    check.add_argument("diagnostic", type=Path, metavar="JSON_ACTUAL")

    report = commands.add_parser("report", help="mostrar el avance y exportar un PDF opcional")
    report.add_argument("case", type=Path, metavar="EXPEDIENTE")
    report.add_argument("--pdf", type=Path, help="ruta nueva para el PDF")


def _report(case: Path, pdf: Path | None) -> None:
    pilot = Pilot.load(case)
    metadata, actions = pilot.summary()
    history = pilot.history
    baseline, current = history[0], history[-1]
    if pdf is not None:
        if pdf.suffix.lower() != ".pdf":
            raise ValueError("La ruta de salida debe terminar en .pdf.")
        content = render_follow_up(
            baseline, current, compare_snapshots(baseline, current),
            pilot_metadata=metadata, pilot_actions=actions,
        )
        pdf.parent.mkdir(parents=True, exist_ok=True)
        with pdf.open("xb") as file:
            file.write(content)
    print(f"Piloto para {current.domain} | {current.web_host}")
    for label, value in [
        ("Diagnóstico base", baseline.timestamp.isoformat()),
        ("Último diagnóstico", current.timestamp.isoformat()),
        *metadata,
    ]:
        print(f"{label}: {value}")
    if not actions:
        print("No hay acciones registradas.")
    for heading, detail in actions:
        print(f"\n{heading}\n  {detail}")
    if pdf is not None:
        print(f"\nPDF del piloto: {pdf}")


def run(args: argparse.Namespace, parser: argparse.ArgumentParser) -> None:
    try:
        if args.case.suffix.lower() != ".json":
            raise ValueError("La ruta del expediente debe terminar en .json.")
        if args.operation == "report":
            _report(args.case, args.pdf)
            return
        if args.operation == "start":
            Pilot.start(args.case, args.baseline)
        else:
            with Pilot.edit(args.case) as pilot:
                if args.operation == "check":
                    pilot.record(args.diagnostic)
                elif args.action == "add":
                    pilot.add_action(args.control, args.owner, args.due, args.description)
                else:
                    pilot.mark_ready(args.control, args.at or datetime.now(timezone.utc))
        print(f"Expediente guardado: {args.case}")
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.error(str(error))


def menu_arguments(read_path) -> list[str]:
    print("\nRemediation tracking")
    print("1. Create a case from a baseline diagnostic")
    print("2. Assign an action")
    print("3. Mark a remediation action as ready for verification")
    print("4. Record a new diagnostic")
    print("5. View progress or export a PDF")
    print("0. Return to the main menu")
    choice = input("Choose a remediation option: ").strip()
    if choice == "0":
        return []
    if choice not in {"1", "2", "3", "4", "5"}:
        raise ValueError("Invalid remediation option.")

    case = read_path("Case JSON path (for example, reports/pilots/example-com.json): ")
    if choice == "1":
        return [COMMAND, "start", "--", case, read_path("Baseline diagnostic JSON path: ")]
    if choice == "4":
        return [COMMAND, "check", "--", case, read_path("New diagnostic JSON path: ")]
    if choice == "5":
        pdf = read_path("Output PDF path (press Enter for console output only): ", optional=True)
        options = [f"--pdf={pdf}"] if pdf else []
        return [COMMAND, "report", *options, "--", case]

    control = input("Control (MX, SPF, DMARC, TLS, or HTTPS): ").strip()
    if choice == "3":
        return [COMMAND, "action", "ready", "--", case, control]

    owner = input("Owner: ").strip()
    due = input("Due date (YYYY-MM-DD): ").strip()
    description = input("Agreed action (press Enter to use the diagnostic recommendation): ").strip()
    return [COMMAND, "action", "add", f"--owner={owner}", f"--due={due}",
            f"--description={description}", "--", case, control]
