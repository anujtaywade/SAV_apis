"""Schedule API calls for a comma-separated list of timestamps.

The script accepts times in 24-hour ``HH:MM:SS`` format and calls the configured
API URL at those times on the selected date. Duplicate timestamps are preserved:
if a timestamp appears three times, three API calls are submitted concurrently at
that second.
"""

from __future__ import annotations

import argparse
import logging
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, time as datetime_time, timedelta
from typing import Iterable
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


API_URL = "https://ifconfig.co/ip"
DEFAULT_TIMEOUT_SECONDS = 10
LOG_FORMAT = "%(asctime)s: %(levelname)s: %(message)s"


def configure_logging(log_file: str | None = None) -> None:
    """Configure console logging and, optionally, file logging."""
    handlers: list[logging.Handler] = [logging.StreamHandler()]
    if log_file:
        handlers.append(logging.FileHandler(log_file, encoding="utf-8"))

    logging.basicConfig(
        level=logging.INFO,
        format=LOG_FORMAT,
        handlers=handlers,
        force=True,
    )


def parse_timestamp(value: str) -> datetime_time:
    """Parse one timestamp in HH:MM:SS format."""
    try:
        return datetime.strptime(value.strip(), "%H:%M:%S").time()
    except ValueError as exc:
        raise ValueError(f"Invalid timestamp '{value}'. Expected HH:MM:SS.") from exc


def parse_timestamp_list(raw_timestamps: str) -> list[datetime_time]:
    """Parse a comma-separated timestamp list while preserving duplicates."""
    if not raw_timestamps or not raw_timestamps.strip():
        raise ValueError("Timestamp list cannot be empty.")

    return [parse_timestamp(item) for item in raw_timestamps.split(",") if item.strip()]


def build_schedule(
    timestamps: Iterable[datetime_time],
    schedule_date: date | None = None,
) -> list[datetime]:
    """Combine times with a date and return scheduled datetimes in ascending order."""
    selected_date = schedule_date or date.today()
    return sorted(datetime.combine(selected_date, timestamp) for timestamp in timestamps)


def group_schedule(scheduled_times: Iterable[datetime]) -> list[tuple[datetime, int]]:
    """Group scheduled datetimes and count duplicate occurrences."""
    counts = Counter(scheduled_times)
    return sorted(counts.items(), key=lambda item: item[0])


def wait_until(target: datetime, now_func=datetime.now, sleep_func=time.sleep) -> None:
    """Sleep until the target datetime, using short sleeps near the deadline."""
    while True:
        remaining_seconds = (target - now_func()).total_seconds()
        if remaining_seconds <= 0:
            return
        sleep_func(min(remaining_seconds, 0.25))


def call_api(
    scheduled_time: datetime,
    api_url: str = API_URL,
    timeout_seconds: int = DEFAULT_TIMEOUT_SECONDS,
) -> bool:
    """Call the API URL once and log success or failure for the scheduled time."""
    request = Request(api_url, headers={"User-Agent": "curl/8.0 timestamp-scheduler"})

    try:
        with urlopen(request, timeout=timeout_seconds) as response:
            body = response.read().decode("utf-8", errors="replace").strip()
        logging.info(
            "%s: Successfully called API at %s. Response: %s",
            scheduled_time.strftime("%Y-%m-%d %H:%M:%S"),
            api_url,
            body,
        )
        return True
    except HTTPError as exc:
        logging.error(
            "%s: API call failed at %s with HTTP %s: %s",
            scheduled_time.strftime("%Y-%m-%d %H:%M:%S"),
            api_url,
            exc.code,
            exc.reason,
        )
    except URLError as exc:
        logging.error(
            "%s: API call failed at %s due to network error: %s",
            scheduled_time.strftime("%Y-%m-%d %H:%M:%S"),
            api_url,
            exc.reason,
        )
    except TimeoutError:
        logging.error(
            "%s: API call timed out at %s",
            scheduled_time.strftime("%Y-%m-%d %H:%M:%S"),
            api_url,
        )
    except Exception as exc:  # Defensive logging keeps the scheduler alive.
        logging.exception(
            "%s: Unexpected API call failure at %s: %s",
            scheduled_time.strftime("%Y-%m-%d %H:%M:%S"),
            api_url,
            exc,
        )

    return False


