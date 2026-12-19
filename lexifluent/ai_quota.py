"""Share provider cooldowns across text workers, e.g. after a daily Workers AI limit."""

import email.utils
import logging
import threading
import time

from lexifluent import ai_http, ai_profiles, task_cancel


_lock = threading.Lock()
_until: dict[ai_profiles.Profile, float] = {}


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
    return now + (900 if error.status == 402 else 60)


def route(chain, send):
    """Retry the same request only for a limit or exhausted credits, never for a bad key."""
    if len(chain) == 1:
        return send(chain[0])  # Direct probes and single-provider jobs retain ordinary retries.
    last = None
    for profile in chain:
        if control := task_cancel.current():
            control.checkpoint()
        with _lock:
            if _until.get(profile, 0) > time.time():
                continue
        try:
            result = send(profile)
        except ai_http.RequestError as exc:
            if exc.status not in (402, 429):
                raise
            with _lock:
                _until[profile] = max(_until.get(profile, 0), _deadline(profile, exc))
            logging.getLogger(__name__).warning("%s quota or rate limit (HTTP %s)", profile.spec.label, exc.status)
            last = exc
            continue
        if profile != chain[0]:
            logging.getLogger(__name__).info("Used fallback %s · %s", profile.spec.label, profile.spec.text_model)
        return result
    if last:
        raise last
    raise ai_http.RequestError("All selected text providers are waiting for quota or rate limits to reset.", status=429)
