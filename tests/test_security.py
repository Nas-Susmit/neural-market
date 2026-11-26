"""Defensive checks for request validation and bounded API work."""

import asyncio
import json
import unittest
from threading import BoundedSemaphore

from fastapi import HTTPException

from forecast_api import app, work_slot


def post_planner(data):
    """Exercise the API as an ASGI app without an external service or test dependency."""

    async def request():
        payload = json.dumps(data).encode()
        sent = []
        path = "/v1/planning/loan"
        scope = {
            "type": "http",
            "asgi": {"version": "3.0"},
            "http_version": "1.1",
            "scheme": "http",
            "method": "POST",
            "path": path,
            "root_path": "",
            "raw_path": path.encode(),
            "query_string": b"",
            "headers": [(b"content-type", b"application/json"),
                        (b"content-length", str(len(payload)).encode())],
            "server": ("localhost", 8000),
            "client": ("127.0.0.1", 1234),
        }
        received = False

        async def receive():
            nonlocal received
            if received:
                return {"type": "http.disconnect"}
            received = True
            return {"type": "http.request", "body": payload, "more_body": False}

        async def send(event):
            sent.append(event)

        await app(scope, receive, send)
        return sent[0]["status"], b"".join(event.get("body", b"") for event in sent)

    return asyncio.run(request())


class DefensiveAPITests(unittest.TestCase):
    def test_normal_calculation_still_succeeds(self):
        status, response = post_planner({"principal": 1200, "months": 12, "rate": 0})
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(response)[0]["value"], 100)

    def test_request_size_limit(self):
        status, _ = post_planner({"padding": "a" * 17000})
        self.assertEqual(status, 413)

    def test_invalid_value_is_omitted_from_response(self):
        status, response = post_planner({"principal": "example personal input", "months": 12, "rate": 0})
        self.assertEqual(status, 422)
        self.assertNotIn(b"example personal input", response)

    def test_planning_field_count_is_bounded(self):
        status, _ = post_planner({f"field_{i}": i for i in range(13)})
        self.assertEqual(status, 422)

    def test_work_slot_rejects_busy_and_releases_on_failure(self):
        slots = BoundedSemaphore(1)
        with self.assertRaises(RuntimeError):
            with work_slot(slots):
                with self.assertRaises(HTTPException) as busy:
                    with work_slot(slots):
                        self.fail("Busy work slot was acquired")
                self.assertEqual(busy.exception.status_code, 503)
                self.assertEqual(busy.exception.headers["Retry-After"], "5")
                raise RuntimeError("Simulated task failure")
        with work_slot(slots):
            pass
