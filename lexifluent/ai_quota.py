"""Share provider cooldowns across text workers, e.g. after a daily Workers AI limit."""

import email.utils
import logging
import threading
import time

from lexifluent import ai_http, ai_models, ai_profiles, task_cancel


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


def _free(profile):
    """Restrict latency fallback to known free routes, e.g. OpenRouter free variants."""
    supported = {ai_profiles.Provider.OPENROUTER, ai_profiles.Provider.CLOUDFLARE}
    return profile.provider in supported and ai_models.Model(profile.spec.text_model).free


def route(chain, send):
    """Preserve provider order, e.g. a slow free request may try a free backup."""
    if len(chain) == 1:
        return send(chain[0])  # Direct probes and single-provider jobs retain ordinary retries.
    last = None
    slow = False
    for idx, profile in enumerate(chain):
        if control := task_cancel.current():
            control.checkpoint()
        with _lock:
            if _until.get(profile, 0) > time.time():
                continue
            backup = next((p for p in chain[idx + 1:] if _until.get(p, 0) <= time.time()), None)
        if slow and not _free(profile):
            break
        timed = ai_http.remaining() < float("inf") and backup and _free(profile) and _free(backup)
        try:
            if timed:
                with ai_http.budget(25):
                    result = send(profile)
            else:
                result = send(profile)
        except ai_http.DeadlineExceeded as exc:
            if not timed or ai_http.remaining() <= 0:
                raise
            logging.getLogger(__name__).warning("Slow response from %s · %s after 25s",
                                                profile.spec.label, profile.spec.text_model)
            slow = True
            last = exc
            continue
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
