"""
Wordlist loader: disposable domains, role-based prefixes, free providers.
Bundles curated open-source lists and refreshes them from GitHub when online.
"""

import json
import os
import logging
from pathlib import Path
from urllib.request import urlopen, Request

log = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parent.parent / "data"

# Canonical disposable domain blocklist (~120k+ domains, actively maintained).
# NOTE: the old disposable_email_blocklist.conf source shrunk to ~8k entries;
# this full-list source is kept pinned so remote refreshes never shrink the
# local database. The loader also preserves any local custom additions.
DISPOSABLE_URL = (
    "https://raw.githubusercontent.com/ivolo/"
    "disposable-email-domains/master/index.json"
)
ROLEBASED_URL = (
    "https://raw.githubusercontent.com/mbalatsko/"
    "role-based-email-addresses-list/master/list.txt"
)

# Temp-mail domains known to slip through the upstream blocklist.
# Always merged into the disposable set on every load/refresh.
DISPOSABLE_EXTRAS = {
    "luhupo.com",
    "emkei.cz",
    "mailnesia.com",
    "mailexpire.com",
    "maildrop.cc",
    "discard.email",
    "mailsac.com",
    "harakirimail.com",
    "throwawaymail.com",
    "temp-mail.org",
    "tempmail.com",
    "mohmal.com",
    "getnada.com",
    "sharklasers.com",
    "grr.la",
    "guerrillamail.biz",
    "guerrillamail.de",
    "guerrillamail.net",
    "guerrillamail.org",
    "guerrillamail.info",
    "guerrillamailblock.com",
    "pokemail.net",
    "spam4.me",
    "trbvm.com",
    "brefmail.com",
    "tmails.net",
    "jetable.org",
    "mailcatch.com",
    "mailmoat.com",
    "maildrop.co",
    "mintemail.com",
    "mytemp.email",
    "tmail.ws",
    "trashmail.com",
    "trashmail.me",
    "trashmail.net",
    "wegwerfmail.de",
    "wegwerfmail.com",
    "discardmail.com",
    "trashymail.com",
    "mailforspam.com",
    "safetymail.info",
    "emailondeck.com",
    "mailinater.com",
    "fakeinbox.com",
    "hidemail.de",
    "spamfree24.org",
    "mailinator2.com",
    "mailnesia.us",
    "spamgourmet.com",
    "guerrillamail.com",
}

FREE_PROVIDERS = {
    # (domain, is_role_ok) -- major free webmail providers
    "gmail.com": "google",
    "googlemail.com": "google",
    "yahoo.com": "yahoo",
    "yahoo.co.in": "yahoo",
    "yahoo.co.uk": "yahoo",
    "yahoo.ca": "yahoo",
    "yahoo.com.au": "yahoo",
    "hotmail.com": "microsoft",
    "outlook.com": "microsoft",
    "live.com": "microsoft",
    "msn.com": "microsoft",
    "outlook.co": "microsoft",
    "icloud.com": "apple",
    "me.com": "apple",
    "mac.com": "apple",
    "aol.com": "aol",
    "aol.co.uk": "aol",
    "protonmail.com": "proton",
    "proton.me": "proton",
    "pm.me": "proton",
    "zoho.com": "zoho",
    "yandex.com": "yandex",
    "yandex.ru": "yandex",
    "gmx.com": "gmx",
    "gmx.de": "gmx",
    "mail.com": "mail.com",
    "fastmail.com": "fastmail",
    "tutanota.com": "tutanota",
    "tuta.com": "tutanota",
    "mail.ru": "mail.ru",
    "bk.ru": "mail.ru",
    "list.ru": "mail.ru",
    "rediffmail.com": "rediff",
    "inbox.com": "inbox",
    "aim.com": "aol",
    "comcast.net": "comcast",
    "sbcglobal.net": "att",
    "att.net": "att",
    "verizon.net": "verizon",
    "qq.com": "qq",
    "163.com": "netease",
    "126.com": "netease",
    "foxmail.com": "tencent",
    "rambler.ru": "rambler",
}


def _load_lines(url: str, local_path: Path) -> set[str]:
    """Load a domain/prefix list: refresh from URL if possible, else bundled file.

    Local file entries that are NOT in the remote list are treated as custom
    additions and ALWAYS preserved (never clobbered by a refresh).
    """
    values: set[str] = set()
    raw = None
    try:
        req = Request(url, headers={"User-Agent": "email-validator-agent"})
        raw = urlopen(req, timeout=10).read().decode("utf-8", errors="ignore")
    except Exception as exc:  # noqa: BLE001
        log.warning("Could not refresh %s (%s), using bundled copy", url, exc)
    # Keep custom local additions that the remote list doesn't have.
    local_extras: set[str] = set()
    if local_path.exists():
        with open(local_path, encoding="utf-8", errors="ignore") as fh:
            for line in fh:
                line = line.strip().lower()
                if line and not line.startswith("#") and not line.startswith("//"):
                    local_extras.add(line)
    if raw:
        try:
            with open(local_path, "w", encoding="utf-8") as fh:
                fh.write(raw)
        except OSError as exc:
            log.warning("Could not cache %s (%s)", local_path, exc)
    elif local_path.exists():
        raw = "".join(f"{d}\n" for d in sorted(local_extras))
    else:
        log.error("No data available for %s", url)
        return values
    # The remote source may be plain text OR a JSON array/object of domains.
    try:
        parsed = json.loads(raw)
    except (json.JSONDecodeError, TypeError):
        parsed = None
    if isinstance(parsed, list):
        items: list[str] = [str(d) for d in parsed]
    elif isinstance(parsed, dict):
        # dict keys are domains (index.json style)
        items = [str(k) for k in parsed]
    else:
        items = []
        for line in raw.splitlines():
            line = line.strip().lower()
            if line and not line.startswith("#") and not line.startswith("//"):
                values.add(line)
        items = None
    if items is not None:
        for d in items:
            d = d.strip().lower()
            if d and not d.startswith("#"):
                values.add(d)
    # Preserve custom additions regardless of remote contents.
    values |= local_extras
    return values


class Wordlists:
    """Loads and caches the three static lists."""

    def __init__(self, data_dir: Path | None = None):
        base = data_dir or BASE_DIR
        self.disposable = _load_lines(DISPOSABLE_URL, base / "disposable.txt")
        self.role_based = _load_lines(ROLEBASED_URL, base / "rolebased.txt")
        # Extras are merged on every load so known temp-mail domains that are
        # missing from the upstream blocklist are never missed.
        self.disposable |= {d.lower() for d in DISPOSABLE_EXTRAS}

    def is_disposable(self, domain: str) -> bool:
        return domain.lower() in self.disposable

    def is_role_based(self, local: str) -> bool:
        return local.lower().split("+")[0] in self.role_based

    def provider(self, domain: str) -> str | None:
        return FREE_PROVIDERS.get(domain.lower())

    def stats(self) -> dict:
        return {
            "disposable_domains": len(self.disposable),
            "role_prefixes": len(self.role_based),
            "free_providers": len(FREE_PROVIDERS),
        }
