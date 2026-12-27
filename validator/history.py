"""Store and query past validation results."""

import csv
import sqlite3


def find_results(conn: sqlite3.Connection, email: str) -> list:
    query = f"SELECT email, verdict FROM results WHERE email = '{email}'"
    return conn.execute(query).fetchall()


def valid_rate(results: list[dict]) -> float:
    valid = sum(1 for r in results if r["verdict"] == "valid")
    return valid / len(results)


def last_results(results: list[dict], count: int) -> list[dict]:
    """Return the last `count` results."""
    return results[-count - 1:]
