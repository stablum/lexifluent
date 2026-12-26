"""Translate profile thinking choices into supported provider parameters."""

from lexifluent import ai_profiles, cfg

_LEVELS = ("low", "medium", "high")
_SWITCH = ("off", "on")


def router_levels(row: dict) -> tuple[str, ...]:
    """Respect advertised levels, e.g. mandatory GLM cannot disable reasoning."""
    info = row.get("reasoning") or {}
    supported = info.get("supported_efforts") or ()
    order = ("none", "minimal", *_LEVELS, "xhigh", "max")
    if supported:
        return tuple(v for v in order if v in supported and (v != "none" or not info.get("mandatory")))
    if info.get("mandatory") is False:
        return _SWITCH
    return ()


def levels(provider: ai_profiles.Provider, name: str) -> tuple[str, ...]:
    """Limit fixed catalogs to known controls, e.g. GPT-OSS has three effort levels."""
    model = name.lower()
    match provider:
        case ai_profiles.Provider.OPENAI | ai_profiles.Provider.FREEMODEL:
            if model.startswith("gpt-6-luna"):
                return cfg.GPT_6_LUNA_REASONING_EFFORTS
            if model.startswith("gpt-6"):
                return (*_LEVELS, "xhigh", "max")
            if model.startswith("gpt-5."):
                return ("none", *_LEVELS, "xhigh") if not model.startswith("gpt-5.1") else ("none", *_LEVELS)
            if model.startswith("gpt-5"):
                return cfg.GPT_5_MINI_REASONING_EFFORTS
        case ai_profiles.Provider.CLAUDE:
            return _LEVELS if "haiku" in model else (*_LEVELS, "xhigh", "max")
        case ai_profiles.Provider.OPENROUTER:
            if name == ai_profiles.GLM_53_FREE:
                return ("low", "high", "max")
        case ai_profiles.Provider.GROQ:
            if model.startswith("qwen/qwen3.8"):
                return ("none", "default", *_LEVELS)
            if model.startswith("openai/gpt-oss"):
                return _LEVELS
        case ai_profiles.Provider.ZAI:
            return _SWITCH
        case ai_profiles.Provider.SAMBANOVA if model == "minimax-m3.1-flash":
            return (*_LEVELS, "xhigh", "max")
        case (ai_profiles.Provider.CLOUDFLARE | ai_profiles.Provider.MODELSCOPE |
              ai_profiles.Provider.MODELSCOPE_AI | ai_profiles.Provider.SAMBANOVA):
            if "qwen4-" in model:
                return ("off", "low", "high", "xhigh")
            if "qwen3.8" in model:
                return ("off", "low", "medium", "xhigh")
            if "gpt-oss" in model:
                return _LEVELS
            if model == "minimax/minimax-m3":
                return ("disabled", "adaptive", "enabled")
            if "deepseek-v4.1" in model:
                return ("off", "low", "high", "max", *(str(i) for i in range(1, 101)))
            if "deepseek-v4" in model:
                return ("off", "high", "max")
            if "kimi-k3.1" in model or "glm-5.3" in model:
                return ("low", "high", "max")
            if any(part in model for part in ("gemma-4-", "qwen3.5", "qwen3.6", "glm-4.7", "glm-5.2")):
                return _SWITCH
    return ()


def chat_options(profile: ai_profiles.Profile, inherited: str = "") -> dict:
    """Apply effort per attempt so a backup never inherits the primary's override."""
    provider, name, effort = profile.provider, profile.spec.text_model, profile.effort
    if provider == ai_profiles.Provider.OPENROUTER:
        if not effort:
            return {}
        reasoning = {"enabled": effort == "on"} if effort in _SWITCH else {"effort": effort}
        return {"reasoning": reasoning}
    if provider == ai_profiles.Provider.GROQ:
        value = effort or inherited
        return {"reasoning_effort": value} if value in levels(provider, name) else {}
    if provider == ai_profiles.Provider.ZAI:
        # Z.ai thinks unless told otherwise, which is too slow for timed exercises.
        return {"thinking": {"type": "enabled" if effort == "on" else "disabled"}}
    if not effort:
        if provider == ai_profiles.Provider.CLOUDFLARE:
            return {"chat_template_kwargs": {"enable_thinking": False}}
        return {}
    if name.lower() == "minimax/minimax-m3":
        return {"thinking": {"type": effort}}
    if "deepseek-v4" in name.lower():
        options = {"chat_template_kwargs": {"thinking": effort != "off"}}
        if effort != "off":
            options["reasoning_effort"] = int(effort) if effort.isdecimal() else effort
        return options
    if effort in _SWITCH and "qwen4-" not in name.lower():
        return {"chat_template_kwargs": {"enable_thinking": effort == "on"}}
    return {"reasoning_effort": effort}
