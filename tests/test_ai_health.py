"""Replay changing service conditions through the text router without live quota."""

import argparse
import contextlib
import io
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest import mock
from urllib import error

from lexifluent import ai_health, ai_http, ai_profiles, ai_quota, openai_client, practice_ai, task_cancel


def _profiles():
    """Reproduce the six-profile Lubuntu order with synthetic account references."""
    provider = ai_profiles.Provider
    models = (
        (provider.MODELSCOPE_AI, "Qwen/Qwen4-35B-A3B", "off"),
        (provider.GROQ, "openai/gpt-oss-120b", "low"),
        (provider.GROQ, "qwen/qwen3.8-27b", "low"),
        (provider.OPENROUTER, ai_profiles.GLM_53_FREE, "low"),
        (provider.CLOUDFLARE, "", "off"),
        (provider.OPENROUTER, "openrouter/free", ""),
    )
    profiles = []
    for kind, name, effort in models:
        profile = ai_profiles.Profile.edited(kind.value, kind, "a" * 32, "fake")
        profiles.append(profile._replace(model=name, effort=effort))
    return tuple(profiles)


class RoutingTests(unittest.TestCase):
    """Measure which provider actually receives each request, including rejected attempts."""

    def setUp(self):
        """Start each scenario cold with a clock shared by dispatch and scoring."""
        self.chain = _profiles()
        self.enterContext(mock.patch.object(ai_health, "current", ai_health.Router()))
        self.now = 10000
        clock = mock.Mock()
        clock.time.side_effect = clock.monotonic.side_effect = lambda: self.now
        for module in (ai_health, ai_quota):
            self.enterContext(mock.patch.object(module, "time", clock))

    def test_preparation_forbidden_on_second_and_third(self):
        """A limited ModelScope followed by two Groq 403s must reach a free OpenRouter."""
        order = tuple(p.id for p in self.chain)
        settings = ai_profiles.Settings(self.chain, order)
        args = argparse.Namespace(_ai_settings=settings, openai_max_retries=0)
        args = ai_profiles.for_purpose(args, ai_profiles.Purpose.PRACTICE)
        payload = {"input": "example", "text": {"format": {
            "type": "json_schema", "name": "draft", "schema": {"type": "object"}}}}
        denied = [error.HTTPError("url", code, "busy", {}, io.BytesIO()) for code in (429, 403, 403)]
        reply = b'{"choices":[{"message":{"content":"{}"}}]}'
        with (mock.patch.object(ai_profiles.provider_credentials, "get", return_value="token"),
              mock.patch.object(ai_http, "_read", side_effect=[*denied, reply, reply]) as read,
              ai_http.preparing.set(True), ai_http.budget(90)):
            for _ in range(2):
                result = openai_client.responses_api_request(args, payload)
                self.assertEqual(result["output_text"], "{}")
        bodies = [json.loads(c.args[0].data) for c in read.call_args_list]
        self.assertEqual([body["model"] for body in bodies], [p.spec.text_model for p in self.chain[:4]] +
                         [ai_profiles.GLM_53_FREE])
        self.assertEqual(bodies[-1]["provider"]["max_price"]["request"], 0)
        self.assertEqual(ai_profiles.text_chain(args), self.chain)

    def test_openrouter_daily_limit_survives_short_backoff(self):
        """Respect a nested reset time even without Retry-After, e.g. the HP's daily quota response."""
        profile, backup = self.chain[3:5]
        headers = {"X-RateLimit-Reset": "13600000", "X-RateLimit-Remaining": "0"}
        detail = {"message": "Rate limit exceeded: free-models-per-day.", "metadata": {"headers": headers}}
        body = json.dumps({"error": detail}).encode()
        limit = error.HTTPError("url", 429, "busy", {}, io.BytesIO(body))
        request = ai_http.Request("https://example.test", "OpenRouter", "fake", b"{}", route_quota=True)
        with mock.patch.object(ai_http, "_read", side_effect=limit), mock.patch.object(ai_http, "time", ai_quota.time):
            with self.assertRaises(ai_http.RequestError) as failure:
                request.send(timeout=90, retries=0)
        self.assertEqual(failure.exception.retry_after, "3600")
        send = mock.Mock(side_effect=[failure.exception, "ok"])
        ai_quota.route((profile, backup), send)
        self.now += 360
        self.assertEqual(ai_quota.route((profile, backup), lambda p: p), backup)
        self.assertIsNone(ai_http._daily_retry('{"error":{"message":"other"}}'))

    def test_latency_drift_and_task_isolation(self):
        """A quick second model should win until it slows, without changing vocabulary routing."""
        first, second = chain = self.chain[:2]
        delays = {first: 13, second: 1}

        def send(profile):
            """Consume simulated seconds, e.g. one second for a healthy Groq reply."""
            self.now += delays[profile]
            return profile

        self.assertEqual(ai_quota.route(chain, send), first)
        for _ in range(4):
            self.assertEqual(ai_quota.route(chain, send), second)
        self.assertEqual(ai_quota.route(chain, send, task=ai_profiles.Purpose.VOCABULARY), first)
        delays.update({first: 1, second: 40})
        self.assertEqual(ai_quota.route(chain, send), second)
        self.assertEqual(ai_quota.route(chain, send), first)
        self.now += 8 * 86400
        self.assertEqual(ai_quota.route(chain, send), first)

    def test_batch_size_does_not_look_like_a_slow_model(self):
        """A large batch must not cost a fast model its lead, while real slowness still does."""
        chain = self.chain[:2]
        for sizes, winner in (((9000, 1000), 0), ((1000, 1000), 1), ((0, 0), 1)):
            with self.subTest(sizes=sizes):
                router = ai_health.Router()
                for profile, elapsed, size in zip(chain, (20, 10), sizes, strict=True):
                    choice = router.choose([profile], "review", explore=False, size=size)
                    router.finish(choice, "review", elapsed, 200, 0)
                self.assertEqual(router.choose(chain, "review", explore=False).profile, chain[winner])

    def test_rate_limit_costs_less_than_broken_output(self):
        """An expired limit beats malformed output but not a normal reply, e.g. 10 seconds."""
        limited, other = self.chain[:2]
        for status, elapsed, winner in ((0, 1, limited), (200, 10, other)):
            with self.subTest(status=status):
                router = ai_health.Router()
                for profile, seconds, code in ((limited, 1, 429), (other, elapsed, status)):
                    router.finish(router.choose([profile], "review", explore=False), "review", seconds, code, 0)
                self.assertEqual(router.choose((limited, other), "review", explore=False).profile, winner)

    def test_old_journal_is_copied_and_stays_readable(self):
        """An app from before 0.8.64 can keep using its own seven-column table."""
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        path = root / "library" / "ai-routing.sqlite3"
        path.parent.mkdir()
        old = ("key", "review", 9999.0, 3.0, 429, 20000.0, 0)
        with contextlib.closing(sqlite3.connect(path)) as conn, conn:
            conn.execute("CREATE TABLE attempts (profile TEXT, task TEXT, stamp REAL, elapsed REAL, "
                         "status INTEGER, until REAL, explored INTEGER)")
            conn.execute("INSERT INTO attempts VALUES (?, ?, ?, ?, ?, ?, ?)", old)
        history = ai_health.History(root)
        self.assertEqual(history.recent("review", self.now), [ai_health.Sample(*old)])
        new = ai_health.Sample("key", "review", 10000.0, 4.0, 200, 0.0, False, 1234)
        history.add(new)
        self.assertEqual(ai_health.History(root).recent("review", self.now), [new, ai_health.Sample(*old)])
        with contextlib.closing(sqlite3.connect(path)) as conn:
            self.assertEqual(conn.execute("SELECT * FROM attempts").fetchall(), [old])

    def test_request_size_reaches_the_journal(self):
        """Record input characters from the real client, e.g. seven for a tiny prompt."""
        chain = self.chain[1:3]
        args = argparse.Namespace(_ai_settings=ai_profiles.Settings(chain, tuple(p.id for p in chain)))
        reply = b'{"choices":[{"message":{"content":"ok"}}]}'
        with (mock.patch.object(ai_profiles.provider_credentials, "get", return_value="token"),
              mock.patch.object(ai_http, "_read", return_value=reply)):
            openai_client.responses_api_request(args, {"input": "example"})
        self.assertEqual([s.size for s in ai_health.current._history._local], [7])

    def test_learned_speed_survives_overnight_restart(self):
        """A fresh router can still prefer yesterday's fast model before collecting new data."""
        first, second = chain = self.chain[:2]
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))

        def send(profile):
            """Model a slow successful primary, so no cooldown can explain the preference."""
            self.now += 18 if profile == first else 2
            return profile

        with ai_health.track(root):
            self.assertEqual(ai_quota.route(chain, send), first)
            self.assertEqual(ai_quota.route(chain, send), second)
        self.now += 12 * 3600
        with ai_health.track(root):
            self.assertEqual(ai_quota.route(chain, send), second)
        with ai_health.track(root / "independent"):
            self.assertEqual(ai_quota.route(chain, send), first)

    def test_short_rate_limits_across_stages_and_restart(self):
        """A rate-limited writer stays behind a responsive reviewer until recovery, e.g. after restart."""
        first, second = chain = self.chain[:2]
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        limit = ai_http.RequestError("busy", status=429, retry_after="5")
        with ai_health.track(root):
            for task in (ai_profiles.Purpose.PRACTICE, ai_profiles.Purpose.VOCABULARY):
                send = mock.Mock(side_effect=[limit, "ok"])
                ai_quota.route(chain, send, task=task)
                self.assertEqual(send.call_args_list, [mock.call(first), mock.call(second)])
                self.now += 6
        with ai_health.track(root):
            self.assertEqual(ai_quota.route(chain, lambda p: p), second)
            self.now += 121
            self.assertEqual(ai_quota.route(chain, lambda p: p, task=ai_profiles.Purpose.CHAPTERS), first)

    def test_struggling_backups_cannot_enable_paid_fallback(self):
        """Only actual quota failures can unlock billing, e.g. two stalled models still get a turn."""
        first, second = self.chain[:2]
        chain = (first, second, ai_profiles.ENV)
        router = ai_health.current
        for profile in (first, second):
            for task in ("generate", "review"):
                choice = router.choose([profile], task, explore=True)
                router.finish(choice, task, 25, 0, 0)
        send = mock.Mock(side_effect=[ai_http.NetworkError("offline"), ai_http.RequestError("busy", status=429)])
        with self.assertRaisesRegex(ai_http.RequestError, "busy"):
            ai_quota.route(chain, send)
        self.assertEqual(send.call_args_list, [mock.call(first), mock.call(second)])

    def test_repeated_stalls_keep_a_free_fallback_and_recover(self):
        """A recovering free route can back up another route, e.g. after two timed out drafts."""
        first, second = self.chain[:2]
        chain = (first, second, ai_profiles.ENV)
        router = ai_health.current
        for task in ("generate", "review"):
            choice = router.choose(chain, task, explore=True)
            self.assertEqual(choice.profile, first)
            self.now += 25
            router.finish(choice, task, 25, 0, 0)
        calls = []

        def replay(profile):
            """Record the time slice before forcing a free fallback, e.g. a temporary server outage."""
            calls.append((profile, round(ai_http.remaining())))
            if profile == second:
                raise ai_http.RequestError("busy", status=503)
            return profile

        with ai_http.budget(90):
            self.assertEqual(ai_quota.route(chain, replay), first)
        self.assertEqual(calls, [(second, 50), (first, 90)])
        self.assertEqual(ai_quota.route(chain, lambda p: p, task=ai_profiles.Purpose.CHAPTERS), first)

    def test_native_schema_failure_is_not_rewarded(self):
        """A fast Groq result with invalid JSON remains repairable but loses priority."""
        chain = self.chain[1:3]
        settings = ai_profiles.Settings(chain, tuple(p.id for p in chain))
        args = argparse.Namespace(_ai_settings=settings)
        fmt = {"type": "json_schema", "name": "draft", "schema": {"type": "object"}}
        payload = {"input": "example", "text": {"format": fmt}}
        bad = b'{"choices":[{"message":{"content":"[]"}}]}'
        good = b'{"choices":[{"message":{"content":"{}"}}]}'
        with (mock.patch.object(ai_profiles.provider_credentials, "get", return_value="token"),
              mock.patch.object(ai_http, "_read", side_effect=[bad, good]) as read):
            self.assertEqual(openai_client.responses_api_request(args, payload)["output_text"], "[]")
            self.assertEqual(openai_client.responses_api_request(args, payload)["output_text"], "{}")
        self.assertEqual([json.loads(c.args[0].data)["model"] for c in read.call_args_list],
                         [p.spec.text_model for p in chain])

    def test_real_request_exploration(self):
        """Give a neglected route a turn even when the incumbent keeps succeeding."""
        first, second = chain = self.chain[:2]
        calls = []
        for _ in range(11):
            self.now += 1
            ai_quota.route(chain, calls.append)
        self.assertEqual(calls, [first] * 9 + [second, first])

    def test_denied_provider_recovers_first_place(self):
        """A low-traffic user can rediscover a repaired provider without waiting for ten requests."""
        first, second = chain = self.chain[:2]
        calls = []

        def send(profile):
            """Deny the first call, then make the recovered model faster than its replacement."""
            calls.append(profile)
            if len(calls) == 1:
                raise ai_http.RequestError("denied", status=403)
            self.now += 1 if profile == first else 10

        ai_quota.route(chain, send)
        self.now += 650
        ai_quota.route(chain, send)
        self.now += 250
        ai_quota.route(chain, send)
        ai_quota.route(chain, send)
        self.assertEqual(calls, [first, second, second, first, first])

    def test_parallel_jobs_and_cancellation(self):
        """Overlapping jobs spread out and a cancelled attempt releases its reservation."""
        calls = []

        def overlap(profile):
            """Start a second job while the first is still waiting for a response."""
            calls.append(profile)
            ai_quota.route(self.chain, calls.append)
            raise task_cancel.CancelledError

        with self.assertRaises(task_cancel.CancelledError):
            ai_quota.route(self.chain, overlap)
        self.assertEqual(calls, list(self.chain[:2]))
        ai_quota.route(self.chain, calls.append, task=ai_profiles.Purpose.CHAPTERS)
        self.assertEqual(calls[-1], self.chain[0])

    def test_restart_and_credential_change(self):
        """Persist a denial across jobs until Retry-After, isolating a replacement key."""
        first, second = chain = self.chain[:2]
        failure = ai_http.RequestError("private message", status=403, retry_after="120")
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        with ai_health.track(root):
            send = mock.Mock(side_effect=[failure, "ok"])
            self.assertEqual(ai_quota.route(chain, send), "ok")
        with ai_health.track(root):
            calls = []
            ai_quota.route(chain, calls.append, task=ai_profiles.Purpose.PRACTICE)
            changed = first._replace(credential="new")
            ai_quota.route((changed, second), calls.append, task=ai_profiles.Purpose.CHAPTERS)
            self.now += 121
            ai_quota.route(chain, calls.append, task=ai_profiles.Purpose.VOCABULARY)
            self.assertEqual(calls, [second, changed, first])
        data = (root / "library" / "ai-routing.sqlite3").read_bytes()
        for private in (first.credential, first.id, first.spec.text_model, str(failure)):
            self.assertNotIn(private.encode(), data)

    def test_failure_boundaries(self):
        """A non-quota switch followed by exhaustion must never reach paid OpenAI."""
        chain = (*self.chain[:2], ai_profiles.ENV)
        for failure in (ai_http.NetworkError("offline"), ai_http.RequestError("busy", status=503),
                        ai_http.RequestError("forbidden", status=403)):
            with self.subTest(failure=failure), mock.patch.object(ai_health, "current", ai_health.Router()):
                send = mock.Mock(side_effect=[failure, ai_http.RequestError("limit", status=429)])
                with self.assertRaisesRegex(ai_http.RequestError, "limit"):
                    ai_quota.route(chain, send)
                self.assertEqual([c.args[0] for c in send.call_args_list], list(chain[:2]))
                if failure.status == 403:
                    # The limited peer recovers first, so report its status rather than the lasting refusal.
                    with self.assertRaisesRegex(ai_http.RequestError, "waiting") as blocked:
                        ai_quota.route(chain, send)
                    self.assertEqual(blocked.exception.status, 429)
                    self.assertEqual(send.call_count, 2)
                    self.now += 61
                    send.side_effect = failure
                    with self.assertRaisesRegex(ai_http.RequestError, "forbidden"):
                        ai_quota.route(chain, send)
                    with self.assertRaisesRegex(ai_http.RequestError, "after HTTP 403"):
                        ai_quota.route(chain, send)
                    self.assertNotIn(mock.call(ai_profiles.ENV), send.call_args_list)

    def test_preparation_outlasts_short_limits(self):
        """Wait a minute for busy GLM models, but never for tomorrow's allowance, e.g. beside a used-up Cloudflare."""
        zai = ai_profiles.Profile.edited("zai", ai_profiles.Provider.ZAI, "", "fake")._replace(id="flash")
        chain = (self.chain[4], zai, zai._replace(id="air", model="glm-4.5-flash"))
        settings = ai_profiles.Settings(chain, tuple(p.id for p in chain))
        args = argparse.Namespace(_ai_settings=settings, openai_max_retries=0, openai_timeout=90)
        args = ai_profiles.for_purpose(args, ai_profiles.Purpose.PRACTICE)
        clock = mock.Mock()
        clock.monotonic.side_effect = lambda: self.now

        def sleep(seconds):
            """Advance the shared clock, e.g. until the busy models accept work again."""
            self.now += seconds

        clock.sleep.side_effect = sleep
        used = ai_http.RequestError("daily free allocation", status=429)
        denied = ai_http.RequestError("forbidden", status=403)
        busy = ai_http.UpstreamLimit("overloaded", status=429)
        for refusal in (used, denied):
            # In the second round only GLM is tried, and its limit must outrank Cloudflare's lasting refusal.
            with (self.subTest(refusal=refusal), mock.patch.object(ai_health, "current", ai_health.Router()),
                  mock.patch.object(practice_ai, "time", clock),
                  mock.patch.object(openai_client, "_generate", side_effect=[refusal, *[busy] * 4, {}]) as send):
                clock.sleep.reset_mock()
                # Another exercise has just found every profile blocked.
                with self.assertRaises(ai_http.UpstreamLimit), ai_http.budget(90):
                    openai_client.responses_api_request(args, {"input": ""})
                self.assertEqual(practice_ai.StructuredGenerator._prepare(args, {"input": ""}), {})
                self.assertEqual(clock.sleep.call_args_list, [mock.call(60)] * 2)
                self.assertEqual(send.call_count, 6)
        limit = ai_http.RequestError("limit", status=429, retry_after="3600")
        with (mock.patch.object(ai_health, "current", ai_health.Router()), mock.patch.object(practice_ai, "time", clock),
              mock.patch.object(openai_client, "_generate", side_effect=limit) as send):
            clock.sleep.reset_mock()
            with self.assertRaisesRegex(ai_http.RequestError, "limit"):
                practice_ai.StructuredGenerator._prepare(args, {"input": ""})
            clock.sleep.assert_not_called()
            self.assertEqual(send.call_count, 3)

    def test_zai_preparation_stays_below_its_parallel_limit(self):
        """A third passage waits its turn without paid spillover, while a correction may still try."""
        zai = ai_profiles.Profile.edited("zai", ai_profiles.Provider.ZAI, "", "fake")
        chain, router = (zai, ai_profiles.ENV), ai_health.current
        with ai_http.preparing.set(True):
            first, _ = (router.choose(chain, "practice", explore=False) for _ in range(2))
            self.assertIsNone(router.choose(chain, "practice", explore=False))
            self.assertEqual(router.cooldown(chain), 0)
            router.finish(first, "practice", 1, 200, 0)
            self.assertEqual(router.choose(chain, "practice", explore=False).profile, zai)
        self.assertEqual(router.choose(chain, "practice", explore=False).profile, zai)

    def test_timed_practice_retries_invalid_structure_once_with_free_peer(self):
        """Recover one malformed reply in the current budget, e.g. a missing paraphrase review."""
        practice = ai_profiles.Purpose.PRACTICE
        for bad in (openai_client.StructuredOutputError("broken"), "invalid"):
            send = mock.Mock(side_effect=[bad, "good"])
            with self.subTest(bad=bad), ai_http.budget(90):
                result = ai_quota.route(self.chain, send, task=practice, usable=lambda _, value: value == "good")
                self.assertEqual(result, "good")
                self.assertEqual(len({call.args[0] for call in send.call_args_list}), 2)

    def test_content_filter_is_not_a_format_failure(self):
        """Stop on a filtered completion even when a free peer is available."""
        reply = {"choices": [{"finish_reason": "content_filter"}]}
        send = mock.Mock(side_effect=lambda _: openai_client._chat_result(reply, "test"))
        with ai_http.budget(90), self.assertRaises(ai_http.FilteredOutput):
            ai_quota.route(self.chain, send, task=ai_profiles.Purpose.PRACTICE)
        self.assertEqual(send.call_count, 1)

    def test_format_recovery_cannot_spill_into_paid_provider(self):
        """Keep paid profiles idle even when the second free account returns a quota error."""
        for second in (openai_client.StructuredOutputError("invalid"), ai_http.RequestError("quota", status=429)):
            send = mock.Mock(side_effect=[openai_client.StructuredOutputError("invalid"), second])
            with self.subTest(second=second), ai_http.budget(90), self.assertRaises(type(second)):
                ai_quota.route((*self.chain[:2], ai_profiles.ENV), send, task=ai_profiles.Purpose.PRACTICE)
            self.assertEqual(send.call_count, 2)
            self.assertNotIn(mock.call(ai_profiles.ENV), send.call_args_list)

    def test_rejected_correction_moves_retry_to_new_profile(self):
        """A fast model whose grade fails validation must not win the retry, e.g. after adding Z.ai."""
        old, new = self.chain[:2]

        def send(profile):
            """Answer quickly, so only the rejection can explain a switch."""
            self.now += 1
            return profile

        for _ in range(3):
            ai_quota.route((old,), send)
        with self.assertRaisesRegex(ValueError, "inconsistent"), ai_health.correction():
            ai_quota.route((old,), send)
            raise ValueError("The correction remained inconsistent")
        self.assertEqual(ai_quota.route((old, new), send), new)
        self.assertEqual(ai_quota.route((old, new), send, task=ai_profiles.Purpose.VOCABULARY), old)

    def test_outage_does_not_blame_earlier_replies(self):
        """Only failed validation discredits usable replies, e.g. not a later network error or a cancelled job."""
        old, new = self.chain[:2]
        for failure in (ai_http.NetworkError("offline"), task_cancel.CancelledError()):
            with self.subTest(failure=failure), mock.patch.object(ai_health, "current", ai_health.Router()):
                with self.assertRaises(type(failure)), ai_health.correction():
                    ai_quota.route((old,), lambda p: p)
                    raise failure
                self.assertEqual(ai_quota.route((old, new), lambda p: p), old)

    def test_recovery_separates_provider_faults_from_refusals(self):
        """Wait only if time can help, e.g. after HTTP 503 but not after a refused key or a contradictory grade."""
        request = ai_http.RequestError
        for failure in (ai_http.DeadlineExceeded(), ai_http.NetworkError("offline"), request("busy", status=503)):
            with self.subTest(failure=failure):
                self.assertEqual(ai_quota.recovery(failure), 0)
        for failure in (request("key", status=401), request("denied", status=403), request("no CLI"),
                        openai_client.StructuredOutputError("invalid"), ValueError("inconsistent"), OSError("disk")):
            with self.subTest(failure=failure):
                self.assertIsNone(ai_quota.recovery(failure))

    def test_recovery_follows_the_first_limit_to_end(self):
        """Read one profile's own hint, but use the earliest reset of several, e.g. 40 seconds beside a daily limit."""
        first, second = self.chain[:2]
        limit = lambda seconds: ai_http.RequestError("limit", status=429, retry_after=seconds)
        with mock.patch.object(ai_profiles, "_library_settings", ai_profiles.Settings((first,), (first.id,))):
            self.assertEqual(ai_quota.recovery(limit("90")), 90)
            self.assertEqual(ai_quota.recovery(limit(None)), 60)
        both = ai_profiles.Settings((first, second), (first.id, second.id))
        with mock.patch.object(ai_profiles, "_library_settings", both):
            with self.assertRaises(ai_http.RequestError) as failure:
                ai_quota.route((first, second), mock.Mock(side_effect=[limit("40"), limit("36000")]))
            self.assertEqual(ai_quota.recovery(failure.exception), 40)
            self.now += 10
            # Nothing is sent while both are blocked, and the wait shrinks accordingly.
            with self.assertRaises(ai_http.RequestError) as failure:
                ai_quota.route((first, second), mock.Mock(side_effect=AssertionError))
            self.assertEqual(ai_quota.recovery(failure.exception), 30)

    def test_only_profile_leaves_evidence_for_a_later_backup(self):
        """A rejected key tried alone must not go first once another profile is listed."""
        old, new = self.chain[:2]
        denied = mock.Mock(side_effect=ai_http.RequestError("auth", status=401))
        for _ in range(2):
            # A single profile stays pinned despite its failures.
            with self.assertRaisesRegex(ai_http.RequestError, "auth"):
                ai_quota.route((old,), denied)
        self.assertEqual(denied.call_count, 2)
        self.assertEqual(ai_quota.route((old, new), lambda p: p), new)

    def test_malformed_reply_loses_priority(self):
        """Schema errors count against the model without replaying the same request."""
        send = mock.Mock(side_effect=openai_client.StructuredOutputError("invalid"))
        with self.assertRaises(openai_client.StructuredOutputError):
            ai_quota.route(self.chain, send)
        send.assert_called_once_with(self.chain[0])
        calls = []
        ai_quota.route(self.chain, calls.append)
        self.assertEqual(calls, [self.chain[1]])
