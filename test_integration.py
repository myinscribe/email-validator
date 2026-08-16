"""
Integration test: run validator against mock MX servers.

Starts test_smtp_server.py, then monkey-patches dnscheck.resolve_mx so the
validator talks to localhost:2525 for our test domains. Verifies all verdicts.
"""

import random
import subprocess
import sys
import time
import threading
import socket

sys.path.insert(0, ".")

import validator.dnscheck as dnscheck
import validator.smtpcheck as smtpcheck
from validator.core import EmailValidator

MOCK_PORT = random.randint(30000, 40000)
TEST_DOMAINS = {
    "valid.local": True,
    "catchall.local": True,
    "reject.local": True,
}


def patched_resolve_mx(domain, timeout=5):
    if domain in TEST_DOMAINS:
        return ["127.0.0.1"]
    raise dnscheck.DnsError(f"no mx for {domain}")


def main() -> int:
    proc = subprocess.Popen(
        [sys.executable, "test_smtp_server.py", "--port", str(MOCK_PORT)],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
    )
    # give server time to start; simple wait loop
    for _ in range(30):
        try:
            s = socket.create_connection(("127.0.0.1", MOCK_PORT), timeout=1)
            s.close()
            break
        except OSError:
            time.sleep(0.2)
    else:
        out = proc.stdout.read().decode()
        print("server failed to start:", out)
        proc.kill()
        return 1

    dnscheck.resolve_mx = patched_resolve_mx
    smtpcheck.resolve_mx = patched_resolve_mx

    v = EmailValidator(
        sender_domain="test.local", delay=0.05, timeout=5, port=MOCK_PORT,
        catch_all_check=True, reputation_check=False,
    )

    cases = [
        ("alice@valid.local", "valid"),
        ("baduser@valid.local", "invalid"),
        ("n8n-fakemail-x@valid.local", "invalid"),
        ("alice@catchall.local", "risky"),          # catch-all => risky
        ("anyone@catchall.local", "risky"),
        ("alice@reject.local", "invalid"),
        ("not-an-email", "invalid"),
        ("foo@no-such-domain-xyz99.example", "invalid"),
    ]

    failed = 0
    for email, expected in cases:
        res = v.validate(email)
        ok = res["verdict"] == expected
        print(f"{'PASS' if ok else 'FAIL'} {email:45s} -> {res['verdict']:10s} (expected {expected})"
              + (f"  smtp_code={res['smtp_code']} catch_all={res['catch_all']}" if not ok else ""))
        if not ok:
            failed += 1

    proc.terminate()
    print(f"\n{len(cases) - failed}/{len(cases)} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
