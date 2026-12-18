"""DNS TXT verification adapter."""
from dns import exception, resolver

from ..application.domains import TxtResult


def verify_txt(name: str, proof: str) -> TxtResult:
    try:
        records = resolver.resolve(f"{name}.", "TXT", lifetime=5)
    except (resolver.NXDOMAIN, resolver.NoAnswer):
        return TxtResult.MISSING
    except exception.DNSException:
        return TxtResult.UNAVAILABLE
    return TxtResult.MATCH if any(b"".join(record.strings) == proof.encode("ascii") for record in records) else TxtResult.MISMATCH
