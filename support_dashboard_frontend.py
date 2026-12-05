"""Read-only Streamlit backend client for deployment on the staging host."""
from datetime import date, datetime, timezone
import json
import re
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

STAGING_ORIGIN = "http://127.0.0.1:18080"
STATUS_KEYS = ("OPEN", "IN_PROGRESS", "WAITING_CUSTOMER", "RESOLVED", "CLOSED")
PRIORITY_KEYS = ("LOW", "MEDIUM", "HIGH", "CRITICAL")
JWT_SHAPE = re.compile(r"[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+")
MAX_BODY = 32768


class DashboardUnavailable(Exception):
    """Never carry upstream text, request data or credentials."""


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def validate_origin(origin):
    """Only the approved same-host staging listener, never remote/public URLs."""
    if origin != STAGING_ORIGIN:
        raise DashboardUnavailable()


def session_access_token(user):
    """Only the per-session OIDC access token exposed by Streamlit, never ID tokens."""
    if not getattr(user, "is_logged_in", False):
        return None
    token = getattr(getattr(user, "tokens", None), "access", None)
    if not isinstance(token, str) or len(token) > 8192 or not JWT_SHAPE.fullmatch(token):
        return None
    return token


def strict_json_object(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError()
    return obj


def _validate_summary(summary, start, end):
    def count(n):
        return type(n) is int and 0 <= n <= 2**63 - 1

    if not isinstance(summary, dict) or set(summary) != {
        "start", "end", "timezone", "cohort_definition", "total_created",
        "status_counts", "priority_counts", "created_by_day", "generated_at",
    }:
        raise DashboardUnavailable()
    if (summary["start"] != start.isoformat() or summary["end"] != end.isoformat()
            or summary["timezone"] != "UTC"
            or summary["cohort_definition"] != "TICKETS_CREATED_IN_WINDOW_CURRENT_STATE"):
        raise DashboardUnavailable()
    total = summary["total_created"]
    if not count(total):
        raise DashboardUnavailable()
    for key, allowed in (("status_counts", STATUS_KEYS), ("priority_counts", PRIORITY_KEYS)):
        group = summary[key]
        if (not isinstance(group, dict) or set(group) != set(allowed)
                or not all(count(n) for n in group.values()) or sum(group.values()) != total):
            raise DashboardUnavailable()
    rows = summary["created_by_day"]
    if not isinstance(rows, list) or len(rows) > (end - start).days:
        raise DashboardUnavailable()
    seen = set()
    amounts = []
    for row in rows:
        if not isinstance(row, dict) or set(row) != {"day", "count"} or not count(row["count"]):
            raise DashboardUnavailable()
        try:
            day = date.fromisoformat(row["day"])
        except (TypeError, ValueError):
            raise DashboardUnavailable() from None
        if not start <= day < end or day in seen or day.isoformat() != row["day"]:
            raise DashboardUnavailable()
        seen.add(day)
        amounts.append(row["count"])
    if sum(amounts) != total:
        raise DashboardUnavailable()
    try:
        stamp = datetime.fromisoformat(summary["generated_at"].replace("Z", "+00:00"))
        if stamp.utcoffset() != timezone.utc.utcoffset(stamp):
            raise ValueError()
    except (AttributeError, TypeError, ValueError):
        raise DashboardUnavailable() from None
    return summary


def read_summary(origin, token, start, end):
    validate_origin(origin)
    if (not isinstance(token, str) or len(token) > 8192 or not JWT_SHAPE.fullmatch(token)
            or type(start) is not date or type(end) is not date or not 1 <= (end - start).days <= 90):
        raise DashboardUnavailable()
    query = urlencode({"start": start.isoformat(), "end": end.isoformat()})
    request = Request(
        f"{origin}/v1/dashboards/tickets/summary?{query}",
        headers={"Accept": "application/json", "Authorization": f"Bearer {token}"},
        method="GET",
    )
    opener = build_opener(ProxyHandler({}), NoRedirect())
    try:
        with opener.open(request, timeout=5) as response:
            if (response.getcode() != 200 or response.headers.get_content_type() != "application/json"
                    or {t.strip().lower() for t in response.headers.get("Cache-Control", "").split(",")}
                    != {"private", "no-store"}):
                raise DashboardUnavailable()
            raw = response.read(MAX_BODY + 1)
            if len(raw) > MAX_BODY:
                raise DashboardUnavailable()
        return _validate_summary(json.loads(raw, object_pairs_hook=strict_json_object), start, end)
    except (URLError, OSError, ValueError):
        raise DashboardUnavailable() from None
