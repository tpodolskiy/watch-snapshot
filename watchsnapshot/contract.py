"""Strict, local-only validation and data-free coverage reports for snapshot v1."""
import datetime as dt
import json
import math
import os
from pathlib import Path
import re
import stat

MAX_BYTES = 5 * 1024 * 1024
MAX_WINDOW_DAYS = 3660
MAX_ACTIVITIES = 15000
MAX_WARNINGS = 500
MAX_WARNING_CHARS = 300

DAILY_MAX = {
    "sleep_minutes": 1440,
    "sleep_score": 100,
    "hrv_ms": 10000,
    "body_battery_charged": 1000,
    "body_battery_drained": 1000,
    "resting_hr_bpm": 400,
    "steps": 1000000,
}
ACTIVITY_MAX = {
    "duration_minutes": 525600,
    "distance_km": 100000,
    "avg_hr_bpm": 400,
}
TOP = {"schema_version", "source", "generated_at", "window", "daily", "activities", "warnings"}
DAY = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
TIME = re.compile(
    r"[0-9]{4}-[0-9]{2}-[0-9]{2}T(?:[01][0-9]|2[0-3]):[0-5][0-9]:[0-5][0-9]"
    r"(?:\.[0-9]+)?(?:Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])"
)
SLUG = re.compile(r"[a-z0-9][a-z0-9_-]{0,63}")


class ContractError(ValueError):
    """An error whose message is safe to disclose; never carries input values."""


def _reject_constant(_):
    raise ContractError("Snapshot is not valid JSON.")


