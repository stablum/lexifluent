"""Apply quota and retry boundaries around adaptive provider selection, for text and transcription."""

import contextlib
import logging
import time

from lexifluent import ai_health, ai_http, ai_performance, ai_profiles, resource_usage, task_cancel


_LOG = logging.getLogger(__name__)


def _deadline(profile, error) -> float:
    """Prefer server reset hints, e.g. Retry-After in seconds or an HTTP date."""
    now = time.time()
    if (seconds := ai_http.retry_seconds(error.retry_after)) is not None:
        return now + max(1, seconds)
    if profile.provider == ai_profiles.Provider.CLOUDFLARE and "daily free allocation" in str(error).lower():
        return (int(now) // 86400 + 1) * 86400  # Workers Free resets at midnight UTC.
    return now + (900 if error.status in {402, 403} else 60)


def recovery(error: Exception) -> float | None:
    """Give the seconds that practice providers need after a failure, e.g. 40 until a minute limit ends.

    None means that waiting cannot help, e.g. after a refused key or a reply that failed validation.
    """
    if not isinstance(error, ai_http.RequestError):
        return None
    if error.status not in {402, 429}:
        return 0 if error.outage else None
    return _wait(ai_profiles.text_chain(ai_profiles.for_purpose(None, ai_profiles.Purpose.PRACTICE)), error)


def _wait(chain, error) -> float:
    """Count the seconds until a limited order accepts work again, e.g. 40 for the first of two accounts to recover."""
    if len(chain) > 1:
        return ai_health.current.cooldown(chain)
    # A single profile has no recorded cooldown, so read its own reply.
    return _deadline(chain[0] if chain else ai_profiles.ENV, error) - time.time()


def outlast(chain, send, patience: float, report=None):
    """Repeat a job while every profile is limited, e.g. until Groq accepts another audio clip.

    It gives up at once if no profile recovers within `patience` seconds, e.g. after a daily allowance ran out.
    """
    end = time.monotonic() + patience
    while True:
        try:
            return send()
        except ai_http.RequestError as exc:
            if exc.status not in {402, 429}:
                raise
            # Another worker's request can end at any moment, so check a busy profile every second.
            pause = max(1, _wait(chain, exc))
            if time.monotonic() + pause > end:
                raise
        if report:
            report(pause)
        if control := task_cancel.current():
            control.delay(pause)
        else:
            time.sleep(pause)


def route(chain, send, *, task=ai_profiles.Purpose.TRANSLATION, usable=None, size=0):
    """Try each selected profile at most once, e.g. switch free hosts after an outage.

    The input size, in characters or milliseconds of audio, lets the router compare small and large batches fairly.
    """
    pinned = len(chain) == 1
    # One malformed exercise response can move to a free peer within the same time budget. So can one audio clip.
    practising = task == ai_profiles.Purpose.PRACTICE and ai_http.remaining() < float("inf")
    retry_format = practising or task == resource_usage.Kind.TRANSCRIPTION
    task = ai_performance.task(task)
    router = ai_health.current
    pending = list(chain)
    last = None
    while pending:
        if control := task_cancel.current():
            control.checkpoint()
        if ai_http.remaining() <= 0:
            raise ai_http.DeadlineExceeded()
        try:
            if pinned:
                choice = router.pin(chain[0], size)
            else:
                choice = router.choose(pending, task, explore=last is None, size=size)
        except ai_http.RequestError as exc:
            # Only denied profiles are left. A limit hit just now ends sooner, so callers can wait for it.
            raise last or exc
        if not choice:
            break
        profile = choice.profile
        pending.remove(profile)
        backup = bool(choice.peers) and ai_health.allowance(profile)
        timed = backup and ai_http.remaining() < float("inf")
        started = time.monotonic()
        status, until, invalid = None, 0.0, False
        try:
            with ai_http.budget(choice.slice_seconds) if timed else contextlib.nullcontext():
                result = send(profile)
            invalid = usable is not None and not usable(profile, result)
            if invalid and retry_format and backup:
                raise ai_http.InvalidOutput("Invalid provider response")
        except ai_http.InvalidOutput as exc:
            status = 0
            invalid = True
            if isinstance(exc, ai_http.FilteredOutput) or not (retry_format and backup):
                raise
            retry_format = False
            pending = list(choice.peers)
            last = exc
            _LOG.info("Switching provider after malformed output from %s", profile.spec.label)
        except ai_http.RequestError as exc:
            status = exc.status or 0
            if pinned:
                raise
            if status in {402, 403, 429}:
                until = _deadline(profile, exc)
                _LOG.warning("%s · %s unavailable (HTTP %s)", profile.spec.label, profile.spec.text_model, status)
            if status not in {402, 429}:
                retry = status == 403 or (backup and _transient(exc, timed))
                if not retry or not choice.peers or ai_http.remaining() <= 0:
                    raise
                # Once a non-quota error occurs, even a later 429 cannot trigger paid spillover.
                pending = list(choice.peers)
                _LOG.info("Switching provider after %s failed (%s)",
                          profile.spec.label, status or type(exc).__name__)
            last = exc
        except RuntimeError:
            # Local provider errors, e.g. an unavailable CLI or credential store.
            status = 0
            raise
        else:
            status = 0 if invalid else 200
            if last:
                _LOG.info("Used fallback %s · %s", profile.spec.label, profile.spec.text_model)
            return result
        finally:
            elapsed = time.monotonic() - started
            router.finish(choice, task, elapsed, status, until)
            if status is not None:
                ai_performance.record(profile, task, elapsed, status, invalid=invalid)
    if last:
        raise last
    raise ai_http.RequestError("All selected AI providers are waiting for quota or rate limits to reset.", status=429)


def _transient(error, timed):
    """Distinguish a local time slice or temporary outage from an exhausted job budget."""
    if isinstance(error, ai_http.DeadlineExceeded):
        return timed
    return error.outage
