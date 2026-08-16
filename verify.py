#!/usr/bin/env python3
"""
CLI: validate a list of emails from a file (or stdin) -> CSV report.

Usage:
    python3 verify.py emails.txt                 # from file
    echo "test@gmail.com" | python3 verify.py -  # from stdin
    python3 verify.py emails.txt --delay 0.5     # faster throttle
    python3 verify.py emails.txt --no-reputation # skip DNSBL checks
"""

import argparse
import csv
import io
import json
import logging
import sys

from validator.core import EmailValidator

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
    datefmt="%H:%M:%S",
)


def main() -> int:
    ap = argparse.ArgumentParser(description="Free email validation agent")
    ap.add_argument("emails", help="file with one email per line, or '-' for stdin")
    ap.add_argument("--sender-domain", default="",
                    help="domain to use in SMTP HELO / MAIL FROM")
    ap.add_argument("--delay", type=float, default=1.0,
                    help="seconds between SMTP probes (default 1.0)")
    ap.add_argument("--timeout", type=int, default=15,
                    help="SMTP connection timeout in seconds")
    ap.add_argument("--port", type=int, default=25, help="SMTP port")
    ap.add_argument("--no-catch-all", action="store_true",
                    help="skip catch-all detection (halves SMTP probes)")
    ap.add_argument("--no-reputation", action="store_true",
                    help="skip sender DNSBL reputation check")
    ap.add_argument("--json", action="store_true", help="output JSON instead of CSV")
    ap.add_argument("--output", default=None, help="write report to file")
    args = ap.parse_args()

    if args.emails == "-":
        addresses = [l.strip() for l in sys.stdin if l.strip()]
    else:
        with open(args.emails, encoding="utf-8") as fh:
            addresses = [l.strip() for l in fh if l.strip()]

    if not addresses:
        print("No email addresses found.", file=sys.stderr)
        return 1

    v = EmailValidator(
        sender_domain=args.sender_domain,
        delay=args.delay,
        timeout=args.timeout,
        port=args.port,
        catch_all_check=not args.no_catch_all,
        reputation_check=not args.no_reputation,
    )
    results = v.validate_batch(addresses)

    if args.json:
        body = json.dumps(results, indent=2)
    else:
        buf = io.StringIO()
        if results:
            writer = csv.DictWriter(buf, fieldnames=list(results[0].keys()))
            writer.writeheader()
            writer.writerows(results)
        body = buf.getvalue()

    if args.output:
        with open(args.output, "w", encoding="utf-8") as fh:
            fh.write(body)
        print(f"Report written to {args.output}")
    else:
        sys.stdout.write(body)

    valid = sum(1 for r in results if r["verdict"] == "valid")
    print(
        f"\nDone: {len(results)} checked | valid {valid} | "
        f"invalid {sum(1 for r in results if r['verdict'] == 'invalid')} | "
        f"risky/catch-all {sum(1 for r in results if r['verdict'] == 'risky')} | "
        f"disposable {sum(1 for r in results if r['verdict'] == 'disposable')} | "
        f"unknown {sum(1 for r in results if r['verdict'] == 'unknown')}",
        file=sys.stderr,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
