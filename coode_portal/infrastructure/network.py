"""Network adapter for the portal's certificate review."""
import socket
from ipaddress import ip_address, ip_network

from dns import exception, resolver

from coode_protection.dns_checks import check_mail
from coode_protection.models import Finding, UNVERIFIED
from coode_protection.web_checks import check_https, check_tls

IPV6_UNICAST = ip_network("2000::/3")


def public_endpoint(value):
    address = ip_address(value)
    if not address.is_global or address.is_multicast or address.is_reserved:
        return False
    if address.version == 4:
        return True
    return address in IPV6_UNICAST and address.sixtofour is None and address.teredo is None


def system_addresses(hostname):
    records = socket.getaddrinfo(f"{hostname}.", 443, type=socket.SOCK_STREAM)
    return [sockaddr[0] for _, _, _, _, sockaddr in records]


def web_findings(hostname, controls, resolve_addresses):
    def unavailable(code, message):
        return [
            Finding(
                control.upper(), UNVERIFIED, message,
                target=hostname if control == "tls" else f"https://{hostname}/",
                reason_code=f"portal_{control}_{code}",
            )
            for control in controls
        ]

    try:
        addresses = resolve_addresses(hostname)
    except (OSError, exception.DNSException):
        return unavailable("dns_failed", "La resolución DNS del nombre web no pudo completarse.")
    if not addresses or not all(public_endpoint(address) for address in addresses):
        return unavailable(
            "endpoint_not_public",
            "El nombre web no resolvió exclusivamente a direcciones públicas admitidas.",
        )

    # Pin both connections to the public address checked above. Keep the original name for Host and SNI.
    address = next((item for item in addresses if ":" not in item), addresses[0])
    probes = {"tls": check_tls, "https": check_https}
    return [probes[control](hostname, timeout=4, address=address) for control in controls]


def probe_certificate(hostname: str) -> Finding:
    return web_findings(hostname, ("tls",), system_addresses)[0]


def public_resolver():
    public = resolver.Resolver(configure=False)
    public.nameservers = ["1.1.1.1"]
    public.lifetime = 3
    return public


def probe_public_mail(domain, controls):
    return check_mail(domain, timeout=3, controls=controls, resolver=public_resolver())


def probe_public_web(hostname, controls):
    public = public_resolver()

    def addresses(name):
        return list(public.resolve_name(f"{name}.").addresses())

    return web_findings(hostname, controls, addresses)
