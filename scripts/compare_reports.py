"""Compare two saved PDF or JSON diagnostics from the command line."""

import argparse
from pathlib import Path

from coode_protection.comparison import UNCHANGED, compare_snapshots, read_snapshot


def add_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("baseline", metavar="BASE", type=Path, help="baseline diagnostic report (PDF or JSON)")
    parser.add_argument("current", metavar="ACTUAL", type=Path, help="current diagnostic report (PDF or JSON)")
    parser.add_argument("--pdf", type=Path, help="ruta opcional del PDF de seguimiento")


def run(args: argparse.Namespace, parser: argparse.ArgumentParser) -> None:
    try:
        baseline = read_snapshot(args.baseline)
        current = read_snapshot(args.current)
        changes = compare_snapshots(baseline, current)
        if args.pdf is not None:
            from coode_protection.follow_up_pdf import render_follow_up

            if args.pdf.suffix.lower() != ".pdf":
                raise ValueError("La ruta de salida debe terminar en .pdf.")
            content = render_follow_up(baseline, current, changes)
            args.pdf.parent.mkdir(parents=True, exist_ok=True)
            with args.pdf.open("xb") as file:
                file.write(content)
    except (OSError, ValueError) as error:
        parser.error(str(error))

    print(f"Comparación para {current.domain}")
    print(f"Base: {baseline.timestamp.isoformat()} | Actual: {current.timestamp.isoformat()}")
    for change in changes:
        print(f"\n{change.control_id.upper()} | {change.classification}")
        if change.note:
            print(f"  {change.note}")
        if change.previous is not None and change.classification != UNCHANGED:
            previous = change.previous
            print(f"  Antes ({previous.target}): {previous.status}. {previous.evidence}")
        if change.current is not None:
            current_observation = change.current
            print(
                f"  Actual ({current_observation.target}): "
                f"{current_observation.status}. {current_observation.evidence}"
            )

    if args.pdf is not None:
        print(f"\nPDF de seguimiento: {args.pdf}")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Compare two diagnostic reports (PDF or JSON).")
    add_arguments(parser)
    run(parser.parse_args(argv), parser)


if __name__ == "__main__":
    main()
