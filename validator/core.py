"""
Core validation pipeline.

Combines syntax, DNS, SMTP, catch-all, disposable, role-based and
provider checks into a single verdict per address, matching the kind of
response Abstract's email validation API returns — with zero API keys.
"""

import logging
import re
import time

from .dnscheck import DnsError
from .reputation import domain_reputation_summary
from .smtpcheck import verify_smtp
from .wordlists import Wordlists

log = logging.getLogger(__name__)

# Liberal but RFC-5322-ish syntax pattern (catches the common junk)
EMAIL_RE = re.compile(
    r"^[A-Za-z0-9!#$%&'*+/=?^_`{|}~-]+"
    r"(?:\.[A-Za-z0-9!#$%&'*+/=?^_`{|}~-]+)*"
    r"@[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
    r"(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)*$"
)


class EmailValidator:
    """Stateful validator: runs SMTP checks with throttling + wordlists."""

    def __init__(self, sender_domain: str = "", delay: float = 1.0,
                 timeout: int = 15, port: int = 25,
                 catch_all_check: bool = True, reputation_check: bool = True,
                 dns_only: bool = False, data_dir=None):
        self.sender_domain = sender_domain
        self.delay = delay
        self.timeout = timeout
        self.port = port
        self.catch_all_check = catch_all_check and not dns_only
        # DNSBL measures the validator server's own outbound IP — only
        # meaningful when this box sends mail itself (smtp/full mode).
        # On a DNS-only/PaaS deployment the IP is NAT'd and irrelevant
        # (users send via Gmail's API, not through this server).
        self.reputation_check = reputation_check and not dns_only
        self.dns_only = dns_only
        self.wordlists = Wordlists(data_dir=data_dir)
        self._last_check = 0.0

    # ---------------- single address ----------------

    def validate(self, email: str) -> dict:
        email = email.strip().lower()
        result = self._syntax(email)
        if result["verdict"] == "invalid":
            return self._finalize(email, result, reason="bad syntax")

        result = self._mx(email)
        if result["verdict"] == "invalid":
            return self._finalize(email, result, reason="no mail server")

        if self.dns_only:
            # No mailbox probe: domain accepts mail + structurally sound.
            # 'valid' here means 'domain is real and accepts mail';
            # individual mailbox existence is unconfirmed — n8n's bounce
            # handler covers the rest. Disposable/role checks still apply.
            local, domain = email.split("@")
            mx_info = {"mx": result.get("mx"), "mx_count": result.get("mx_count", 0)}
            smtp = {
                "deliverable": True,
                "catch_all": False,
                "smtp_code": None,
                "detail": "dns-only mode: mailbox not probed",
                "error": None,
            }
            result = self._risk(email, smtp)
            result.update({
                "smtp_detail": smtp["detail"],
                "mx": mx_info["mx"],
                "mx_count": mx_info["mx_count"],
            })
            return self._finalize(email, result, reason="dns-only")

        self._throttle()
        smtp = verify_smtp(
            email, self.sender_domain, self.timeout, self.port,
            self.catch_all_check,
        )
        if smtp.get("error"):
            result = self._mk(email, "unknown", smtp["detail"])
            result.update({"smtp_code": None, "catch_all": False})
            return self._finalize(email, result, reason="smtp unreachable")

        result = self._risk(email, smtp)
        result.update({
            "smtp_code": smtp.get("smtp_code"),
            "catch_all": smtp["catch_all"],
            "smtp_detail": smtp["detail"],
        })
        return self._finalize(email, result)

    # ---------------- pipeline stages ----------------

    @staticmethod
    def _syntax(email: str) -> dict:
        if not email or not EMAIL_RE.match(email):
            return {"verdict": "invalid", "syntax_ok": False}
        return {"verdict": "pass", "syntax_ok": True}

    def _mx(self, email: str) -> dict:
        domain = email.split("@")[1]
        try:
            from .dnscheck import resolve_mx
            hosts = resolve_mx(domain)
            return {"verdict": "pass", "mx": hosts[0], "mx_count": len(hosts)}
        except DnsError as exc:
            return {"verdict": "invalid", "mx_error": str(exc)}

    def _risk(self, email: str, smtp: dict) -> dict:
        local, domain = email.split("@")
        is_disposable = self.wordlists.is_disposable(domain)
        is_role = self.wordlists.is_role_based(local)
        provider = self.wordlists.provider(domain)
        deliverable = smtp["deliverable"]
        catch_all = smtp["catch_all"]

        # Verdict logic (mirrors the statuses paid verifiers return)
        if not deliverable:
            verdict = "invalid"
        elif is_disposable:
            verdict = "disposable"
        elif catch_all:
            verdict = "risky"  # catch-all domain, mailbox unconfirmed
        else:
            verdict = "valid"

        return {
            "verdict": verdict,
            "disposable": is_disposable,
            "role_based": is_role,
            "provider": provider,
            "free_provider": provider is not None,
        }

    # ---------------- final payload ----------------

    def _mk(self, email: str, verdict: str, detail: str = "") -> dict:
        return {
            "email": email,
            "verdict": verdict,
            "safe_to_send": verdict == "valid",
            "catch_all": False,
            "smtp_code": None,
            "smtp_detail": detail,
            "syntax_ok": verdict != "invalid",
            "mx": None,
            "mx_count": 0,
            "disposable": False,
            "role_based": False,
            "provider": None,
            "free_provider": False,
        }

    def _finalize(self, email: str, result: dict, reason: str = "") -> dict:
        verdict = result["verdict"]
        # Catch-all with risky verdict is still arguably sendable, but we
        # let the outreach workflow cap catch-alls instead of sending freely.
        safe = verdict == "valid"
        payload = {
            "email": email,
            "verdict": verdict,
            "safe_to_send": safe,
            "score": _score(verdict, result.get("catch_all", False), reason),
            "catch_all": result.get("catch_all", False),
            "smtp_code": result.get("smtp_code"),
            "smtp_detail": result.get("smtp_detail", reason),
            "syntax_ok": result.get("syntax_ok", True),
            "mx": result.get("mx"),
            "mx_count": result.get("mx_count", 0),
            "disposable": result.get("disposable", False),
            "role_based": result.get("role_based", False),
            "provider": result.get("provider"),
            "free_provider": result.get("free_provider", False),
        }
        if self.reputation_check:
            rep = domain_reputation_summary()
            payload["sender_reputation"] = rep
        return payload

    def _throttle(self):
        now = time.time()
        wait = self.delay - (now - self._last_check)
        if wait > 0:
            time.sleep(wait)
        self._last_check = time.time()

    # ---------------- bulk ----------------

    def validate_batch(self, emails: list[str]) -> list[dict]:
        return [self.validate(e) for e in emails if e.strip()]


def _score(verdict: str, catch_all: bool, reason: str) -> int:
    """0-100 confidence score, same idea as Abstract's 'score' field."""
    if verdict == "valid":
        return 100 if not catch_all else 60
    if verdict == "risky":
        return 60
    if verdict == "disposable":
        return 30
    if verdict == "unknown":
        return 40
    return 0  # invalid / bad syntax
