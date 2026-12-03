"""Small, bounded, allowlisted normalization from Garmin to snapshot schema v1."""
import datetime as dt
import math
import re

MAX_DAYS = 366
CHUNK_DAYS = 14
PAGE_SIZE = 50
MAX_PAGES = 20
TYPE = re.compile(r"[a-z0-9][a-z0-9_-]{0,63}")


class UpstreamDataError(ValueError):
    """The API payload did not use the documented list or wrapper shape."""


class PullError(Exception):
    """The pull failed and no new snapshot should be written."""


def date_chunks(start, end):
    if not 1 <= (end - start).days + 1 <= MAX_DAYS:
        raise ValueError(f"Date window must be between 1 and {MAX_DAYS} days.")
    while start <= end:
        last = min(start + dt.timedelta(days=CHUNK_DAYS - 1), end)
        yield start, last
        start = last + dt.timedelta(days=1)


def _rows(raw, wrappers):
    if isinstance(raw, dict):
        found = [raw[k] for k in wrappers if k in raw]
        if len(found) == 1:
            raw = found[0]
    if not isinstance(raw, list) or any(not isinstance(row, dict) for row in raw):
        raise UpstreamDataError()
    return raw


def _date(value, start, end):
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        return None
    try:
        parsed = dt.date.fromisoformat(value)
    except ValueError:
        return None
    return value if start <= parsed <= end else None


def _number(row, keys, low, high, divisor=1):
    for key in keys:
        val = row.get(key)
        if type(val) not in (int, float):
            continue
        try:
            v = val / divisor
        except OverflowError:
            continue
        if math.isfinite(v) and low <= v <= high:
            return round(v, 3)
    return None


def _select(row, fields):
    return {key: value for key, args in fields.items() if
            (value := _number(row, *args)) is not None}


FIELDS = {
    "sleep": {"sleep_minutes": (("sleepTimeSeconds", "totalSleepSeconds", "sleepDurationInSeconds"), 1, 1440, 60),
              "sleep_score": (("overallSleepScore", "sleepScoreValue"), 0, 100)},
    "hrv": {"hrv_ms": (("lastNightAvg",), 1, 1000)},
    "body_battery": {"body_battery_charged": (("charged", "bodyBatteryChargedValue"), 0, 1000),
                     "body_battery_drained": (("drained", "bodyBatteryDrainedValue"), 0, 1000)},
    "daily": {"resting_hr_bpm": (("restingHeartRate",), 1, 300),
              "steps": (("totalSteps", "steps", "stepCount"), 0, 1_000_000)},
    "steps": {"steps": (("totalSteps", "steps", "stepCount"), 0, 1_000_000)},
}
CHANNELS = (
    ("sleep", "get_daily_sleep_summaries", ("data", "dailySleepSummaries")),
    ("hrv", "get_daily_hrv_summaries", ("data", "hrvSummaries")),
    ("body_battery", "get_daily_body_battery", ("data", "bodyBatteryStats")),
    ("daily", "get_daily_summaries", ("data", "dailySummaries")),
    ("steps", "get_daily_steps", ("data", "dailySteps")),
)
ACTIVITY_FIELDS = {
    "duration_minutes": (("duration", "durationInSeconds"), 0, 60 * 24 * 30, 60),
    "distance_km": (("distance", "distanceInMeters"), 0, 100_000, 1000),
    "avg_hr_bpm": (("averageHR", "averageHeartRate"), 1, 300),
}


def _daily_values(group, row):
    values = _select(row, FIELDS[group])
    if group == "sleep":
        scores = row.get("sleepScores")
        overall = scores.get("overall") if isinstance(scores, dict) else None
        if isinstance(overall, dict):
            score = _number(overall, ("value",), 0, 100)
            if score is not None:
                values["sleep_score"] = score
    if group == "daily":
        for field in ("summary", "wellnessSummary"):
            nested = row.get(field)
            if isinstance(nested, dict):
                for k, v in _select(nested, FIELDS[group]).items():
                    values.setdefault(k, v)
    return values


def _activities(client, start, end, seen, output):
    for page in range(MAX_PAGES):
        rows = _rows(
            client.search_activities(start=page * PAGE_SIZE, limit=PAGE_SIZE,
                                     start_date=start, end_date=end),
            ("data", "activities", "items", "results"),
        )
        if len(rows) > PAGE_SIZE:
            raise UpstreamDataError()
        new = 0
        for raw in rows:
            local = raw.get("startTimeLocal")
            day = _date(local[:10], start, end) if isinstance(local, str) else None
            if day is None:
                raise UpstreamDataError()
            obj = raw.get("activityType")
            typ = obj.get("typeKey") if isinstance(obj, dict) else None
            label = typ if isinstance(typ, str) and TYPE.fullmatch(typ) else "other"
            values = _select(raw, ACTIVITY_FIELDS)
            aid = raw.get("activityId")
            # An internal-only marker is never included in the JSON.
            mark = ("id", aid) if type(aid) in (int, str) else ("fields", local, label, tuple(values.items()))
            if mark in seen:
                continue
            seen.add(mark)
            new += 1
            output.append({"date": day, "type": label, **values})
        if len(rows) < PAGE_SIZE:
            return
        if new == 0:
            break
    raise UpstreamDataError()


def collect(client, start, end, *, generated_at=None, accept_partial=False):
    """Collect a snapshot without logging upstream data or retrying authentication/quota errors."""
    dailies = {}
    activities = []
    warnings = []
    seen = set()
    successes = 0

    def report(group, first, last, exc):
        code = getattr(exc, "status_code", None)
        if code in (401, 403):
            raise PullError("Garmin rejected access. Check the Personal API key and permissions.") from None
        if code == 429:
            raise PullError("Garmin rate limited the pull. Wait before retrying or request fewer days.") from None
        detail = f"HTTP {code}" if type(code) is int and 400 <= code <= 599 else "unavailable or unrecognized response"
        msg = f"{group}: {first.isoformat()} through {last.isoformat()} ({detail})"
        if not accept_partial:
            raise PullError(f"Garmin data incomplete: {msg}. No snapshot was replaced.") from None
        warnings.append(msg)

    for first, last in date_chunks(start, end):
        for group, method, wrappers in CHANNELS:
            try:
                rows = _rows(getattr(client, method)(first, last), wrappers)
                per_chunk = {}
                for row in rows:
                    day = _date(row.get("calendarDate", row.get("date")), first, last)
                    if day is None:
                        raise UpstreamDataError()
                    v = _daily_values(group, row)
                    if v:
                        per_chunk.setdefault(day, {}).update(v)
                for day, vals in per_chunk.items():
                    dailies.setdefault(day, {}).update(vals)
                successes += 1
            except Exception as exc:
                report(group, first, last, exc)
        try:
            _activities(client, first, last, seen, activities)
            successes += 1
        except Exception as exc:
            report("activities", first, last, exc)

    # When every call failed, output would wrongly look like a verified empty window.
    if not successes or (warnings and not dailies and not activities):
        raise PullError("No usable Garmin data returned; no snapshot was replaced.")
    if not dailies and not activities:
        warnings.append("Garmin returned no usable summaries or workouts for this window.")
    timestamp = generated_at or dt.datetime.now(dt.timezone.utc)
    return {
        "schema_version": 1,
        "source": "garmin",
        "generated_at": timestamp.isoformat(timespec="seconds"),
        "window": {"start": start.isoformat(), "end": end.isoformat()},
        "daily": [{"date": day, **value} for day, value in sorted(dailies.items())],
        "activities": sorted(activities, key=lambda row: row["date"]),
        "warnings": warnings,
    }
