"""Send provider requests with bounded retries and credential-safe diagnostics."""

from concurrent import futures
import contextlib
import contextvars
import email.utils
import http.client
import io
import json
import math
import threading
import time
from typing import NamedTuple
from urllib import error, request

import pydantic_core

import lexifluent
from lexifluent import cfg, i18n, releases
from lexifluent import resource_usage as resources
from lexifluent import task_cancel


# Groq's edge rejects the default Python-urllib identity with HTTP 403 / Cloudflare 1010.
USER_AGENT = f"Lexifluent/{lexifluent.__version__} (+{releases.REPOSITORY})"

# Per-worker observer keeps unrelated preparation traffic out of correction status.
progress = contextvars.ContextVar("http_progress", default=None)
preparing = contextvars.ContextVar("preparing_round", default=False)
_deadline = contextvars.ContextVar("http_deadline", default=None)


@contextlib.contextmanager
def budget(seconds: float):
    """Bound nested requests by the earlier deadline, e.g. a second grading pass."""
    end = time.monotonic() + seconds
    with _deadline.set(min(end, _deadline.get() or end)):
        yield


def remaining() -> float:
    """Share wall time across calls, e.g. validation retries cannot reset the clock."""
    end = _deadline.get()
    return float("inf") if end is None else end - time.monotonic()

_OUTAGES = {408, 500, 502, 503, 504}
_RETRYABLE = _OUTAGES | {409, 425, 429}
_NETWORK_ERRORS = (error.URLError, http.client.HTTPException, OSError)


class RequestError(RuntimeError):
    """Report a sanitized provider failure with the HTTP status when available."""

    def __init__(self, message: str, *, status: int | None = None, retry_after: str | None = None,
                 code: str | None = None) -> None:
        """Keep status available for callers that distinguish quota from transport errors."""

        super().__init__(message)
        self.status = status
        self.retry_after = retry_after
        self.code = code

    @property
    def outage(self) -> bool:
        """Tell a fault that may pass by itself, e.g. a timeout or HTTP 503, from a refusal or a limit."""

        return isinstance(self, NetworkError) or self.status in _OUTAGES

    @staticmethod
    def provider_code(body: str) -> str | None:
        """Read the error envelope even when the 8 KB limit cuts off a long failed generation."""
        try:
            code = pydantic_core.from_json(body, allow_partial=True)["error"]["code"]
        except (ValueError, KeyError, TypeError):
            return None
        return code if isinstance(code, str) else None


class InvalidOutput(RuntimeError):
    """Mark a provider reply as unusable for routing, e.g. malformed structured JSON."""


class FilteredOutput(InvalidOutput):
    """Keep an explicit refusal terminal, e.g. a chat provider's content filter."""


class NetworkError(RequestError):
    """Distinguish a transport failure from a bad response, e.g. in a provider test."""


class DeadlineExceeded(NetworkError):
    """Distinguish a wall-clock limit from socket failures, e.g. a provider sending keepalives."""

    def __init__(self) -> None:
        """Explain how to recover, e.g. retry a saved translation."""
        message = (i18n.tr("Exercise preparation timed out. Approved questions are saved.")
                   if preparing.get() else i18n.tr("Correction timed out. Your answer is saved."))
        super().__init__(message)


class UpstreamLimit(RequestError):
    """Distinguish a busy model host from an account limit, e.g. OpenRouter's Decart route."""

    @staticmethod
    def matches(body: str) -> bool:
        """Recognize only explicit upstream overload signals, never a generic 429."""
        # Z.ai has its own code for a busy model and uses 1302 for the account's rate limit.
        if RequestError.provider_code(body) == "1305":
            return True
        try:
            metadata = json.loads(body)["error"]["metadata"]
        except (ValueError, KeyError, TypeError):
            return False
        if not isinstance(metadata, dict):
            return False
        return (metadata.get("provider_error_code") == "overloaded"
                or "rate-limited upstream" in str(metadata.get("raw", "")).lower())


def _daily_retry(body: str) -> str | None:
    """Read OpenRouter's nested reset timestamp in milliseconds only for an exhausted daily allowance."""
    try:
        detail = json.loads(body)["error"]
        headers = detail["metadata"]["headers"]
        if "free-models-per-day" not in detail["message"] or int(headers["X-RateLimit-Remaining"]) != 0:
            return None
        seconds = math.ceil(int(headers["X-RateLimit-Reset"]) / 1000 - time.time())
        return str(seconds) if 0 < seconds <= 86400 else None
    except (ValueError, KeyError, TypeError, OverflowError):
        return None


