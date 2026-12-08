"""Minimal OpenAI Responses API client with dotenv loading and retries.

Example: `openai_client.responses_api_request(args, payload)`.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from lexifluent import ai_http
from lexifluent import ai_profiles
from lexifluent import cfg


def strip_env_quotes(value: str) -> str:
    """Remove simple dotenv quote wrappers from a value.

    Example: `strip_env_quotes(value)`.
    """

    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
        return value[1:-1]
    return value


def load_env_file(path: str | os.PathLike[str] | None) -> None:
    """Load a tiny dotenv subset without adding another runtime dependency.

    Example: `load_env_file(".env")`.
    """

    if not path:
        return

    env_path = Path(path).expanduser()
    if not env_path.exists():
        return

    for raw_line in env_path.read_text(encoding="utf-8-sig").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export ") :].lstrip()
        if "=" not in line:
            continue

        key, value = line.split("=", 1)
        key = key.strip()
        if not key:
            continue
        os.environ.setdefault(key, strip_env_quotes(value))


def api_key(args: argparse.Namespace) -> str:
    """Resolve the OpenAI API key from env or the configured env file.

    Example: `api_key(args)`.
    """

    load_env_file(getattr(args, "openai_env_file", cfg.DEFAULT_OPENAI_ENV_FILE))
    key = os.environ.get("OPENAI_API_KEY", "").strip()
    if not key:
        raise RuntimeError(
            "OPENAI_API_KEY is not set. Add it to the .env file next to this script "
            "or set it in the environment."
        )
    return key


def responses_api_request(args: argparse.Namespace, payload: dict[str, object]) -> dict[str, object]:
    """Send one structured inference request through the selected text provider."""

    profile = ai_profiles.text_profile(args)
    if profile is None:
        root = ai_profiles.SPECS[ai_profiles.Provider.OPENAI].base_url
        return _request(args, f"{root}/responses", "OpenAI", api_key(args), payload)
    payload = payload | {"model": profile.spec.text_model}
    root = profile.api_root()
    if profile.provider in {ai_profiles.Provider.OPENAI, ai_profiles.Provider.FREEMODEL}:
        return _request(args, f"{root}/responses", profile.spec.label, profile.api_key(), payload)
    return _chat_request(args, profile, payload)


def _request(args: argparse.Namespace, url: str, label: str, key: str, payload: dict,
             *, provider: ai_profiles.Provider | None = None) -> dict:
    """Send JSON within the caller's budget, with a tighter cap for Workers AI."""

    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    work = ai_http.Work(model=payload.get("model", ""))
    timeout = getattr(args, "openai_timeout", cfg.DEFAULT_OPENAI_TIMEOUT)
    retries = max(0, int(getattr(args, "openai_max_retries", cfg.DEFAULT_OPENAI_MAX_RETRIES)))
    if provider == ai_profiles.Provider.CLOUDFLARE:
        timeout, retries = min(timeout, 60), min(retries, 1)
    return ai_http.Request(url, label, key, body, work=work).send(timeout=timeout, retries=retries)


def _chat_request(args: argparse.Namespace, profile: ai_profiles.Profile, payload: dict) -> dict:
    """Translate the app's prompt and schema to Groq or Workers AI Chat Completions."""

    messages = []
    if instructions := payload.get("instructions"):
        messages.append({"role": "system", "content": instructions})
    messages.append({"role": "user", "content": payload["input"]})
    body = {"model": payload["model"], "messages": messages}
    fmt = payload.get("text", {}).get("format")
    root = profile.api_root()
    cloudflare = profile.provider == ai_profiles.Provider.CLOUDFLARE
    if cloudflare:
        root += "/v1"
        body["chat_template_kwargs"] = {"enable_thinking": False}
        body["max_completion_tokens"] = payload.get("max_output_tokens", 4096)
        if fmt:
            # Gemma's strict schema requests can stall even on small batches.
            schema = json.dumps(fmt["schema"], ensure_ascii=False, separators=(",", ":"))
            guidance = ("\nReturn only a JSON object with the requested results. "
                        "Use the following JSON Schema to structure the result. Do not copy the schema.\n")
            body["messages"] = [{"role": "system", "content": (instructions or "") + guidance + schema}, messages[-1]]
            body["response_format"] = {"type": "json_object"}
    else:
        if fmt:
            schema = {k: v for k, v in fmt.items() if k != "type"}
            if schema.get("strict") and not _strict_objects(schema["schema"]):
                # Groq requires closed objects with every property required in strict mode.
                # Keep the original schema for best-effort decoding and validate it in the caller.
                schema["strict"] = False
            body["response_format"] = {
                "type": fmt["type"], "json_schema": schema,
            }
        if effort := payload.get("reasoning", {}).get("effort"):
            body["reasoning_effort"] = effort
    data = _request(args, f"{root}/chat/completions", profile.spec.label, profile.api_key(), body,
                    provider=profile.provider)
    result = _chat_result(data, profile.spec.label)
    if cloudflare and fmt:
        result["output_text"] = strip_json_code_fence(result["output_text"])
    return result


