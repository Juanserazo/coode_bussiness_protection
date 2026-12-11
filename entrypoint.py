"""Shared CLI and interactive menu for COODE Bussines Protection."""

import argparse
import sys

import coode_diagnostic
from scripts import compare_reports, remediation_tracking_cli


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="COODE BUSSINES PROTECTION")
    commands = parser.add_subparsers(dest="command", title="comandos")
    commands.add_parser("menu", help="abrir el menú de consola")

    diagnostic = commands.add_parser("diagnose", help="diagnosticar un dominio autorizado")
    coode_diagnostic.add_arguments(diagnostic)
    diagnostic.set_defaults(handler=coode_diagnostic.run, command_parser=diagnostic)

    comparison = commands.add_parser("compare", help="comparar dos JSON y generar un PDF opcional")
    compare_reports.add_arguments(comparison)
    comparison.set_defaults(handler=compare_reports.run, command_parser=comparison)
    remediation = commands.add_parser(
        remediation_tracking_cli.COMMAND, help="dar seguimiento a las correcciones del piloto"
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
        print("Indica una ruta.", file=sys.stderr)


def _dispatch(parser: argparse.ArgumentParser, arguments: list[str]) -> None:
    args = parser.parse_args(arguments)
    args.handler(args, args.command_parser)


def _menu(parser: argparse.ArgumentParser) -> int:
    while True:
        print("\nCOODE BUSSINES PROTECTION")
        print("1. Diagnosticar un dominio")
        print("2. Comparar informes y generar un PDF de seguimiento")
        print("3. Seguimiento de correcciones (piloto de 30 días)")
        print("0. Salir")
        try:
            choice = input("Elige una opción: ").strip()
            if choice == "0":
                return 0
            if choice == "1":
                arguments = ["diagnose", "--interactive"]
            elif choice == "2":
                baseline = _path("Ruta del JSON base: ")
                current = _path("Ruta del JSON actual: ")
                pdf = _path("Ruta del PDF de salida (Enter para mostrar solo en consola): ", optional=True)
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
                print("Opción inválida. Elige 0, 1, 2 o 3.", file=sys.stderr)
                continue
            try:
                _dispatch(parser, arguments)
            except SystemExit:
                # argparse already printed the error for this operation.
                continue
        except EOFError:
            return 0
        except KeyboardInterrupt:
            print("\nMenú cancelado.", file=sys.stderr)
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
