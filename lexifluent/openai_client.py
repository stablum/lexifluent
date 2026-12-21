"""Minimal OpenAI Responses API client with dotenv loading and retries.

Example: `openai_client.responses_api_request(args, payload)`.
"""

from __future__ import annotations

import argparse
import json

import jsonschema

from lexifluent import ai_http
from lexifluent import i18n
from lexifluent import ai_models, ai_thinking
from lexifluent import ai_profiles
from lexifluent import ai_quota
from lexifluent import cfg
from lexifluent import claude_code


_STRUCTURED_RETRY_STATUSES = {None, 400, 408, 422, 500, 502, 503, 504}


def api_key(args: argparse.Namespace) -> str:
    """Explain how to choose a text provider when the environment fallback is empty."""

    path = getattr(args, "openai_env_file", cfg.DEFAULT_OPENAI_ENV_FILE)
    key = ai_profiles.environment_key(path)
    if not key:
        message = ai_profiles.setup_help()
        if getattr(args, "library_ai", None) is False:
            message += " For CLI use, pass --library-ai after setup or set OPENAI_API_KEY for OpenAI."
        raise RuntimeError(message)
    return key


class StructuredOutputError(ai_http.InvalidOutput):
    """Distinguish malformed model output from authorization and quota failures."""


def responses_api_request(args: argparse.Namespace, payload: dict[str, object]) -> dict[str, object]:
    """Send one structured inference request through the selected text provider."""

    purpose = ai_profiles.text_purpose(args)
    label = ai_profiles.TASKS.get(purpose, i18n.mark("Text generation"))
    if getattr(args, "_provider_test", False):
        label = i18n.mark("Test provider")
    token = ai_http.text_task.set(i18n.tr(label))
    try:
        return _route(args, payload)
    finally:
        ai_http.text_task.reset(token)


def _route(args, payload):
    """Apply the configured fallback order, e.g. when translation exhausts a quota."""
    chain = ai_profiles.text_chain(args)
    if not chain:
        if ai_profiles.text_disabled(args):
            raise RuntimeError(ai_profiles.setup_help())
        chain = (ai_profiles.ENV._replace(model=payload.get("model", "")),)
    if getattr(args, "_provider_test", False):
        return _generate(args, chain[0], payload)

    def usable(profile, result):
        """Score native schemas without disrupting caller repair, e.g. a partial subtitle batch."""
        if result.get("error") or result.get("status") in ("failed", "incomplete"):
            return False
        # These clients already validate locally before returning.
        if profile.provider in (ai_profiles.Provider.CLOUDFLARE, ai_profiles.Provider.CLAUDE,
                                *ai_profiles.MODELSCOPE_REGIONS) or profile.prompt_schema:
            return True
        schema = payload.get("text", {}).get("format", {}).get("schema")
        try:
            text = response_output_text(result)
            if schema is None:
                return True
            document = json.loads(strip_json_code_fence(text))
        except (ValueError, RuntimeError):
            return False
        return jsonschema.Draft202012Validator(schema).is_valid(document)

    return ai_quota.route(chain, lambda profile: _generate(args, profile, payload),
                          task=ai_profiles.text_purpose(args), usable=usable)


