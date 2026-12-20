"""Apply quota and retry boundaries around adaptive text selection."""

import contextlib
import email.utils
import logging
import time

from lexifluent import ai_health, ai_http, ai_profiles, task_cancel


_LOG = logging.getLogger(__name__)


def _deadline(profile, error) -> float:
    """Prefer server reset hints, e.g. Retry-After in seconds or an HTTP date."""
    now = time.time()
    if error.retry_after:
        try:
            return now + max(1, int(error.retry_after))
        except ValueError:
            try:
                return email.utils.parsedate_to_datetime(error.retry_after).timestamp()
            except (TypeError, ValueError, OverflowError):
                pass
    if profile.provider == ai_profiles.Provider.CLOUDFLARE and "daily free allocation" in str(error).lower():
        return (int(now) // 86400 + 1) * 86400  # Workers Free resets at midnight UTC.
    return now + (900 if error.status in {402, 403} else 60)


def route(chain, send, *, task=ai_profiles.Purpose.TRANSLATION, usable=None):
    """Try each selected profile at most once, e.g. switch free hosts after an outage."""
    if len(chain) == 1:
        return send(chain[0])  # Direct probes and single-provider jobs retain ordinary retries.
    router = ai_health.current
    pending = list(chain)
    last = None
    while pending:
        if control := task_cancel.current():
            control.checkpoint()
        if ai_http.remaining() <= 0:
            raise ai_http.DeadlineExceeded()
        if not (choice := router.choose(pending, task, explore=last is None)):
            break
        profile = choice.profile
        pending.remove(profile)
        backup = bool(choice.peers) and ai_health.allowance(profile)
        timed = backup and ai_http.remaining() < float("inf")
        started = time.monotonic()
        status, until = None, 0.0
        try:
            with ai_http.budget(25) if timed else contextlib.nullcontext():
                result = send(profile)
        except ai_http.InvalidOutput:
            status = 0
            raise
        except ai_http.RequestError as exc:
            status = exc.status or 0
            if status in {402, 403, 429}:
                until = _deadline(profile, exc)
                _LOG.warning("%s · %s unavailable (HTTP %s)", profile.spec.label, profile.spec.text_model, status)
            if status not in {402, 429}:
                retry = status == 403 or (backup and _transient(exc, timed))
                if not retry or not choice.peers or ai_http.remaining() <= 0:
                    raise
                # Once a non-quota error occurs, even a later 429 cannot trigger paid spillover.
                pending = list(choice.peers)
                _LOG.info("Switching text provider after %s failed (%s)",
                          profile.spec.label, status or type(exc).__name__)
            last = exc
        else:
            status = 200 if usable is None or usable(profile, result) else 0
            if last:
                _LOG.info("Used fallback %s · %s", profile.spec.label, profile.spec.text_model)
            return result
        finally:
            router.finish(choice, task, time.monotonic() - started, status, until)
    if last:
        raise last
    raise ai_http.RequestError("All selected text providers are waiting for quota or rate limits to reset.", status=429)


def _transient(error, timed):
    """Distinguish a local time slice or temporary outage from an exhausted job budget."""
    if isinstance(error, ai_http.DeadlineExceeded):
        return timed
    return isinstance(error, ai_http.NetworkError) or error.status in {408, 500, 502, 503, 504}
