"""DNS checks: MX lookup with A-record fallback (RFC 5321 5.1)."""

import dns.resolver


def resolve_mx(domain: str, timeout: int = 5) -> list[str]:
    """Return MX hosts for *domain*, sorted by priority. Falls back to A record."""
    resolver = dns.resolver.Resolver()
    resolver.timeout = timeout
    resolver.lifetime = timeout

    # 1) MX records
    try:
        answers = resolver.resolve(domain, "MX")
        hosts = sorted((str(r.exchange).rstrip("."), r.preference) for r in answers)
        return [h for h, _ in hosts]
    except (dns.resolver.NoAnswer, dns.resolver.NXDOMAIN):
        pass
    except Exception as exc:  # noqa: BLE001
        raise DnsError(f"MX lookup failed for {domain}: {exc}") from exc

    # 2) RFC 5321: if no MX, use the domain itself (A/AAAA record)
    try:
        resolver.resolve(domain, "A")
        return [domain]
    except Exception as exc:  # noqa: BLE001
        raise DnsError(f"No MX or A record for {domain}: {exc}") from exc


class DnsError(Exception):
    pass