def _strict_objects(schema: dict) -> bool:
    """Check Groq's closed-object rules through nested models and references."""

    pending = [schema]
    while pending:
        node = pending.pop()
        if isinstance(node, dict):
            if node.get("type") == "object" and (
                node.get("additionalProperties") is not False
                or set(node.get("required", ())) != set(node.get("properties", ()))
            ):
                return False
            pending.extend(node.values())
        elif isinstance(node, list):
            pending.extend(node)
    return True


def _chat_result(data: dict, label: str) -> dict:
    """Normalize Chat Completions output and usage for existing response validators."""

    try:
        choice = data["choices"][0]
        text = choice["message"]["content"]
    except (KeyError, TypeError, IndexError):
        raise RuntimeError(f"{label} did not return a completion.") from None
    if choice.get("finish_reason") in {"length", "content_filter"} or not isinstance(text, str) or not text.strip():
        raise RuntimeError(f"{label} did not return complete text ({choice.get('finish_reason')}).")
    usage = data.get("usage") or {}
    return {"output_text": text, "usage": {
        "input_tokens": usage.get("prompt_tokens"),
        "output_tokens": usage.get("completion_tokens"),
        "total_tokens": usage.get("total_tokens"),
        "output_tokens_details": usage.get("completion_tokens_details"),
    }}



def response_output_text(data: dict[str, object]) -> str:
    """Extract text from both current and nested Responses API response shapes.

    Example: `response_output_text(response)`.
    """

    output_text = data.get("output_text")
    if isinstance(output_text, str) and output_text.strip():
        return output_text

    parts: list[str] = []
    output = data.get("output")
    if isinstance(output, list):
        for item in output:
            if not isinstance(item, dict):
                continue
            content = item.get("content")
            if not isinstance(content, list):
                continue
            for entry in content:
                if not isinstance(entry, dict):
                    continue
                text = entry.get("text")
                if isinstance(text, str):
                    parts.append(text)

    text = "".join(parts).strip()
    if not text:
        status = data.get("status")
        raise RuntimeError(f"OpenAI response did not include output text; status={status!r}")
    return text


def print_usage(data: dict[str, object], *, label: str | None = None) -> None:
    """Print Responses API token accounting with an optional operation label.

    Example: `print_usage(response, label="chapter plan")`.
    """

    usage = data.get("usage")
    if not isinstance(usage, dict):
        return

    input_tokens = usage.get("input_tokens")
    output_tokens = usage.get("output_tokens")
    total_tokens = usage.get("total_tokens")
    output_details = usage.get("output_tokens_details")
    reasoning_tokens = None
    if isinstance(output_details, dict):
        reasoning_tokens = output_details.get("reasoning_tokens")

    parts: list[str] = []
    if isinstance(input_tokens, int):
        parts.append(f"input={input_tokens}")
    if isinstance(output_tokens, int):
        parts.append(f"output={output_tokens}")
    if isinstance(reasoning_tokens, int):
        parts.append(f"reasoning={reasoning_tokens}")
    if isinstance(total_tokens, int):
        parts.append(f"total={total_tokens}")
    if not parts:
        return

    suffix = f" for {label}" if label else ""
    print(f"OpenAI token usage{suffix}: " + ", ".join(parts))


def strip_json_code_fence(text: str) -> str:
    """Accept JSON wrapped in a Markdown fence despite structured prompting.

    Example: `strip_json_code_fence("```json\\n{}\\n```")`.
    """

    stripped = text.strip()
    if not stripped.startswith("```"):
        return stripped

    lines = stripped.splitlines()
    if lines and lines[0].startswith("```"):
        lines = lines[1:]
    if lines and lines[-1].strip() == "```":
        lines = lines[:-1]
    return "\n".join(lines).strip()


def format_index_list(indexes: list[int], *, limit: int = 12) -> str:
    """Format integer indexes compactly for API validation errors.

    Example: `format_index_list([1, 2, 3])`.
    """

    if len(indexes) <= limit:
        return ", ".join(str(index) for index in indexes)
    shown = ", ".join(str(index) for index in indexes[:limit])
    return f"{shown}, ... ({len(indexes)} total)"
