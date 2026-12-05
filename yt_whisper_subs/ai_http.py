"""Send provider requests with bounded retries and credential-safe diagnostics."""

import http.client
import json
import time
from typing import NamedTuple
from urllib import error, request

from yt_whisper_subs import cfg


_RETRYABLE = {408, 409, 425, 429, 500, 502, 503, 504}
_NETWORK_ERRORS = (error.URLError, http.client.HTTPException, OSError)


class Request(NamedTuple):
    """Keep the secret in the authorization header, for example on a Groq upload."""

    url: str
    provider: str
    token: str
    body: bytes
    content_type: str = "application/json"
    extra_headers: tuple[tuple[str, str], ...] = ()

    def send(self, *, timeout: float, retries: int) -> dict:
        """Return a JSON object or surface a sanitized, provider-specific error."""

        try:
            data = json.loads(self.send_bytes(timeout=timeout, retries=retries))
        except (UnicodeError, ValueError):
            raise RuntimeError(f"{self.provider} returned invalid JSON.") from None
        if not isinstance(data, dict):
            raise RuntimeError(f"{self.provider} returned an invalid response.")
        return data

    def send_bytes(self, *, timeout: float, retries: int) -> bytes:
        """Return response bytes, for example a WAV from a speech provider."""

        headers = dict(self.extra_headers) | {"Authorization": f"Bearer {self.token}", "Content-Type": self.content_type}
        req = request.Request(self.url, data=self.body, headers=headers, method="POST")
        for attempt in range(retries + 1):
            retry_after = None
            try:
                with request.urlopen(req, timeout=timeout) as response:
                    return response.read()
            except error.HTTPError as exc:
                body = exc.read(8_000).decode("utf-8", errors="replace").strip()
                detail = self._redact(body or str(exc.reason))
                status = f"HTTP {exc.code}"
                # Daily quotas may request hours of backoff. Preserve the job for a later retry.
                retry_after = exc.headers.get("Retry-After")
                if exc.code not in _RETRYABLE or attempt == retries or _delay(attempt, retry_after) > 90:
                    raise RuntimeError(f"{self.provider} request failed with {status}: {detail}") from None
            except _NETWORK_ERRORS as exc:
                status = self._redact(str(getattr(exc, "reason", exc)))
                if attempt == retries:
                    raise RuntimeError(f"{self.provider} request failed: {status}") from None
            delay = _delay(attempt, retry_after)
            print(f"{self.provider} request failed ({status}); retrying {attempt + 1}/{retries} in {delay:g}s...")
            time.sleep(delay)
        raise RuntimeError(f"{self.provider} request failed after retries.")

    def _redact(self, detail: str) -> str:
        """Keep an echoed authorization token out of activity traces and logs."""

        return detail.replace(self.token, "[redacted]")[:2_000]


def _delay(attempt: int, retry_after: str | None) -> float:
    """Honor numeric Retry-After or fall back to bounded exponential backoff."""

    if retry_after:
        try:
            return max(0.0, float(retry_after))
        except ValueError:
            pass
    return cfg.DEFAULT_OPENAI_RETRY_INITIAL_DELAY * (2 ** attempt)
