"""Web domain names and the state of their authorization."""
import ipaddress
import re
from dataclasses import dataclass
from datetime import datetime

DNS_LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")
CONTROLS = ("C04", "C05", "C17", "C15")


class InvalidHostname(ValueError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def normalize_hostname(value: str) -> str:
    try:
        hostname = value.strip().removesuffix(".").encode("idna").decode("ascii").lower()
    except UnicodeError as error:
        raise InvalidHostname("invalid_dns_name", "Enter a valid DNS name.") from error
    labels = hostname.split(".")
    if len(hostname) > 230 or len(labels) < 2 or labels[-1].isdigit() or not all(
        DNS_LABEL.fullmatch(label) for label in labels
    ):
        raise InvalidHostname("dns_name_required", "Enter a DNS name without a scheme, port, or path.")
    try:
        ipaddress.ip_address(hostname)
    except ValueError:
        return hostname
    raise InvalidHostname("domain_required", "Enter a domain name.")


@dataclass(frozen=True)
class DomainAsset:
    id: int
    hostname: str
    proof: str
    verified_at: datetime | None
    revoked_at: datetime | None

    @property
    def challenge_name(self) -> str:
        return f"_coode-verification.{self.hostname}"
