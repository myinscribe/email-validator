"""
SMTP mailbox verification (the core check that paid services bill you for).

Performs HELO -> MAIL FROM -> RCPT TO and reads the response WITHOUT sending
any message body. Also detects catch-all domains by probing a gibberish
mailbox first.
"""

import logging
import random
import smtplib
import socket
import string

from .dnscheck import resolve_mx

log = logging.getLogger(__name__)

# Response semantics (RFC 5321)
STATUS_OK = "ok"            # 2xx -> mailbox accepted
STATUS_INVALID = "invalid"  # 5xx -> permanent rejection, mailbox bad
STATUS_UNKNOWN = "unknown"  # 4xx / connection / timeout -> cannot decide


def _gibberish_local(prefix: str = "n8n-fakemail-", length: int = 20) -> str:
    rand = "".join(random.choices(string.ascii_lowercase + string.digits, k=length))
    return f"{prefix}{rand}"


def _smtp_probe(email: str, mx_hosts: list[str], sender_domain: str,
                local_part: str, timeout: int, port: int = 25
                ) -> tuple[str, int | None, str]:
    """Probe one MX host. Returns (status, smtp_code, detail)."""
    last_err = ""
    for host in mx_hosts:
        try:
            with smtplib.SMTP(timeout=timeout) as server:
                server.set_debuglevel(0)
                server.connect(host, port)
                server.helo(sender_domain or socket.getfqdn())
                server.mail(f"postmaster@{sender_domain or 'validator.local'}")
                code, message = server.rcpt(f"<{email}>")
                server.quit()
                code = int(code)
                if 200 <= code < 300:
                    return STATUS_OK, code, message.decode(errors="ignore").strip()
                if code >= 500:
                    return STATUS_INVALID, code, message.decode(errors="ignore").strip()
                # 4xx / other -> unknown, but keep trying other MX hosts
                last_err = f"{code} {message.decode(errors='ignore').strip()}"
        except socket.timeout:
            last_err = "connection timed out"
        except (ConnectionRefusedError, OSError) as exc:
            last_err = str(exc)
        except smtplib.SMTPResponseException as exc:
            code = int(exc.smtp_code or 0)
            if code >= 500:
                return STATUS_INVALID, code, exc.smtp_error.decode(errors="ignore")
            if code == 421 or 450 <= code < 500:
                last_err = f"greylist/deferral {code}"
            else:
                last_err = str(exc)
        except smtplib.SMTPServerDisconnected as exc:
            last_err = f"server disconnected ({exc})"
        except Exception as exc:  # noqa: BLE001
            last_err = str(exc)
    return STATUS_UNKNOWN, None, last_err


def verify_smtp(email: str, sender_domain: str, timeout: int = 15,
                port: int = 25, catch_all_check: bool = True
                ) -> dict:
    """
    Full SMTP verification with catch-all detection.

    Returns dict with keys: deliverable, catch_all, smtp_code, detail, error
    """
    domain = email.split("@")[1]
    try:
        mx_hosts = resolve_mx(domain)
    except Exception as exc:  # noqa: BLE001
        return {
            "deliverable": False, "catch_all": False,
            "smtp_code": None, "detail": f"dns error: {exc}", "error": True,
        }

    gibberish = _gibberish_local() + "@" + domain

    # Probe the real address
    real_status, real_code, real_detail = _smtp_probe(
        email, mx_hosts, sender_domain, email.split("@")[0], timeout, port)

    if real_status == STATUS_UNKNOWN:
        return {
            "deliverable": False, "catch_all": False,
            "smtp_code": real_code, "detail": real_detail, "error": False,
        }

    # Catch-all detection: probe a fake mailbox on the same domain
    is_catch_all = False
    if catch_all_check and real_status == STATUS_OK:
        fake_status, _fake_code, _ = _smtp_probe(
            gibberish, mx_hosts, sender_domain, gibberish.split("@")[0],
            min(timeout, 10), port)
        if fake_status == STATUS_OK:
            is_catch_all = True
            log.debug("Domain %s appears to be catch-all", domain)

    return {
        "deliverable": real_status == STATUS_OK,
        "catch_all": is_catch_all,
        "smtp_code": real_code,
        "detail": real_detail,
        "error": False,
    }
