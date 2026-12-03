"""Opt-in stdio MCP tools over a fixed local snapshot. No Garmin API key or HTTP server."""
import argparse
import datetime as dt
from pathlib import Path
from typing import Annotated, Any

from .contract import ContractError
from .local import private_snapshot


def report(snapshot, days):
    if type(days) is not int or not 1 <= days <= 90:
        raise ValueError("Choose 1–90 days.")
    last = dt.date.fromisoformat(snapshot["window"]["end"])
    floor = dt.date.fromisoformat(snapshot["window"]["start"])
    partial = bool(snapshot["warnings"])
    totals = {
        "training_minutes": ("activities", "duration_minutes", sum),
        "sleep_minutes_average": ("daily", "sleep_minutes", lambda xs: sum(xs) / len(xs)),
        "hrv_ms_average": ("daily", "hrv_ms", lambda xs: sum(xs) / len(xs)),
        "resting_hr_bpm_average": ("daily", "resting_hr_bpm", lambda xs: sum(xs) / len(xs)),
    }

    def describe(end):
        start = end - dt.timedelta(days=days - 1)
        covered = max(0, (end - max(start, floor)).days + 1)
        rows = {key: [r for r in snapshot[key] if start.isoformat() <= r["date"] <= end.isoformat()]
                for key in ("daily", "activities")}
        count = len(rows["activities"])
        metrics = {"workouts": {"value": count if covered else None,
                                "recorded": covered, "possible": days, "complete": not partial and covered == days}}
        for name, (group, field, combine) in totals.items():
            values = [r[field] for r in rows[group] if field in r]
            possible = count if group == "activities" else days
            complete = not partial and covered == days and len(values) == possible
            metrics[name] = {"value": round(combine(values), 2) if values else (0 if complete and possible == 0 else None),
                             "recorded": len(values), "possible": possible, "complete": complete}
        return {"start": start.isoformat(), "end": end.isoformat(), "metrics": metrics}

    selected = describe(last)
    prior = describe(last - dt.timedelta(days=days))
    delta = {key: round(val["value"] - prior["metrics"][key]["value"], 2)
             if val["complete"] and prior["metrics"][key]["complete"] else None
             for key, val in selected["metrics"].items()}
    return {"generated_at": snapshot["generated_at"], "warnings_present": partial,
            "selected": selected, "previous": prior, "change": delta}


def recent(snapshot, limit):
    if type(limit) is not int or not 1 <= limit <= 20:
        raise ValueError("Choose 1–20 workouts.")
    return {"generated_at": snapshot["generated_at"], "warnings_present": bool(snapshot["warnings"]),
            "workouts": sorted(snapshot["activities"], key=lambda row: row["date"], reverse=True)[:limit],
            "note": "Calendar dates only. Order within a date is unspecified."}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", required=True, help="Local owner-only Watch Snapshot JSON.")
    args = parser.parse_args(argv)
    try:
        from mcp.server.mcpserver import MCPServer
        from mcp.server.mcpserver.exceptions import ToolError
        from mcp.types import ToolAnnotations
        from pydantic import Field
    except ImportError:
        parser.exit(1, "Install the optional requirements-mcp.txt in your environment.\n")
    path = Path(args.snapshot).expanduser().absolute()
    server = MCPServer("Watch Snapshot", instructions="Read only the cached snapshot. Check generated_at and coverage. "
                       "Do not infer missing metrics or diagnose medical conditions.", log_level="WARNING")
    annotations = ToolAnnotations(read_only_hint=True, destructive_hint=False, open_world_hint=False, idempotent_hint=True)

    def data():
        try:
            return private_snapshot(path)
        except (ContractError, OSError):
            raise ToolError("No valid private snapshot is available.") from None

    @server.tool(annotations=annotations, structured_output=True)
    def compare_training_periods(days: Annotated[int, Field(ge=1, le=90, strict=True)] = 14) -> dict[str, Any]:
        """Compare equal calendar periods ending at the snapshot's latest day; includes coverage."""
        return report(data(), days)

    @server.tool(annotations=annotations, structured_output=True)
    def recent_workouts(limit: Annotated[int, Field(ge=1, le=20, strict=True)] = 5) -> dict[str, Any]:
        """Return up to 20 normalized workout summaries; no route, GPS or raw Garmin IDs."""
        return recent(data(), limit)

    server.run("stdio")


if __name__ == "__main__":
    main()