def _unique_keys(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ContractError("Snapshot contains duplicate JSON keys.")
        obj[key] = value
    return obj


def _date(value):
    if not isinstance(value, str) or not DAY.fullmatch(value):
        raise ContractError("Snapshot contains an invalid calendar date.")
    try:
        return dt.date.fromisoformat(value)
    except ValueError:
        raise ContractError("Snapshot contains an invalid calendar date.") from None


def _require_timestamp(value):
    if not isinstance(value, str) or not 20 <= len(value) <= 40 or not TIME.fullmatch(value):
        raise ContractError("Snapshot contains an invalid generation timestamp.")
    try:
        dt.datetime.fromisoformat(value)
    except ValueError:
        raise ContractError("Snapshot contains an invalid generation timestamp.") from None


def _plain_object(value, required, optional=()):
    if (not isinstance(value, dict) or not required <= value.keys() or
            any(k not in required and k not in optional for k in value)):
        raise ContractError("Snapshot has missing or unsupported fields.")


def _coverage_row(row, bounds, counts, *, window, required):
    _plain_object(row, required, bounds)
    day = _date(row["date"])
    if not window[0] <= day <= window[1]:
        raise ContractError("Snapshot contains a record outside its date window.")
    for key, cap in bounds.items():
        if key not in row:
            continue
        value = row[key]
        if (type(value) not in (int, float) or not 0 <= value <= cap or
                not math.isfinite(value)):
            raise ContractError("Snapshot contains an invalid numeric metric.")
        counts[key] += 1
    return day


def inspect_snapshot(data):
    """Return counts only; never return rows, values, or warning text."""
    _plain_object(data, TOP)
    if type(data["schema_version"]) not in (int, float) or data["schema_version"] != 1:
        raise ContractError("Expected Watch Snapshot schema version 1.")
    if data["source"] not in ("garmin", "synthetic"):
        raise ContractError("Snapshot has an unsupported source.")
    _require_timestamp(data["generated_at"])
    _plain_object(data["window"], {"start", "end"})
    window = _date(data["window"]["start"]), _date(data["window"]["end"])
    days = (window[1] - window[0]).days + 1
    if not 1 <= days <= MAX_WINDOW_DAYS:
        raise ContractError("Snapshot date window is reversed or too long.")
    daily, activities, warnings = data["daily"], data["activities"], data["warnings"]
    if not isinstance(daily, list) or len(daily) > days:
        raise ContractError("Snapshot has an invalid daily record count.")
    if not isinstance(activities, list) or len(activities) > MAX_ACTIVITIES:
        raise ContractError("Snapshot has an invalid activity record count.")
    if (not isinstance(warnings, list) or len(warnings) > MAX_WARNINGS or
            any(not isinstance(s, str) or not 1 <= len(s) <= MAX_WARNING_CHARS or
                any(0xD800 <= ord(c) <= 0xDFFF for c in s) for s in warnings)):
        raise ContractError("Snapshot has invalid warnings.")
    seen = set()
    daily_counts = dict.fromkeys(DAILY_MAX, 0)
    activity_counts = dict.fromkeys(ACTIVITY_MAX, 0)
    for row in daily:
        day = _coverage_row(row, DAILY_MAX, daily_counts, window=window, required={"date"})
        if day in seen:
            raise ContractError("Snapshot contains duplicate daily dates.")
        seen.add(day)
    for row in activities:
        _coverage_row(row, ACTIVITY_MAX, activity_counts, window=window, required={"date", "type"})
        if not isinstance(row["type"], str) or not SLUG.fullmatch(row["type"]):
            raise ContractError("Snapshot contains an invalid activity type.")
    return {
        "schema_version": 1,
        "source": data["source"],
        "window": {"start": window[0].isoformat(), "end": window[1].isoformat(), "days": days},
        "daily_rows": len(daily),
        "activities": len(activities),
        "coverage": {"daily": daily_counts, "activities": activity_counts},
        "warning_count": len(warnings),
    }


def read_snapshot(path, *, owner_only=False):
    """Read a bounded local regular file, rejecting non-JSON and duplicate keys."""
    try:
        fd = os.open(Path(path).expanduser(), os.O_RDONLY |
                     getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_NOFOLLOW", 0) |
                     getattr(os, "O_BINARY", 0))
        with os.fdopen(fd, "rb") as stream:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode):
                raise ContractError("Snapshot input must be a regular local file.")
            if owner_only and os.name == "posix" and (info.st_mode & 0o077 or info.st_uid != os.getuid()):
                raise ContractError("Use an owner-only snapshot file (mode 0600).")
            if info.st_size > MAX_BYTES:
                raise ContractError("Snapshot exceeds the 5 MiB input limit.")
            payload = stream.read(MAX_BYTES + 1)
    except (OSError, RuntimeError, ValueError) as exc:
        if isinstance(exc, ContractError):
            raise
        raise ContractError("Could not read the snapshot file.") from None
    if len(payload) > MAX_BYTES:
        raise ContractError("Snapshot exceeds the 5 MiB input limit.")
    try:
        data = json.loads(payload.decode("utf-8"), object_pairs_hook=_unique_keys,
                          parse_constant=_reject_constant)
    except ContractError:
        raise
    except (ValueError, RecursionError):
        raise ContractError("Snapshot is not valid UTF-8 JSON.") from None
    inspect_snapshot(data)
    return data


def inspect_file(path):
    return inspect_snapshot(read_snapshot(path))


def format_report(summary):
    """Use only the fixed keys, counts and validated dates of an inspection report."""
    w = summary["window"]
    lines = [
        f"Watch Snapshot v{summary['schema_version']} ({summary['source']})",
        f"Window: {w['start']} through {w['end']} ({w['days']} days)",
        f"Daily rows: {summary['daily_rows']}; Activities: {summary['activities']}; "
        f"Warnings: {summary['warning_count']}",
        "Daily metric coverage (recorded days / window days):",
    ]
    lines += [f"  {key}: {count}/{w['days']}" for key, count in summary["coverage"]["daily"].items()]
    lines.append("Activity metric coverage (records with metric / total records):")
    lines += [f"  {key}: {count}/{summary['activities']}"
              for key, count in summary["coverage"]["activities"].items()]
    return "\n".join(lines)
