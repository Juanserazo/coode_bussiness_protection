"""Shared CLI and interactive menu for COODE Bussines Protection."""

import argparse
import sys

import coode_diagnostic
from scripts import compare_reports, remediation_tracking_cli


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="COODE BUSSINES PROTECTION")
    commands = parser.add_subparsers(dest="command", title="commands")
    commands.add_parser("menu", help="open the console menu")

    diagnostic = commands.add_parser("diagnose", help="run a diagnostic for an authorized domain")
    coode_diagnostic.add_arguments(diagnostic)
    diagnostic.set_defaults(handler=coode_diagnostic.run, command_parser=diagnostic)

    comparison = commands.add_parser("compare", help="compare two PDF or JSON reports and optionally export a PDF")
    compare_reports.add_arguments(comparison)
    comparison.set_defaults(handler=compare_reports.run, command_parser=comparison)
    remediation = commands.add_parser(
        remediation_tracking_cli.COMMAND, help="track remediation during the pilot"
    )
    remediation_tracking_cli.add_arguments(remediation)
    remediation.set_defaults(handler=remediation_tracking_cli.run, command_parser=remediation)
    return parser


def _path(prompt: str, *, optional: bool = False) -> str:
    while True:
        value = input(prompt).strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        if value or optional:
            return value
        print("Enter a file path.", file=sys.stderr)


def _dispatch(parser: argparse.ArgumentParser, arguments: list[str]) -> None:
    args = parser.parse_args(arguments)
    args.handler(args, args.command_parser)


def _menu(parser: argparse.ArgumentParser) -> int:
    while True:
        print("\nCOODE BUSSINES PROTECTION")
        print("1. Run a domain diagnostic")
        print("2. Compare reports and optionally export a follow-up PDF")
        print("3. Remediation tracking (30-day pilot)")
        print("0. Exit")
        try:
            choice = input("Choose an option: ").strip()
            if choice == "0":
                return 0
            if choice == "1":
                arguments = ["diagnose", "--interactive"]
            elif choice == "2":
                baseline = _path("Baseline PDF or JSON path: ")
                current = _path("Current PDF or JSON path: ")
                pdf = _path("Output PDF path (press Enter for console output only): ", optional=True)
                arguments = ["compare"]
                if pdf:
                    arguments.append(f"--pdf={pdf}")
                arguments.extend(["--", baseline, current])
            elif choice == "3":
                try:
                    arguments = remediation_tracking_cli.menu_arguments(_path)
                except ValueError as error:
                    print(error, file=sys.stderr)
                    continue
                if not arguments:
                    continue
            else:
                print("Invalid option. Choose 0, 1, 2, or 3.", file=sys.stderr)
                continue
            try:
                _dispatch(parser, arguments)
            except SystemExit:
                # argparse already printed the error for this operation.
                continue
        except EOFError:
            return 0
        except KeyboardInterrupt:
            print("\nMenu canceled.", file=sys.stderr)
            return 130


def main(argv: list[str] | None = None) -> int:
    arguments = sys.argv[1:] if argv is None else argv
    parser = _parser()
    if not arguments or arguments == ["menu"]:
        return _menu(parser)
    if arguments[0] == "menu":
        parser.parse_args(arguments)
        return _menu(parser)
    _dispatch(parser, arguments)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
