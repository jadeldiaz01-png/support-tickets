"""Read-only acceptance client for the isolated Support dashboard staging listener."""

from __future__ import annotations

import argparse
from collections import Counter
from datetime import date, datetime, timezone
from http.client import HTTPException
import json
import os
from pathlib import Path
import re
import stat
import sys
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

ORIGIN = "http://127.0.0.1:18080"
MAX_BODY = 32768
STATUSES = ("OPEN", "IN_PROGRESS", "WAITING_CUSTOMER", "RESOLVED", "CLOSED")
PRIORITIES = ("LOW", "MEDIUM", "HIGH", "CRITICAL")
TOKEN_FILES = ("tenant_a.jwt", "tenant_b.jwt", "support_agent.jwt")
CODES = (
    "STAGING_READY",
    "ANONYMOUS_DENIED",
    "SUPPORT_AGENT_DENIED",
    "TENANT_A_EXACT",
    "TENANT_B_EXACT",
)
JWT_SHAPE = re.compile(r"[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+")


class Rejected(Exception):
    """May carry only a safe static check identifier."""


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def strict_object(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("DUPLICATE_JSON_KEY")
    return obj


def get(path, token=None):
    """GET only, on loopback; do not follow redirects or use proxy credentials."""
    if path != "/health/ready" and not path.startswith("/v1/dashboards/tickets/summary?"):
        raise Rejected("REQUEST_NOT_ALLOWLISTED")
    headers = {"Accept": "application/json"}
    if token is not None:
        headers["Authorization"] = f"Bearer {token}"
    req = Request(ORIGIN + path, headers=headers, method="GET")
    opener = build_opener(ProxyHandler({}), NoRedirect())
    try:
        try:
            response = opener.open(req, timeout=6)
        except HTTPError as exc:
            # The anonymous and ordinary authenticated denial cases are expected.
            if exc.code not in (401, 403):
                exc.close()
                raise Rejected("UNEXPECTED_HTTP_STATUS") from None
            response = exc
        with response:
            if response.headers.get_content_type() != "application/json":
                raise Rejected("INVALID_CONTENT_TYPE")
            raw = response.read(MAX_BODY + 1)
            if len(raw) > MAX_BODY:
                raise Rejected("RESPONSE_LIMIT_EXCEEDED")
            return response.getcode(), response.headers.get("Cache-Control", ""), json.loads(raw, object_pairs_hook=strict_object)
    except Rejected:
        raise
    except (HTTPException, OSError, ValueError):
        raise Rejected("RESPONSE_UNAVAILABLE") from None


def day_value(value):
    if not isinstance(value, str):
        raise Rejected("INVALID_FIXTURE")
    try:
        parsed = date.fromisoformat(value)
    except ValueError:
        raise Rejected("INVALID_FIXTURE") from None
    if parsed.isoformat() != value:
        raise Rejected("INVALID_FIXTURE")
    return parsed


def cohort(tickets, start, end):
    """Derive exact independent aggregates from synthetic expectations."""
    if not isinstance(tickets, list) or not 1 <= len(tickets) <= 100:
        raise Rejected("INVALID_FIXTURE")
    days = Counter()
    statuses = Counter({s: 0 for s in STATUSES})
    priorities = Counter({p: 0 for p in PRIORITIES})
    for item in tickets:
        if not isinstance(item, dict) or set(item) != {"day", "status", "priority"}:
            raise Rejected("INVALID_FIXTURE")
        day = day_value(item["day"])
        status, priority = item["status"], item["priority"]
        if not isinstance(status, str) or not isinstance(priority, str):
            raise Rejected("INVALID_FIXTURE")
        if not start <= day < end or status not in statuses or priority not in priorities:
            raise Rejected("INVALID_FIXTURE")
        days[day] += 1
        statuses[status] += 1
        priorities[priority] += 1
    return {
        "start": start.isoformat(),
        "end": end.isoformat(),
        "timezone": "UTC",
        "cohort_definition": "TICKETS_CREATED_IN_WINDOW_CURRENT_STATE",
        "total_created": len(tickets),
        "status_counts": dict(statuses),
        "priority_counts": dict(priorities),
        "created_by_day": [{"day": d.isoformat(), "count": days[d]} for d in sorted(days)],
    }


def load_expectations(fixture):
    if not isinstance(fixture, dict) or set(fixture) != {
        "synthetic_only", "start", "end", "tenant_a", "tenant_b"
    } or fixture["synthetic_only"] is not True:
        raise Rejected("INVALID_FIXTURE")
    start, end = day_value(fixture["start"]), day_value(fixture["end"])
    if not 1 <= (end - start).days <= 90:
        raise Rejected("INVALID_FIXTURE")
    a, b = (cohort(fixture[k], start, end) for k in ("tenant_a", "tenant_b"))
    if a["total_created"] == b["total_created"]:
        raise Rejected("SYNTHETIC_COUNTS_MUST_DIFFER")
    return a, b


def secure_read_tokens(token_dir):
    """Open fixed regular files only, privately owned, without following symlinks."""
    try:
        dirfd = os.open(token_dir, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            info = os.fstat(dirfd)
            if info.st_uid != os.getuid() or info.st_mode & 0o077:
                raise Rejected("TOKEN_DIRECTORY_NOT_PRIVATE")
            tokens = []
            for filename in TOKEN_FILES:
                fd = os.open(filename, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=dirfd)
                with os.fdopen(fd, "rb") as handle:
                    info = os.fstat(handle.fileno())
                    if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
                        raise Rejected("TOKEN_FILE_NOT_PRIVATE")
                    raw = handle.read(8193)
                if len(raw) > 8192:
                    raise Rejected("INVALID_TOKEN_INPUT")
                value = raw.decode("ascii").strip()
                if not JWT_SHAPE.fullmatch(value):
                    raise Rejected("INVALID_TOKEN_INPUT")
                tokens.append(value)
            if len(set(tokens)) != len(tokens):
                raise Rejected("TOKENS_MUST_DIFFER")
            return tuple(tokens)
        finally:
            os.close(dirfd)
    except Rejected:
        raise
    except (OSError, UnicodeError):
        raise Rejected("TOKEN_INPUT_UNAVAILABLE") from None


def require_match(response, expected, code):
    status, cache, body = response
    if status != 200 or {term.strip().lower() for term in cache.split(",")} != {"private", "no-store"}:
        raise Rejected(code)
    if not isinstance(body, dict):
        raise Rejected(code)
    measured = dict(body)
    stamp = measured.pop("generated_at", None)
    try:
        when = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
        if when.utcoffset() != timezone.utc.utcoffset(when):
            raise ValueError
    except (TypeError, ValueError, AttributeError):
        raise Rejected(code) from None
    # Canonical JSON comparison also rejects booleans/floats in integer fields and any extra fields.
    if json.dumps(measured, sort_keys=True) != json.dumps(expected, sort_keys=True):
        raise Rejected(code)


def accept(fixture, tokens, *, read=get):
    a, b = load_expectations(fixture)
    route = "/v1/dashboards/tickets/summary?" + urlencode({"start": a["start"], "end": a["end"]})
    status, _cache, body = read("/health/ready", None)
    if status != 200 or body != {"status": "database-ready", "production_authorized": "false"}:
        raise Rejected(CODES[0])
    for token, expected_status, expected_detail, code in (
        (None, 401, "BEARER_TOKEN_REQUIRED", CODES[1]),
        (tokens[2], 403, "POLICY_DENY", CODES[2]),
    ):
        status, _cache, body = read(route, token)
        if status != expected_status or body != {"detail": expected_detail}:
            raise Rejected(code)
    require_match(read(route, tokens[0]), a, CODES[3])
    require_match(read(route, tokens[1]), b, CODES[4])
    return {
        "status": "PASS",
        "scope": "SUPPORT_DASHBOARD_LOOPBACK_READ_ONLY",
        "checks": list(CODES),
        "runtime_provenance": "OPERATOR_EVIDENCE_REQUIRED",
        "production_authorized": False,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixture", type=Path, required=True, help="Synthetic cohort manifest")
    parser.add_argument("--token-dir", type=Path, required=True, help="Private directory with three short-lived staging JWT files")
    args = parser.parse_args(argv)
    try:
        with args.fixture.open("rb") as handle:
            raw = handle.read(MAX_BODY + 1)
        if len(raw) > MAX_BODY:
            raise Rejected("INVALID_FIXTURE")
        fixture = json.loads(raw, object_pairs_hook=strict_object)
        # Reject fixture before accessing token files or opening a connection.
        load_expectations(fixture)
        tokens = secure_read_tokens(args.token_dir)
        print(json.dumps(accept(fixture, tokens), sort_keys=True))
    except Rejected as exc:
        print(json.dumps({"status": "FAIL", "check": str(exc), "production_authorized": False}), file=sys.stderr)
        return 1
    except (OSError, ValueError):
        print(json.dumps({"status": "FAIL", "check": "FIXTURE_UNAVAILABLE", "production_authorized": False}), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
