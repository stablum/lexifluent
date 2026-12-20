"""Exercise provider status without spending quota, e.g. a delayed HTTP body."""

import threading
import unittest
from unittest import mock

from lexifluent import ai_http, task_cancel


class CorrectionStatusTests(unittest.TestCase):
    """Verify worker-local status, e.g. a slow response followed by cleanup."""

    def test_stalled_body_releases_worker(self):
        """Let the provider finish late without blocking the next correction."""
        release = threading.Event()
        req = ai_http.Request("https://example.invalid", "Test", "secret", b"private")
        self.addCleanup(release.set)
        with mock.patch.object(ai_http.request, "urlopen") as connect:
            connect.return_value.__enter__.return_value.read.side_effect = lambda: release.wait(5) and b"{}"
            with task_cancel.activate(task_cancel.TaskControl()), ai_http.budget(0.1):
                with self.assertRaises(ai_http.DeadlineExceeded):
                    req._transmit(10, 0)
                with ai_http.budget(25), self.assertRaises(ai_http.DeadlineExceeded):
                    req._transmit(10, 0)
            connect.assert_called_once()

    def test_wait_and_receive(self):
        """Release each network stage only after the worker reports it."""
        messages = []
        connected = threading.Event()
        received = threading.Event()

        def observe(message, **route):
            """Record safe metadata and unblock the simulated provider."""
            messages.append(route or message)
            if len(messages) == 2:
                connected.set()
            elif len(messages) == 3:
                received.set()

        def open_request(*args, **kwargs):
            """Simulate a server that sends headers before completing the body."""
            self.assertTrue(connected.wait(3))
            response = mock.MagicMock()
            response.__enter__.return_value.read.side_effect = lambda: received.wait(3) and b"{}"
            return response

        req = ai_http.Request("https://example.invalid", "Test", "secret", b"private")
        with mock.patch.object(ai_http.request, "urlopen", open_request), task_cancel.activate(task_cancel.TaskControl()):
            with ai_http.progress.set(observe):
                self.assertEqual(req._transmit(10, 0), b"{}")
        self.assertIsNone(ai_http.progress.get())
        self.assertEqual(messages[0]["provider"], "Test")
        self.assertIn("Connecting", messages[1])
        self.assertIn("Reading", messages[2])
        self.assertIn("2 bytes", messages[3])
        self.assertNotIn("secret", str(messages))
        self.assertNotIn("private", str(messages))
