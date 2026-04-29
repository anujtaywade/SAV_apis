import threading
import unittest
from datetime import date, datetime, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch
from urllib.error import URLError

import timestamp


class TimestampUnitTests(unittest.TestCase):
    def test_parse_timestamp_list_preserves_duplicates(self):
        parsed = timestamp.parse_timestamp_list("09:15:25,13:45:09,13:45:09")

        self.assertEqual(
            parsed,
            [time(9, 15, 25), time(13, 45, 9), time(13, 45, 9)],
        )

    def test_parse_timestamp_rejects_invalid_format(self):
        with self.assertRaises(ValueError):
            timestamp.parse_timestamp("9:15")

    def test_build_schedule_uses_selected_date_and_sorts(self):
        scheduled = timestamp.build_schedule(
            [time(17, 22), time(9, 15, 25)],
            schedule_date=date(2026, 4, 29),
        )

    
        self.assertEqual(
            scheduled,
            [
                datetime(2026, 4, 29, 9, 15, 25),
                datetime(2026, 4, 29, 17, 22),
            ],
        )

    def test_group_schedule_counts_duplicates(self):
        scheduled_time = datetime(2026, 4, 29, 13, 45, 9)

        grouped = timestamp.group_schedule([scheduled_time, scheduled_time])

        self.assertEqual(grouped, [(scheduled_time, 2)])

    def test_generate_test_timestamps_can_create_duplicates(self):
        generated = timestamp.generate_test_timestamps(
            count=2,
            start_after_seconds=1,
            interval_seconds=1,
            duplicates=2,
            start_time=datetime(2026, 4, 29, 10, 0, 0),
        )

        self.assertEqual(generated, "10:00:01,10:00:01,10:00:02,10:00:02")

    @patch("timestamp.urlopen", side_effect=URLError("offline"))
    def test_call_api_returns_false_for_network_error(self, _mock_urlopen):
        result = timestamp.call_api(
            datetime(2026, 4, 29, 9, 15, 25),
            api_url="http://example.invalid",
            timeout_seconds=1,
        )

        self.assertFalse(result)


class CountingHandler(BaseHTTPRequestHandler):
    request_count = 0
    active_count = 0
    max_active_count = 0
    lock = threading.Lock()
    release_event = threading.Event()

    def do_GET(self):
        with self.lock:
            type(self).request_count += 1
            type(self).active_count += 1
            type(self).max_active_count = max(
                type(self).max_active_count,
                type(self).active_count,
            )
            if type(self).request_count >= 2:
                type(self).release_event.set()

        type(self).release_event.wait(timeout=2)

        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"127.0.0.1\n")

        with self.lock:
            type(self).active_count -= 1

    def log_message(self, _format, *args):
        return


class TimestampIntegrationTests(unittest.TestCase):
    def setUp(self):
        CountingHandler.request_count = 0
        CountingHandler.active_count = 0
        CountingHandler.max_active_count = 0
        CountingHandler.release_event = threading.Event()

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), CountingHandler)
        self.server_thread = threading.Thread(
            target=self.server.serve_forever,
            daemon=True,
        )
        self.server_thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.server_thread.join(timeout=2)

    def test_duplicate_timestamps_are_called_concurrently(self):
        api_url = f"http://127.0.0.1:{self.server.server_port}/ip"
        scheduled_time = datetime.now()

        results = timestamp.run_schedule(
            [scheduled_time, scheduled_time],
            api_url=api_url,
            timeout_seconds=3,
            max_workers=2,
        )

        self.assertEqual(results, [True, True])
        self.assertEqual(CountingHandler.request_count, 2)
        self.assertGreaterEqual(CountingHandler.max_active_count, 2)


if __name__ == "__main__":
    unittest.main()