# Worker-local purpose survives retries and provider switches within one text job.
exercise = contextvars.ContextVar("exercise", default=None)
text_task = contextvars.ContextVar("text_task", default=None)
activity = None  # The desktop supplies a thread-safe Qt signal.


class Work(NamedTuple):
    """Describe what is submitted, for example a 90-second hosted Whisper clip."""

    kind: resources.Kind = resources.Kind.TEXT
    model: str = ""
    audio_ms: int = 0
    characters: int = 0

    def announce(self, provider: str, attempt: int = 0) -> None:
        """Report only public request metadata, e.g. Practice · Groq · model."""
        if activity is None and not resources.enabled():
            return
        if self.kind == resources.Kind.TRANSCRIPTION:
            task = i18n.tr("Transcription")
        elif self.kind == resources.Kind.SPEECH:
            task = i18n.tr("Cloud speech") if self.characters else i18n.tr("Test provider")
        else:
            task = text_task.get() or i18n.tr("Text generation")
        if label := exercise.get():
            task = label if self.kind == resources.Kind.TEXT else f"{label} · {task}"
        parts = [task, provider, self.model]
        if self.audio_ms:
            parts.append(f"{self.audio_ms / 1000:g} s")
        if attempt:
            parts.append(f"↻ {attempt + 1}")
        line = "AI → " + " · ".join(filter(None, parts))
        if activity is not None:
            activity(line)
        else:
            # Pipeline subprocesses forward stdout to the library trace.
            try:
                print(line, flush=True)
            except UnicodeEncodeError:
                # Redirected Windows output may lack even the arrow in the prefix.
                print(line.encode("ascii", "replace").decode(), flush=True)


class Request(NamedTuple):
    """Keep the secret in the authorization header, for example on a Groq upload."""

    url: str
    provider: str
    token: str
    body: bytes
    content_type: str = "application/json"
    extra_headers: tuple[tuple[str, str], ...] = ()
    work: Work = Work()
    method: str = "POST"
    route_quota: bool = False

    def send(self, *, timeout: float, retries: int) -> dict:
        """Return a JSON object or surface a sanitized, provider-specific error."""

        raw = self._transmit(timeout, retries)
        usage = resources.Usage()
        try:
            try:
                data = json.loads(raw)
            except (UnicodeError, ValueError):
                raise RequestError(f"{self.provider} returned invalid JSON.") from None
            if not isinstance(data, dict):
                raise RequestError(f"{self.provider} returned an invalid response.")
            if self.work.kind is resources.Kind.TEXT:
                usage = resources.Usage.token_counts(data.get("usage"))
            return data
        finally:
            self._record_response(raw, usage)

    def send_bytes(self, *, timeout: float, retries: int) -> bytes:
        """Return response bytes, for example a WAV from a speech provider."""

        raw = self._transmit(timeout, retries)
        self._record_response(raw)
        return raw

    def _record_response(self, raw: bytes, usage: resources.Usage = resources.Usage()) -> None:
        """Record one successful HTTP response and any reported usage, even before app validation."""

        measured = usage._replace(
            received=len(raw), sent=len(self.body), attempts=1, responses=1,
            audio_ms=self.work.audio_ms, characters=self.work.characters,
        )
        resources.record(self.work.kind, self.provider, self.work.model, **measured._asdict())

    def _transmit(self, timeout: float, retries: int) -> bytes:
        """Retry transient failures and count attempts that did not return usable HTTP bodies."""

        headers = {"User-Agent": USER_AGENT, **dict(self.extra_headers),
                   "Authorization": f"Bearer {self.token}", "Content-Type": self.content_type}
        req = request.Request(self.url, data=self.body if self.method == "POST" else None,
                              headers=headers, method=self.method)
        for attempt in range(retries + 1):
            retry_after = None
            try:
                if report := progress.get():
                    report("", provider=self.provider, model=self.work.model)
                self.work.announce(self.provider, attempt)
                return _read(req, timeout)
            except DeadlineExceeded:
                resources.record(self.work.kind, self.provider, self.work.model, attempts=1, sent=len(self.body))
                raise
            except error.HTTPError as exc:
                if report:
                    report(f"HTTP {exc.code}")
                with exc:
                    raw = exc.read(8_000)
                resources.record(
                    self.work.kind, self.provider, self.work.model, attempts=1, sent=len(self.body), received=len(raw),
                )
                body = raw.decode("utf-8", errors="replace").strip()
                detail = self._redact(body or str(exc.reason))
                status = f"HTTP {exc.code}"
                # Daily quotas may request hours of backoff. Preserve the job for a later retry.
                retry_after = exc.headers.get("Retry-After")
                if not retry_after and exc.code == 429:
                    retry_after = _daily_retry(body)
                quota = self.route_quota and exc.code == 429
                if quota or exc.code not in _RETRYABLE or attempt == retries or _delay(attempt, retry_after) > 90:
                    if exc.code == 429 and UpstreamLimit.matches(body):
                        raise UpstreamLimit(f"{self.provider} HTTP 429: model host temporarily overloaded.",
                                            status=429, retry_after=retry_after) from None
                    raise RequestError(f"{self.provider} request failed with {status}: {detail}",
                                       status=exc.code, retry_after=retry_after, code=RequestError.provider_code(body)) from None
            except _NETWORK_ERRORS as exc:
                if report:
                    report(type(exc).__name__)
                resources.record(self.work.kind, self.provider, self.work.model, attempts=1)
                status = self._redact(str(getattr(exc, "reason", exc)))
                if attempt == retries:
                    raise NetworkError(f"{self.provider} request failed: {status}") from None
            delay = min(_delay(attempt, retry_after), max(0, remaining()))
            print(f"{self.provider} request failed ({status}); retrying {attempt + 1}/{retries} in {delay:g}s...")
            if control := task_cancel.current():
                control.delay(delay)
            else:
                time.sleep(delay)
        raise RuntimeError(f"{self.provider} request failed after retries.")

    def _redact(self, detail: str) -> str:
        """Keep an echoed authorization token out of activity traces and logs."""

        return detail.replace(self.token, "[redacted]")[:2_000]


