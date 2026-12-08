"""Minimal OpenAI Responses API client with dotenv loading and retries.

Example: `openai_client.responses_api_request(args, payload)`.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

import jsonschema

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


class StructuredOutputError(RuntimeError):
    """Distinguish malformed model output from authorization and quota failures."""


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
    if profile.provider == ai_profiles.Provider.CLOUDFLARE:
        return _cloudflare_request(args, profile, payload)
    return _chat_request(args, profile, payload)


def _request(args: argparse.Namespace, url: str, label: str, key: str, payload: dict,
             *, provider: ai_profiles.Provider | None = None, single_attempt: bool = False) -> dict:
    """Send JSON within the caller's budget, with a tighter cap for Workers AI."""

    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    work = ai_http.Work(model=payload.get("model", ""))
    timeout = getattr(args, "openai_timeout", cfg.DEFAULT_OPENAI_TIMEOUT)
    retries = max(0, int(getattr(args, "openai_max_retries", cfg.DEFAULT_OPENAI_MAX_RETRIES)))
    if provider == ai_profiles.Provider.CLOUDFLARE:
        timeout, retries = min(timeout, 60), min(retries, 1)
    return ai_http.Request(url, label, key, body, work=work).send(
        timeout=timeout, retries=0 if single_attempt else retries,
    )


def _messages(payload: dict) -> list[dict[str, str]]:
    """Build the system and user turns for an OpenAI-compatible chat request."""

    messages = []
    if instructions := payload.get("instructions"):
        messages.append({"role": "system", "content": instructions})
    messages.append({"role": "user", "content": payload["input"]})
    return messages


def _chat_request(args: argparse.Namespace, profile: ai_profiles.Profile, payload: dict) -> dict:
    """Translate the app's prompt and schema to Groq Chat Completions."""

    body = {"model": payload["model"], "messages": _messages(payload)}
    if fmt := payload.get("text", {}).get("format"):
        schema = {k: v for k, v in fmt.items() if k != "type"}
        if schema.get("strict") and not _strict_objects(schema["schema"]):
            # Groq requires closed objects with every property required in strict mode.
            # Keep the original schema for best-effort decoding and validate it in the caller.
            schema["strict"] = False
        body["response_format"] = {"type": fmt["type"], "json_schema": schema}
    if effort := payload.get("reasoning", {}).get("effort"):
        body["reasoning_effort"] = effort
    data = _request(args, f"{profile.api_root()}/chat/completions", profile.spec.label, profile.api_key(), body)
    return _chat_result(data, profile.spec.label)


def _cloudflare_request(args: argparse.Namespace, profile: ai_profiles.Profile, payload: dict) -> dict:
    """Use Workers AI's named schema, with one function-result retry when structured output fails."""

    fmt = payload.get("text", {}).get("format")
    body = {
        "model": payload["model"], "messages": _messages(payload),
        "chat_template_kwargs": {"enable_thinking": False},
        "max_completion_tokens": payload.get("max_output_tokens", 4096),
        "temperature": 0,
    }
    url = f"{profile.api_root()}/v1/chat/completions"
    label, key = profile.spec.label, profile.api_key()
    if not fmt:
        data = _request(args, url, label, key, body, provider=profile.provider)
        return _chat_result(data, label)

    schema = {field: fmt[field] for field in ("name", "schema", "strict") if field in fmt}
    validator = jsonschema.Draft202012Validator(schema["schema"])
    schema["schema"] = _cloudflare_grammar(schema["schema"])
    try:
        native = body | {"response_format": {"type": "json_schema", "json_schema": schema}}
        data = _request(args, url, label, key, native, provider=profile.provider, single_attempt=True)
        return _validate_cloudflare_result(_chat_result(data, label), validator)
    except StructuredOutputError:
        pass
    except ai_http.RequestError as exc:
        if exc.status not in {None, 400, 408, 422, 500, 502, 503, 504}:
            raise

    print(f"{label} did not return valid {schema['name']} data. Retrying once as a named function result.", flush=True)
    name = schema["name"]
    # This function is a response envelope. Lexifluent only reads the arguments.
    fn = {"name": name, "description": "Submit the requested results.", "parameters": schema["schema"],
          "strict": schema.get("strict", False)}
    named = body | {"tools": [{"type": "function", "function": fn}],
                    "tool_choice": {"type": "function", "function": {"name": name}}, "parallel_tool_calls": False}
    data = _request(args, url, label, key, named, provider=profile.provider, single_attempt=True)
    return _validate_cloudflare_result(_chat_result(data, label, function=name), validator)


def _cloudflare_grammar(schema):
    """Keep array uniqueness in local validation because the Workers AI grammar rejects that keyword."""

    if isinstance(schema, list):
        return [_cloudflare_grammar(item) for item in schema]
    if not isinstance(schema, dict):
        return schema
    return {key: _cloudflare_grammar(value) for key, value in schema.items()
            if key != "uniqueItems" or schema.get("type") != "array"}


def _validate_cloudflare_result(result: dict, validator: jsonschema.Draft202012Validator) -> dict:
    """Check returned JSON locally before a Gemma result enters a task's validator."""

    text = strip_json_code_fence(result["output_text"])
    try:
        document = json.loads(text)
    except ValueError:
        raise StructuredOutputError("Cloudflare Workers AI returned invalid structured JSON.") from None
    if issue := next(validator.iter_errors(document), None):
        raise StructuredOutputError(f"Cloudflare Workers AI output failed schema validation ({issue.validator}).")
    return result | {"output_text": text}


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


def _chat_result(data: dict, label: str, *, function: str | None = None) -> dict:
    """Normalize ordinary chat text or the arguments of the requested function."""

    try:
        choice = data["choices"][0]
        finish = choice.get("finish_reason")
        if finish == "content_filter":
            raise RuntimeError(f"{label} filtered the completion.")
        message = choice["message"]
        if function:
            call, = message["tool_calls"]
            target = call["function"]
            if call["type"] != "function" or target["name"] != function:
                raise ValueError("Unexpected function")
            text = target["arguments"]
        else:
            text = message["content"]
    except (AttributeError, KeyError, TypeError, IndexError, ValueError):
        raise StructuredOutputError(f"{label} did not return the requested completion.") from None
    if finish == "length" or not isinstance(text, str) or not text.strip():
        raise StructuredOutputError(f"{label} did not return complete text ({finish}).")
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
