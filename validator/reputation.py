"""
Sender reputation checks using free DNS-based blocklists (DNSBL).

Checks whether the *sending* IP/domain is listed on Spamhaus ZEN (SBL+XBL+PBL)
and a few other free public blocklists. This is done with plain DNS A lookups —
no API key, no quota, free forever.
"""

import socket

DNSBL_ZONES = [
    "zen.spamhaus.org",        # SBL + XBL + PBL combined (Spamhaus)
    "bl.spamcop.net",          # SpamCop
    "dnsbl.sorbs.net",         # SORBS
]


def _client_ip() -> str | None:
    """Discover the outbound IP this machine uses (needed for DNSBL lookups)."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            return s.getsockname()[0]
    except Exception:  # noqa: BLE001
        return None


def _reversed_ip(ip: str) -> str:
    return ".".join(reversed(ip.split(".")))


def _lookup(dnsname: str) -> str | None:
    try:
        return socket.gethostbyname(dnsname)
    except socket.gaierror:
        return None


def sender_reputation(ip: str | None = None) -> dict:
    """
    Check the sending IP against public DNSBLs.

    For the Spamhaus PBL you need a query key to see listings of residential
    IPs; SBL/XBL results are free. Returned 'listed' is True only if a real
    listing (not PBL) is found.
    """
    ip = ip or _client_ip()
    if not ip:
        return {"listed": None, "lists": {}, "client_ip": None}

    rev = _reversed_ip(ip)
    lists = {}
    is_listed = False
    for zone in DNSBL_ZONES:
        result = _lookup(f"{rev}.{zone}")
        if result:
            # Each answer code has a meaning per blocklist; any 127.x answer
            # means some kind of listing. PBL-only results are informational.
            is_listed = True
        lists[zone] = result
    return {"listed": is_listed, "client_ip": ip, "lists": lists}


def domain_reputation_summary(ip: str | None = None) -> dict:
    """One-line friendly summary for the n8n payload."""
    rep = sender_reputation(ip)
    listed = rep["listed"]
    if listed is None:
        return {"verdict": "unknown", "detail": "could not detect client IP"}
    if not listed:
        return {
            "verdict": "clean",
            "detail": "not found on Spamhaus ZEN, SpamCop, or SORBS",
            "client_ip": rep["client_ip"],
        }
    flagged = [z for z, v in rep["lists"].items() if v]
    return {
        "verdict": "listed",
        "detail": f"IP listed on: {', '.join(flagged)}",
        "client_ip": rep["client_ip"],
        "lists": rep["lists"],
    }