def _read(req: request.Request, timeout: float) -> bytes:
    """Isolate blocking network I/O so cancelling practice never waits for a provider timeout."""

    control = task_cancel.current()
    if control is None and remaining() == float("inf"):
        with request.urlopen(req, timeout=timeout) as response:
            return response.read()

    result = futures.Future()
    timeout = min(timeout, remaining())
    if timeout <= 0:
        raise DeadlineExceeded()
    headers = threading.Event()
    report = progress.get()
    started = time.monotonic()
    end = started + remaining()

    def receive() -> None:
        """Only handle the wire request here, leaving retries and library writes with the worker."""
        try:
            if control:
                control.checkpoint()
            try:
                opened = request.urlopen(req, timeout=timeout)
            except error.HTTPError as exc:
                # Reading a slow error body must also stay off the waiting worker.
                headers.set()
                with exc:
                    body = exc.read(8_000)
                raise error.HTTPError(exc.url, exc.code, exc.reason, exc.headers, io.BytesIO(body)) from None
            with opened as response:
                headers.set()
                if end == float("inf") or not isinstance(response, http.client.HTTPResponse):
                    result.set_result(response.read())
                    return
                # Check between chunks so periodic keepalives cannot keep an abandoned reader alive.
                body = bytearray()
                while time.monotonic() < end:
                    if control:
                        control.checkpoint()
                    chunk = response.read1(65536)
                    if not chunk:
                        result.set_result(bytes(body))
                        return
                    body.extend(chunk)
                result.set_exception(DeadlineExceeded())
        except BaseException as exc:
            result.set_exception(exc)

    if control:
        control.checkpoint()
    threading.Thread(target=receive, name="provider-request", daemon=True, context=contextvars.copy_context()).start()
    previous = None
    while not result.done():
        if control:
            control.checkpoint()
        if remaining() <= 0:
            raise DeadlineExceeded()
        elapsed = int(time.monotonic() - started)
        state = headers.is_set(), elapsed
        if report and state != previous:
            phase = i18n.tr("Reading response") if state[0] else i18n.tr("Connecting or waiting for headers")
            report(f"{phase} · {elapsed // 60}:{elapsed % 60:02}")
            previous = state
        futures.wait([result], timeout=min(0.15, max(0, remaining())))
    if remaining() <= 0:
        raise DeadlineExceeded()
    raw = result.result()
    if report:
        report(i18n.tr("Received {size} bytes", size=len(raw)))
    return raw


def retry_seconds(retry_after: str | None) -> float | None:
    """Read a server's wait in seconds or as an HTTP date, e.g. for retries, cooldowns and provider tests."""

    if not retry_after:
        return None
    try:
        seconds = float(retry_after)
    except ValueError:
        try:
            seconds = email.utils.parsedate_to_datetime(retry_after).timestamp() - time.time()
        except (ValueError, OverflowError, OSError):
            return None
    return max(0.0, seconds) if math.isfinite(seconds) else None


def _delay(attempt: int, retry_after: str | None) -> float:
    """Honor Retry-After or fall back to bounded exponential backoff."""

    seconds = retry_seconds(retry_after)
    return cfg.DEFAULT_OPENAI_RETRY_INITIAL_DELAY * (2 ** attempt) if seconds is None else seconds
