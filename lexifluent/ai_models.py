"""Discover text models and billing tiers from public metadata without sending keys."""

import json
import re
import threading
import time
from typing import NamedTuple
from urllib import request

from lexifluent import ai_profiles, i18n


class Model(NamedTuple):
    """Keep request capabilities alongside an ID, e.g. a chat model without native schemas."""

    id: str
    prompt_schema: bool = False
    funding: bool = False

    @property
    def free(self) -> bool:
        """Include explicit free variants and OpenRouter's dedicated free-only router."""
        return self.id.startswith("@cf/") or self.id.endswith(":free") or self.id == "openrouter/free"


def _read(url: str) -> str:
    """Bound catalog downloads, e.g. refresh a profile on a slow connection."""
    with request.urlopen(url, timeout=12) as response:
        body = response.read(8_000_001)
    if len(body) > 8_000_000:
        raise ValueError("Oversized model catalog")
    return body.decode("utf-8")


def _openrouter() -> list[Model]:
    """Only :free variants work without purchasing credits, even among zero-price listings."""
    data = json.loads(_read("https://openrouter.ai/api/v1/models"))
    models = []
    for row in data["data"]:
        name = row["id"]
        if not re.fullmatch(r"[\w.~:/-]+", name) or name.endswith(":batch"):
            continue
        arch = row.get("architecture") or {}
        if "text" not in arch.get("input_modalities", ()) or "text" not in arch.get("output_modalities", ()):
            continue
        prices = row.get("pricing") or {}
        try:
            zero = all(float(prices.get(key, -1)) == 0 for key in ("prompt", "completion"))
            zero = zero and float(prices.get("request", 0)) == 0
        except (ValueError, TypeError):
            zero = False
        free = Model(name).free
        if free and not zero:
            continue
        prompt = "structured_outputs" not in (row.get("supported_parameters") or ())
        models.append(Model(name, prompt, zero and not free))
    return models


def _workers() -> list[Model]:
    """Intersect active text models with Neuron prices, excluding the paid billing list."""
    base = "https://developers.cloudflare.com/workers-ai/"
    pricing = _read(base + "platform/pricing/index.md")
    restrictions = next((line for line in pricing.splitlines() if "require a paid billing method" in line), "")
    paid = set(re.findall(r"`(@cf/[\w./-]+)`", restrictions))
    if not paid:
        raise ValueError("Could not verify Workers Free eligibility")
    table = pricing.split("## LLM model pricing", 1)[1].split("\n## ", 1)[0]
    priced = set(re.findall(r"^\| (@cf/[\w./-]+) \|.*neurons per M input tokens", table, re.M | re.I))
    catalog = _read(base + "models/index.md")
    active = set(re.findall(r"<h3>([\w.-]+)</h3>[^\n]*?Text Generation", catalog))
    return [Model(name) for name in priced - paid if name.rsplit("/", 1)[-1] in active]


SOURCES = {ai_profiles.Provider.CLOUDFLARE: _workers, ai_profiles.Provider.OPENROUTER: _openrouter}
_cache = {}
_lock = threading.Lock()


def catalog(provider: ai_profiles.Provider, *, refresh: bool = False) -> tuple[Model, ...]:
    """Refresh on demand or after an hour, e.g. opening another profile reuses a recent list."""
    with _lock:
        expires, cached = _cache.get(provider, (0, ()))
        if not refresh and time.monotonic() < expires:
            return cached
    models = tuple(sorted(set(SOURCES[provider]())))
    if not models:
        raise ValueError("No verified models")
    with _lock:
        _cache[provider] = time.monotonic() + 3600, models
    return models


def label(model: Model) -> str:
    """Keep billing visible even when the end of a long model ID is clipped."""
    if model.free:
        tier = i18n.tr("Workers Free") if model.id.startswith("@cf/") else i18n.tr("Free")
    elif model.funding:
        tier = i18n.tr("$0 · funding may be required")
    else:
        tier = i18n.tr("Paid")
    return f"[{tier}]  {model.id}"


def model_label(profile: ai_profiles.Profile) -> str:
    """Repeat the selected tier outside the editor, e.g. for an OpenRouter fallback."""
    name = profile.spec.text_model
    if profile.provider in SOURCES or profile.provider == ai_profiles.Provider.OPENAI:
        return label(Model(name, profile.prompt_schema, profile.funding))
    return name
