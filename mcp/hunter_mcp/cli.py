"""Command-line wrapper around the hunter-research MCP server tools."""

from __future__ import annotations

import argparse
import asyncio
import sys

from server import (
    check_domain_mail_setup,
    hunter_domain_search,
    hunter_email_finder,
    hunter_email_verifier,
)


async def _dns(domain: str) -> str:
    return check_domain_mail_setup(domain)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="cli.py",
        description="Run hunter-research tools from the command line.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("dns", help="Check MX/SPF mail setup for a domain (free)")
    p.add_argument("domain")

    p = sub.add_parser("domain-search", help="Hunter domain search")
    p.add_argument("domain")

    p = sub.add_parser("email-finder", help="Hunter email finder")
    p.add_argument("domain")
    p.add_argument("first_name")
    p.add_argument("last_name")

    p = sub.add_parser("verify", help="Hunter email verifier")
    p.add_argument("email")

    return parser


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)

    if args.command == "dns":
        result = asyncio.run(_dns(args.domain))
    elif args.command == "domain-search":
        result = asyncio.run(hunter_domain_search(args.domain))
    elif args.command == "email-finder":
        result = asyncio.run(
            hunter_email_finder(args.domain, args.first_name, args.last_name)
        )
    elif args.command == "verify":
        result = asyncio.run(hunter_email_verifier(args.email))
    else:  # pragma: no cover - argparse enforces a valid command
        raise SystemExit(f"unknown command: {args.command}")

    print(result)
    return 0


if __name__ == "__main__":
    sys.exit(main())
