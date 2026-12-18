"""Offline entry point for legacy imports and identity administration."""
import argparse

from .infrastructure.persistence.administration import grant_operator as grant_operator
from .infrastructure.persistence.administration import import_django as import_django
from .infrastructure.persistence.administration import link_identity as link_identity
from .infrastructure.persistence.administration import list_accounts, relink_identity


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("import-django").add_argument("path")
    link = commands.add_parser("link-account")
    link.add_argument("legacy_username")
    link.add_argument("issuer")
    link.add_argument("subject")
    relink = commands.add_parser("relink-identity", help="replace a verified provider identity on the same account")
    relink.add_argument("current_issuer")
    relink.add_argument("current_subject")
    relink.add_argument("new_issuer")
    relink.add_argument("new_subject")
    operator = commands.add_parser("grant-operator")
    operator.add_argument("issuer")
    operator.add_argument("subject")
    commands.add_parser("list-accounts")
    args = parser.parse_args()

    if args.command == "import-django":
        print(import_django(args.path))
    elif args.command == "link-account":
        link_identity(args.legacy_username, args.issuer, args.subject)
    elif args.command == "relink-identity":
        relink_identity(args.current_issuer, args.current_subject, args.new_issuer, args.new_subject)
    elif args.command == "grant-operator":
        grant_operator(args.issuer, args.subject)
    else:
        for account in list_accounts():
            print(*account)


if __name__ == "__main__":
    main()