def _generate(args, profile, payload):
    """Build the selected provider's wire format afresh, e.g. after a Workers AI limit."""
    payload = payload | {"model": profile.spec.text_model}
    fmt = payload.get("text", {}).get("format", {})
    if "prefer_function" in fmt and profile.provider != ai_profiles.Provider.CLOUDFLARE:
        # A Workers verification job may switch to a strict OpenAI-compatible endpoint.
        clean = {key: value for key, value in fmt.items() if key != "prefer_function"}
        payload["text"] = payload["text"] | {"format": clean}
    if profile.provider == ai_profiles.Provider.CLAUDE:
        timeout = getattr(args, "openai_timeout", cfg.DEFAULT_OPENAI_TIMEOUT)
        data = claude_code.infer(profile.spec, payload, timeout=timeout, effort=profile.effort or "low")
        if fmt := payload.get("text", {}).get("format"):
            document = data.get("structured_output")
            validator = jsonschema.Draft202012Validator(fmt["schema"])
            if document is None or not validator.is_valid(document):
                raise StructuredOutputError("Claude did not return valid structured JSON.")
            output = json.dumps(document, ensure_ascii=False)
        else:
            output = data.get("result")
            if not isinstance(output, str) or not output.strip():
                raise StructuredOutputError("Claude did not return complete text.")
        return {"output_text": output, "usage": data["usage"], "provider": profile.spec.label}
    root = profile.api_root()
    if profile.provider in {ai_profiles.Provider.OPENAI, ai_profiles.Provider.FREEMODEL}:
        if profile.effort:
            payload["reasoning"] = payload.get("reasoning", {}) | {"effort": profile.effort}
        key = api_key(args) if profile.id == ai_profiles.ENV.id else profile.api_key()
        return _request(args, f"{root}/responses", profile.spec.label, key, payload)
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
    chained = len(ai_profiles.text_chain(args)) > 1
    return ai_http.Request(url, label, key, body, work=work, route_quota=chained).send(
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
    """Translate the app's prompt and schema to Chat Completions."""

    body = {"model": payload["model"], "messages": _messages(payload)}
    # ModelScope chat routes vary in schema support. Validate prompted JSON locally.
    scope = profile.provider in ai_profiles.MODELSCOPE_REGIONS
    prompt_schema = scope or profile.prompt_schema
    free = profile.provider == ai_profiles.Provider.OPENROUTER and ai_models.Model(payload["model"]).free
    if free:
        body["provider"] = {"max_price": {"prompt": 0, "completion": 0, "request": 0}}
        if ai_http.preparing.get() and payload["model"] == ai_profiles.GLM_53_FREE:
            # GLM requires reasoning and defaults to max, which can monopolize every standby worker.
            body["reasoning"] = {"effort": "low"}
    if limit := payload.get("max_output_tokens"):
        body["max_tokens" if scope else "max_completion_tokens"] = limit
    if fmt := payload.get("text", {}).get("format"):
        schema = {k: v for k, v in fmt.items() if k != "type"}
        if schema.get("strict") and not _strict_objects(schema["schema"]):
            # Groq requires closed objects with every property required in strict mode.
            # Keep the original schema for best-effort decoding and validate it in the caller.
            schema["strict"] = False
        if prompt_schema:
            # Some free endpoints only accept messages. The caller still validates the result.
            instruction = "Return only JSON matching this schema: " + json.dumps(schema["schema"], ensure_ascii=False)
            if body["messages"][0]["role"] == "system":
                body["messages"][0]["content"] += "\n" + instruction
            else:
                body["messages"].insert(0, {"role": "system", "content": instruction})
        else:
            body["response_format"] = {"type": fmt["type"], "json_schema": schema}
        if profile.provider == ai_profiles.Provider.OPENROUTER and "response_format" in body:
            # Only route schema requests to endpoints that honor the supplied parameters.
            body.setdefault("provider", {})["require_parameters"] = True
    body.update(ai_thinking.chat_options(profile, payload.get("reasoning", {}).get("effort", "")))
    try:
        data = _request(args, f"{profile.api_root()}/chat/completions", profile.spec.label, profile.api_key(), body)
    except ai_http.RequestError as exc:
        # Groq rejects the completion itself. Let the caller replace it within its normal draft budget.
        if (profile.provider == ai_profiles.Provider.GROQ and "response_format" in body
                and exc.status == 400 and exc.code == "json_validate_failed"):
            raise StructuredOutputError("Groq rejected the generated JSON. Check field constraints and array sizes.") from None
        raise
    result = _chat_result(data, profile.spec.label)
    if fmt and prompt_schema:
        try:
            text = strip_json_code_fence(result["output_text"])
            jsonschema.Draft202012Validator(fmt["schema"]).validate(json.loads(text))
        except (ValueError, jsonschema.ValidationError):
            raise StructuredOutputError(f"{profile.spec.label} did not return valid structured JSON.") from None
        result["output_text"] = text
    return result


def _cloudflare_request(args: argparse.Namespace, profile: ai_profiles.Profile, payload: dict) -> dict:
    """Use Workers AI's named schema and validate one alternate response format if it fails."""

    fmt = payload.get("text", {}).get("format")
    body = {
        "model": payload["model"], "messages": _messages(payload),
        **ai_thinking.chat_options(profile),
        "max_completion_tokens": payload.get("max_output_tokens", 4096),
        "temperature": 0,
    }
    url = f"{profile.api_root()}/v1/chat/completions"
    label, key = profile.spec.label, profile.api_key()
    if not fmt:
        data = _request(args, url, label, key, body, provider=profile.provider)
        return _chat_result(data, label)

    schema = {field: fmt[field] for field in ("name", "schema", "strict") if field in fmt}
    name = schema["name"]
    original = schema["schema"]
    validator = jsonschema.Draft202012Validator(original)
    grammar = _cloudflare_grammar(original)
    prefer_function = grammar is not None and fmt.get("prefer_function", False)

    def named_result() -> dict:
        """Read the verdicts or rows from a function's arguments without executing it."""

        fn = {"name": name, "description": "Submit the requested results.", "parameters": grammar,
              "strict": schema.get("strict", False)}
        named = body | {"tools": [{"type": "function", "function": fn}],
                        "tool_choice": {"type": "function", "function": {"name": name}}, "parallel_tool_calls": False}
        data = _request(args, url, label, key, named, provider=profile.provider, single_attempt=True)
        return _validate_cloudflare_result(_chat_result(data, label, function=name), validator)

    if prefer_function:
        try:
            return named_result()
        except StructuredOutputError:
            pass
        except ai_http.RequestError as exc:
            if isinstance(exc, ai_http.DeadlineExceeded) or exc.status not in _STRUCTURED_RETRY_STATUSES:
                raise
        print(f"{label} did not return valid {name} data. Retrying once with a JSON schema.", flush=True)

    if grammar is not None:
        native = body | {"response_format": {"type": "json_schema", "json_schema": schema | {"schema": grammar}}}
        try:
            data = _request(args, url, label, key, native, provider=profile.provider, single_attempt=True)
            return _validate_cloudflare_result(_chat_result(data, label), validator)
        except StructuredOutputError:
            if prefer_function:
                raise
        except ai_http.RequestError as exc:
            if prefer_function or isinstance(exc, ai_http.DeadlineExceeded) or exc.status not in _STRUCTURED_RETRY_STATUSES:
                raise
            if "failed to compile json grammar" in str(exc).casefold():
                grammar = None

    if grammar is None:
        print(f"{label} could not use a JSON grammar for {name}. Requesting a JSON object.", flush=True)
        hint = "\n\nReturn a JSON object that matches this schema:\n" + json.dumps(original, ensure_ascii=False)
        instructions = (payload.get("instructions") or "") + hint
        messages = _messages(payload | {"instructions": instructions.strip()})
        plain = body | {"messages": messages, "response_format": {"type": "json_object"}}
        data = _request(args, url, label, key, plain, provider=profile.provider, single_attempt=True)
        return _validate_cloudflare_result(_chat_result(data, label), validator)

    print(f"{label} did not return valid {name} data. Retrying once as a named function result.", flush=True)
    return named_result()


def _cloudflare_grammar(schema: dict) -> dict | None:
    """Inline Pydantic definitions so wrappers cannot break refs, e.g. a passage's question items."""

    refs = {f"#/$defs/{name}": subschema for name, subschema in schema.get("$defs", {}).items()}

    def expand(node, active: frozenset[str] = frozenset()):
        """Expand nested models and leave array uniqueness to the original local validator."""
        if isinstance(node, list):
            return [expand(item, active) for item in node]
        if not isinstance(node, dict):
            return node
        fields = {
            key: expand(value, active) for key, value in node.items()
            if key not in {"$defs", "$ref"} and (key != "uniqueItems" or node.get("type") != "array")
        }
        # Workers' function grammar cannot combine a regex with length bounds (e.g. quiz cues).
        # The original schema still enforces both on every response.
        if node.get("type") == "string" and "pattern" in node:
            fields.pop("minLength", None)
            fields.pop("maxLength", None)
        if (ref := node.get("$ref")) is None:
            return fields
        if ref in active or ref not in refs:
            raise ValueError("Reference cannot be inlined")
        return expand(refs[ref], active | {ref}) | fields

    try:
        return expand(schema)
    except ValueError:
        return None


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
            raise ai_http.FilteredOutput(f"{label} filtered the completion.")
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
    print(f"{data.get('provider', 'OpenAI')} token usage{suffix}: " + ", ".join(parts))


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
