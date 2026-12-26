"""Discover text models and billing tiers from public and account catalogs."""

import functools
import json
import re
import threading
import time
from typing import NamedTuple
from urllib import request

from lexifluent import ai_http, ai_profiles, ai_thinking, i18n


# Z.ai sells its other models. Its catalog does not mark prices, so list the free ones explicitly.
_ZAI_FREE = ("glm-4.7-flash", "glm-4.5-flash")


class Model(NamedTuple):
    """Keep request capabilities alongside an ID, e.g. a chat model without native schemas."""

    id: str
    prompt_schema: bool = False
    funding: bool = False
    efforts: tuple[str, ...] = ()

    def quota(self, provider: ai_profiles.Provider) -> bool:
        """Identify routes with a published allowance, e.g. direct ModelScope IDs."""
        return provider in ai_profiles.MODELSCOPE_REGIONS and ":" not in self.id

    @property
    def free(self) -> bool:
        """Include explicit free variants, OpenRouter's free-only router and Z.ai's free Flash models."""
        return self.id.startswith("@cf/") or self.id.endswith(":free") or self.id in ("openrouter/free", *_ZAI_FREE)


def _read(url: str | request.Request) -> str:
    """Bound catalog downloads, e.g. refresh a profile on a slow connection."""
    req = request.Request(url) if isinstance(url, str) else url
    req.add_header("User-Agent", ai_http.USER_AGENT)
    with request.urlopen(req, timeout=12) as response:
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
        models.append(Model(name, prompt, zero and not free, ai_thinking.router_levels(row)))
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


def _modelscope(provider: ai_profiles.Provider) -> list[Model]:
    """The public feed lacks modalities, so limit discovery to known chat families."""
    root = ai_profiles.SPECS[provider].base_url
    rows = json.loads(_read(root + "/models"))["data"]
    family = re.compile(r"(?:Qwen/Qwen[3-9]|deepseek-ai/DeepSeek-[VR]|MiniMax/MiniMax-M|(?:ZhipuAI|zai-org)/GLM-|moonshotai/Kimi-)[\w.-]*", re.I)
    excluded = re.compile("image|embed|rerank|audio|tts|asr|guard|vision|omni|base|thinking", re.I)
    return [Model(name, prompt_schema=True) for row in rows
            if family.fullmatch(name := row["id"]) and not excluded.search(name)]


def _sambanova() -> list[Model]:
    """Intersect the public feed with supported chat models, e.g. drop retired previews."""
    provider = ai_profiles.Provider.SAMBANOVA
    spec = ai_profiles.SPECS[provider]
    rows = json.loads(_read(spec.base_url + "/models"))["data"]
    supported = {spec.text_model, *OPTIONS[provider]}
    return [Model(row["id"]) for row in rows if row["id"] in supported and row.get("active", True)]


SOURCES = {
    ai_profiles.Provider.SAMBANOVA: _sambanova,
    ai_profiles.Provider.CLOUDFLARE: _workers,
    ai_profiles.Provider.OPENROUTER: _openrouter,
    **{region: functools.partial(_modelscope, region) for region in ai_profiles.MODELSCOPE_REGIONS},
}
# Built-in alternatives are available even if a catalog refresh fails.
OPTIONS = {
    ai_profiles.Provider.SAMBANOVA: ("gemma-4-31B-it", "GLM-5.3", "MiniMax-M3.1-Flash"),
    ai_profiles.Provider.GROQ: ("openai/gpt-oss-20b", "openai/gpt-oss-120b"),
    ai_profiles.Provider.ZAI: _ZAI_FREE[1:],
    ai_profiles.Provider.OPENAI: ("gpt-6.2-sol", "gpt-6.3-astra"),
    ai_profiles.Provider.FREEMODEL: ("gpt-6.2-sol", "gpt-6.3-astra"),
    ai_profiles.Provider.CLAUDE: ("sonnet", "opus"),
}
SELECTABLE = SOURCES.keys() | OPTIONS.keys()
# Account lists stay local to the editor. Never reuse one key's entitlements for another.
ACCOUNT_CATALOGS = OPTIONS.keys() - SOURCES.keys() - {ai_profiles.Provider.CLAUDE, ai_profiles.Provider.ZAI}


def account_models(provider: ai_profiles.Provider, key: str) -> tuple[Model, ...]:
    """Limit account results to text families, e.g. skip Whisper and safety classifiers."""
    if not key or provider not in ACCOUNT_CATALOGS:
        raise ValueError("Missing model catalog credentials")
    req = request.Request(ai_profiles.SPECS[provider].base_url + "/models")
    req.add_unredirected_header("Authorization", f"Bearer {key}")
    rows = json.loads(_read(req))["data"]
    groq = provider == ai_profiles.Provider.GROQ
    pattern = r"(?:openai/gpt-oss-|qwen/qwen|llama-)[0-9][\w.-]*" if groq else r"gpt-[56][\w.-]*"
    models = set()
    for row in rows:
        name = row["id"]
        if not row.get("active", True) or not re.fullmatch(pattern, name, re.I):
            continue
        if re.search("audio|realtime|search|transcribe|tts|image|codex|chat|pro(?:-|$)", name):
            continue
        models.add(Model(name, prompt_schema=groq and name.startswith("llama-")))
    return tuple(sorted(models))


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


def label(model: Model, provider: ai_profiles.Provider | None = None) -> str:
    """Keep billing visible even when the end of a long model ID is clipped."""
    priced = {ai_profiles.Provider.OPENAI, ai_profiles.Provider.ZAI, *SOURCES}
    if provider in OPTIONS and provider not in priced:
        # Billing follows the account plan rather than the model, e.g. on Groq.
        return model.id
    if model.quota(provider):
        tier = i18n.tr("Free quota")
    elif model.free:
        tier = i18n.tr("Workers Free") if model.id.startswith("@cf/") else i18n.tr("Free")
    elif model.funding:
        tier = i18n.tr("$0 · funding may be required")
    else:
        tier = i18n.tr("Paid")
    return f"[{tier}]  {model.id}"


def model_label(profile: ai_profiles.Profile) -> str:
    """Repeat the selected tier outside the editor, e.g. for an OpenRouter fallback."""
    name = profile.spec.text_model
    model = Model(name, profile.prompt_schema, profile.funding)
    text = label(model, profile.provider) if name else ""
    return f"{text}  ({profile.effort})" if profile.effort else text
