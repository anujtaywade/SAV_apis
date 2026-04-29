# Timestamp API Scheduler

Schedules API calls to `ifconfig.co` for a comma-separated list of timestamps in
`HH:MM:SS` format. Duplicate timestamps are preserved and dispatched in parallel
at the same second.

## Run the Script

```powershell
python timestamp.py --timestamps "09:15:25,11:58:23,13:45:09,13:45:09"
```

Optional arguments:

```powershell
python timestamp.py `
  --timestamps "09:15:25,13:45:09,13:45:09" `
  --date 2026-04-29 `
  --api-url "https://ifconfig.co/ip" `
  --timeout 10 `
  --log-file timestamp.log
```

Generate near-future timestamps for testing:

```powershell
python timestamp.py --generate --generate-count 3 --generate-duplicates 2
```

Use the generated output as input:

```powershell
python timestamp.py --timestamps "17:45:05,17:45:05,17:45:07,17:45:07"
```

## Structure

- `timestamp.py`
  - Parses command-line input.
  - Converts `HH:MM:SS` values into scheduled datetimes.
  - Groups duplicate timestamps.
  - Waits until each scheduled second.
  - Dispatches duplicate API calls concurrently with `ThreadPoolExecutor`.
  - Calls the API with `urllib.request`.
  - Logs success and failure details.
- `test_timestamp.py`
  - Unit tests for parsing, grouping, schedule generation, and API-call error
    handling.
  - Integration test using a local HTTP server to validate duplicate concurrent
    API calls without requiring internet access.

## Design Decisions

- The default API URL is stored globally as `API_URL` so it can be changed in one
  place.
- Only Python standard library modules are used. No external scheduler or HTTP
  dependency is required.
- Duplicate timestamps are counted and submitted to a thread pool at the same
  scheduled second, so calls for the same timestamp run in parallel.
- The scheduler does not wait for an earlier API request to finish before
  dispatching later timestamps. This prevents a slow request from blocking the
  rest of the day's schedule.
- Errors are logged and returned as failed call results instead of crashing the
  whole process.

## Tests

Run all tests:

```powershell
python -m unittest -v
```

The integration test starts a temporary local HTTP server and points the
scheduler to it. It does not call the real `ifconfig.co` service.
