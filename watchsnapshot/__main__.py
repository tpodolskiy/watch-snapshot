"""Watch Snapshot command line. Call python -m watchsnapshot --help."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import datetime as dt
import json
import os
from pathlib import Path
import stat
import sys
import tempfile
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .contract import ContractError, format_report, inspect_file, inspect_snapshot
from .snapshot import MAX_DAYS, PullError, collect

OFFICIAL_ORIGIN = "https://personal.connectapi.garmin.com"


def load_key(env=os.environ):
    direct, keyfile = env.get("GARMIN_PERSONAL_API_KEY"), env.get("GARMIN_API_KEY_FILE")
    if direct is not None and keyfile is not None:
        raise PullError("Set only one of GARMIN_PERSONAL_API_KEY and GARMIN_API_KEY_FILE.")
    if keyfile is not None:
        try:
            if not hasattr(os, "O_NOFOLLOW") or not hasattr(os, "getuid"):
                raise PullError("Secure key-file mode requires POSIX; use the environment variable.")
            path = Path(keyfile).expanduser()
            fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
            with os.fdopen(fd, "rb") as h:
                meta = os.fstat(h.fileno())
                if not stat.S_ISREG(meta.st_mode) or meta.st_uid != os.getuid() or meta.st_mode & 0o077:
                    raise PullError("The key file must be an owner-only regular file (for example, mode 0600).")
                direct = h.read(4097).decode("ascii").strip()
        except (OSError, UnicodeError, RuntimeError, ValueError):
            raise PullError("Cannot read the Garmin API key file safely.") from None
    if not direct or len(direct) > 4096 or any(not 33 <= ord(c) <= 126 for c in direct):
        raise PullError("Set a valid Garmin Personal API key; never pass it on the command line.")
    return direct


@contextmanager
def garmin_client(key):
    """No trust in ambient proxies/netrc; never send credentials to an alternate host."""
    from garmin_personal_api import GarminPersonalApiClient, PersonalApiAuthenticator
    from requests import Session

    override = os.environ.get("GARMIN_PERSONAL_API_BASE_URL")
    if override is not None and override.rstrip("/") != OFFICIAL_ORIGIN:
        raise PullError("An alternate Garmin API base URL is not supported.")

    class OfficialSession(Session):
        def __init__(self):
            super().__init__()
            self.trust_env = False

        def request(self, method, url, **kwargs):
            parts = urlsplit(url)
            if (parts.scheme, parts.netloc) != ("https", "personal.connectapi.garmin.com"):
                raise PullError("Refused an unexpected Garmin API destination.")
            kwargs["allow_redirects"] = False
            response = super().request(method, url, **kwargs)
            if 300 <= response.status_code < 400:
                raise PullError("Refused an unexpected Garmin API redirect.")
            return response

    with tempfile.TemporaryDirectory(prefix="watchsnapshot-") as directory:
        token_path = Path(directory) / "token.json"
        with PersonalApiAuthenticator(session=OfficialSession(), bearer_token_cache_file=token_path,
                                      timeout=20) as auth:
            token = auth.obtain_token(key, force_refresh=True)
        with GarminPersonalApiClient(token.access_token, timeout=20, session=OfficialSession()) as client:
            yield client


def write_snapshot(path, result):
    path = Path(path).expanduser()
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(prefix=".watchsnapshot-", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(result, f, allow_nan=False, separators=(",", ":"))
            f.write("\n")
            f.flush()
            os.fsync(f.fileno())
        os.replace(temp, path)
    finally:
        Path(temp).unlink(missing_ok=True)


def iso_date(value):
    try:
        day = dt.date.fromisoformat(value)
        if day.isoformat() != value:
            raise ValueError()
        return day
    except ValueError:
        raise argparse.ArgumentTypeError("Use YYYY-MM-DD.") from None


def main(argv=None, *, client_factory=garmin_client, environ=os.environ, now=None):
    parser = argparse.ArgumentParser(prog="watchsnapshot", description="Export private Garmin Connect summaries.")
    commands = parser.add_subparsers(dest="command", required=True)
    pull = commands.add_parser("pull", help="Fetch a summary snapshot using the official Garmin Personal API.")
    pull.add_argument("--days", type=int, help="Number of inclusive calendar days (default 14).")
    pull.add_argument("--start", type=iso_date, help="Inclusive date (requires --end; excludes --days).")
    pull.add_argument("--end", type=iso_date, help="Inclusive date (requires --start; excludes --days).")
    pull.add_argument("--timezone", default="UTC", help="IANA zone to calculate today (default UTC).")
    pull.add_argument("--out", required=True, help="Local snapshot JSON file path (keep it private).")
    pull.add_argument("--accept-partial", action="store_true",
                      help="Explicitly allow replacing the file when some endpoints fail.")
    serve = commands.add_parser("serve", help="Open a loopback-only dashboard; optionally refresh in the background.")
    serve.add_argument("--out", required=True, help="Private snapshot file to read or refresh.")
    serve.add_argument("--port", type=int, default=8765, help="Loopback TCP port (default 8765).")
    serve.add_argument("--sync-minutes", type=int, help="Opt into Garmin refresh on startup and at this interval (15–1440).")
    serve.add_argument("--days", type=int, default=28, help="Rolling window in days (default 28).")
    serve.add_argument("--overlap", type=int, help="Recent days to refetch (default 3 or the window, if shorter).")
    serve.add_argument("--timezone", default="UTC", help="IANA zone for the sync window.")
    inspect = commands.add_parser("inspect", help="Validate a local snapshot and report coverage without showing readings.")
    inspect.add_argument("path", help="Path to a local Watch Snapshot JSON file.")
    inspect.add_argument("--json", action="store_true", dest="json_mode", help="Print a JSON coverage report.")
    args = parser.parse_args(argv)
    if args.command == "inspect":
        try:
            summary = inspect_file(args.path)
        except ContractError as exc:
            print(str(exc), file=sys.stderr)
            return 1
        print(json.dumps(summary, indent=2) if args.json_mode else format_report(summary))
        return 0
    try:
        zone = ZoneInfo(args.timezone)
    except (ZoneInfoNotFoundError, ValueError):
        parser.error("Unknown IANA timezone.")
    if args.command == "serve":
        from .local import refresh, run

        overlap = args.overlap if args.overlap is not None else min(3, args.days)
        if not 1 <= overlap <= args.days <= MAX_DAYS or not 1 <= args.port <= 65535:
            parser.error("Choose a valid port and 1 <= overlap <= days <= 366.")
        if args.sync_minutes is not None and not 15 <= args.sync_minutes <= 1440:
            parser.error("--sync-minutes must be between 15 and 1440.")
        path = Path(args.out).expanduser()
        try:
            # Static/demo build inputs must never be used as the private output path.
            checkout = Path(__file__).resolve().parent.parent
            if args.sync_minutes and path.resolve().is_relative_to(checkout):
                raise PullError("Save the private snapshot outside the project and its publish directories.")
            task = None
            if args.sync_minutes is not None:
                key = load_key(environ)

                def task():
                    day = (now or dt.datetime.now(dt.timezone.utc)).astimezone(zone).date()
                    refresh(path, day, args.days, overlap, client_factory, key, write=write_snapshot)

            run(path, args.port, task, (args.sync_minutes or 60) * 60)
            return 0
        except PullError as exc:
            print(str(exc), file=sys.stderr)
            return 1
        except OSError:
            print("Could not open the private dashboard. Check whether the port is in use.", file=sys.stderr)
            return 1
        except KeyboardInterrupt:
            return 0
    today = (now or dt.datetime.now(dt.timezone.utc)).astimezone(zone).date()
    if args.start is not None or args.end is not None:
        if not (args.start and args.end) or args.days is not None:
            parser.error("Provide both --start and --end, without --days.")
        begin, end = args.start, args.end
    else:
        count = args.days if args.days is not None else 14
        if not 1 <= count <= MAX_DAYS:
            parser.error(f"--days must be between 1 and {MAX_DAYS}.")
        end, begin = today, today - dt.timedelta(days=count - 1)
    if end > today or not 1 <= (end - begin).days + 1 <= MAX_DAYS:
        parser.error(f"Choose a past or current window of 1 to {MAX_DAYS} days.")
    try:
        key = load_key(environ)
        with client_factory(key) as client:
            result = collect(client, begin, end, accept_partial=args.accept_partial)
        try:
            inspect_snapshot(result)
        except ContractError:
            raise PullError("Garmin summary exceeded the expected bounds. Try a shorter window; no snapshot was replaced.") from None
        target = Path(args.out).expanduser()
        if not result["daily"] and not result["activities"] and os.path.lexists(target):
            raise PullError("Garmin returned no usable records. Existing snapshot kept; use a different --out to save an empty window.")
        write_snapshot(target, result)
    except PullError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("Garmin pull interrupted.", file=sys.stderr)
        return 130
    except Exception as exc:
        # Network and SDK exceptions may include bodies, URLs or credentials.
        code = getattr(exc, "status_code", None)
        tip = {401: "Garmin rejected the API key.", 403: "Garmin denied API access.",
               429: "Garmin rate limited the pull; wait before retrying."}
        print(tip.get(code, "Garmin pull or local write failed. Check the setup and try again."), file=sys.stderr)
        return 1
    print(f"Snapshot written: {len(result['daily'])} daily summaries, {len(result['activities'])} workouts, "
          f"{len(result['warnings'])} warnings.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
