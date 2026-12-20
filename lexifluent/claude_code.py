"""Use the locally signed-in Claude CLI for text generation."""

import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from lexifluent import ai_http
from lexifluent import ai_profiles
from lexifluent import proc
from lexifluent import resource_usage as resources


_SIGN_IN = "Run claude auth login in a terminal and sign in with a paid Claude plan."


def infer(spec: ai_profiles.ProviderSpec, payload: dict, *, timeout: float, effort: str) -> dict:
    """Run a bounded Haiku request using the user's own Claude Code login."""

    binary = "claude.exe" if os.name == "nt" else "claude"
    installed = shutil.which(binary) or Path.home() / ".local" / "bin" / binary
    executable = Path(installed).resolve()
    if not executable.is_file():
        raise ai_http.RequestError(f"Install the native Claude Code CLI, then sign in. {_SIGN_IN}")

    with tempfile.TemporaryDirectory(prefix="lexifluent-claude-") as work_dir:
        options = proc.child_process_kwargs(cwd=Path(work_dir))
        # A shell API key, gateway, or inherited model setting must not select a different billing route.
        env = {key: value for key, value in options["env"].items()
               if not key.upper().startswith(("ANTHROPIC_", "CLAUDE_CODE_"))}
        env.update(CLAUDE_CODE_SAFE_MODE="1", CLAUDE_CODE_MAX_RETRIES="1")
        options["env"] = env
        code, auth = _run([executable, "auth", "status"], options, timeout=min(timeout, 15))
        if (code or auth.get("loggedIn") is not True or auth.get("authMethod") != "claude.ai"
                or auth.get("apiProvider") != "firstParty"
                or auth.get("subscriptionType") in {None, "", "free"}):
            raise ai_http.RequestError(f"Claude Code could not confirm a paid Claude login. {_SIGN_IN}", status=401)

        cmd = [executable, "-p", "--model", spec.text_model, "--effort", effort,
               "--output-format", "json", "--tools", "", "--no-chrome",
               "--strict-mcp-config", "--mcp-config", '{"mcpServers":{}}',
               "--disallowedTools", "mcp__*", "--disable-slash-commands",
               "--no-session-persistence", "--max-turns", "3"]
        if instructions := payload.get("instructions"):
            path = Path(work_dir) / "instructions.txt"
            path.write_text(instructions, encoding="utf-8")
            cmd.extend(("--system-prompt-file", str(path)))
        if fmt := payload.get("text", {}).get("format"):
            schema = json.dumps(_grammar(fmt["schema"]), ensure_ascii=False, separators=(",", ":"))
            cmd.extend(("--json-schema", schema))
        if limit := payload.get("max_output_tokens"):
            env["CLAUDE_CODE_MAX_OUTPUT_TOKENS"] = str(limit)
        ai_http.Work(model=spec.text_model).announce(spec.label)
        code, data = _run(cmd, options, timeout=min(timeout, 120), prompt=payload["input"])

    usage = data.get("usage") or {}
    if "input_tokens" in usage:
        cached = usage.get("cache_read_input_tokens", 0)
        uncached = usage["input_tokens"] + usage.get("cache_creation_input_tokens", 0)
        usage = usage | {"input_tokens": uncached + cached, "input_tokens_details": {"cached_tokens": cached}}
    counts = resources.Usage.token_counts(usage)._replace(attempts=1, responses=int(bool(data)))
    resources.record(resources.Kind.TEXT, spec.label, spec.text_model, **counts._asdict())
    if code or data.get("is_error") or data.get("subtype") != "success":
        detail = str(data.get("result") or data.get("errors", [])).casefold()
        if any(term in detail for term in ("usage limit", "rate limit", "hit your limit")):
            raise ai_http.RequestError("Claude plan usage limit reached. Retry when your allowance resets.", status=429)
        if any(term in detail for term in ("login", "sign in", "unauthorized")):
            raise ai_http.RequestError(f"Claude Code authentication failed. {_SIGN_IN}", status=401)
        raise ai_http.RequestError(
            "Claude Code could not complete the Haiku request. Check Claude Code is up to date and retry."
        )
    return data | {"usage": usage}


def _run(cmd: list, options: dict, *, timeout: float, prompt: str = "") -> tuple[int, dict]:
    """Capture a CLI JSON object without logging account details or prompt text."""

    try:
        result = subprocess.run(cmd, input=prompt, capture_output=True, encoding="utf-8",
                                errors="replace", timeout=timeout, **options)
    except subprocess.TimeoutExpired:
        raise ai_http.RequestError("Claude Code timed out. Retry the request.", status=408) from None
    except OSError:
        raise ai_http.RequestError("Could not start Claude Code. Check the native installation.") from None
    try:
        data = json.loads(result.stdout)
    except ValueError:
        data = {}
    return result.returncode, data if isinstance(data, dict) else {}


def _grammar(schema: dict) -> dict:
    """Relax array bounds for Claude's decoder while keeping the caller's exact validation."""

    schema = schema.copy()
    if schema.get("type") == "array":
        if "minItems" in schema:
            schema["minItems"] = min(schema["minItems"], 1)
        schema.pop("maxItems", None)
        schema.pop("uniqueItems", None)
        if isinstance(schema.get("items"), dict):
            schema["items"] = _grammar(schema["items"])
    for field in ("properties", "$defs"):
        if field in schema:
            schema[field] = {name: _grammar(value) for name, value in schema[field].items()}
    return schema