def run_schedule(
    scheduled_times: Iterable[datetime],
    api_url: str = API_URL,
    timeout_seconds: int = DEFAULT_TIMEOUT_SECONDS,
    max_workers: int | None = None,
) -> list[bool]:
    """Run all scheduled API calls and return a success flag for each call."""
    grouped_times = group_schedule(scheduled_times)
    if not grouped_times:
        logging.warning("No timestamps were provided.")
        return []

    total_calls = sum(count for _, count in grouped_times)
    worker_count = max_workers or max(1, min(total_calls, 32))
    futures = []

    with ThreadPoolExecutor(max_workers=worker_count) as executor:
        for scheduled_time, call_count in grouped_times:
            wait_until(scheduled_time)
            logging.info(
                "%s: Dispatching %s API call(s).",
                scheduled_time.strftime("%Y-%m-%d %H:%M:%S"),
                call_count,
            )
            for _ in range(call_count):
                futures.append(
                    executor.submit(call_api, scheduled_time, api_url, timeout_seconds)
                )

        return [future.result() for future in as_completed(futures)]


def generate_test_timestamps(
    count: int = 5,
    start_after_seconds: int = 5,
    interval_seconds: int = 2,
    duplicates: int = 1,
    start_time: datetime | None = None,
) -> str:
    """Generate a comma-separated timestamp list for local testing."""
    if count < 1:
        raise ValueError("count must be at least 1.")
    if duplicates < 1:
        raise ValueError("duplicates must be at least 1.")
    if interval_seconds < 0:
        raise ValueError("interval_seconds cannot be negative.")

    base = start_time or datetime.now()
    values: list[str] = []
    for index in range(count):
        timestamp = base + timedelta(
            seconds=start_after_seconds + (index * interval_seconds)
        )
        values.extend([timestamp.strftime("%H:%M:%S")] * duplicates)
    return ",".join(values)


def build_arg_parser() -> argparse.ArgumentParser:
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        description="Call ifconfig.co at each supplied HH:MM:SS timestamp."
    )
    parser.add_argument(
        "timestamps",
        nargs="?",
        help="Comma-separated timestamps, for example 09:15:25,13:45:09,13:45:09",
    )
    parser.add_argument(
        "--timestamps",
        dest="timestamps_option",
        help="Comma-separated timestamps. Overrides the positional value.",
    )
    parser.add_argument(
        "--date",
        help="Schedule date in YYYY-MM-DD format. Defaults to today.",
    )
    parser.add_argument(
        "--api-url",
        default=API_URL,
        help=f"API URL to call. Defaults to {API_URL}.",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=DEFAULT_TIMEOUT_SECONDS,
        help="HTTP timeout in seconds.",
    )
    parser.add_argument(
        "--log-file",
        help="Optional path to also write logs to a file.",
    )
    parser.add_argument(
        "--generate",
        action="store_true",
        help="Print generated test timestamps and exit.",
    )
    parser.add_argument("--generate-count", type=int, default=5)
    parser.add_argument("--generate-start-after", type=int, default=5)
    parser.add_argument("--generate-interval", type=int, default=2)
    parser.add_argument("--generate-duplicates", type=int, default=1)
    return parser


def parse_schedule_date(raw_date: str | None) -> date:
    """Parse YYYY-MM-DD date input or return today's date."""
    if not raw_date:
        return date.today()
    try:
        return datetime.strptime(raw_date, "%Y-%m-%d").date()
    except ValueError as exc:
        raise ValueError(f"Invalid date '{raw_date}'. Expected YYYY-MM-DD.") from exc


def main(argv: list[str] | None = None) -> int:
    """Command-line entry point."""
    parser = build_arg_parser()
    args = parser.parse_args(argv)
    configure_logging(args.log_file)

    if args.generate:
        print(
            generate_test_timestamps(
                count=args.generate_count,
                start_after_seconds=args.generate_start_after,
                interval_seconds=args.generate_interval,
                duplicates=args.generate_duplicates,
            )
        )
        return 0

    raw_timestamps = args.timestamps_option or args.timestamps
    if not raw_timestamps:
        parser.error("Provide timestamps or use --generate to create test input.")

    try:
        timestamps = parse_timestamp_list(raw_timestamps)
        schedule_date = parse_schedule_date(args.date)
    except ValueError as exc:
        logging.error(str(exc))
        return 2

    scheduled_times = build_schedule(timestamps, schedule_date)
    results = run_schedule(
        scheduled_times,
        api_url=args.api_url,
        timeout_seconds=args.timeout,
    )

    failed_calls = results.count(False)
    if failed_calls:
        logging.warning("%s API call(s) failed.", failed_calls)
        return 1

    logging.info("All %s API call(s) completed successfully.", len(results))
    return 0


if __name__ == "__main__":
    sys.exit(main())

