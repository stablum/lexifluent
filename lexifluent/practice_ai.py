"""Shared structured Responses transport for practice providers.

Example: vocabulary generation and verb correction share credentials and strict schema handling.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import re
from collections.abc import Collection
from typing import Literal

import pydantic as pd

from lexifluent import ai_http, ai_profiles
from lexifluent import cfg
from lexifluent import language_pairs
from lexifluent import openai_client
from lexifluent import task_cancel


_FIELDS = {
    "dutch": "learning_text", "english": "reference_text",
    "dutch_forms": "learning_forms", "english_forms": "reference_forms",
    "corrected_english": "reference_translation",
}
_STORED_FIELDS = {role: field for field, role in _FIELDS.items()}
_DIRECTIONS = {"nl_en": "learning_to_reference", "en_nl": "reference_to_learning",
               "listen_nl": "dictation", "sound_nl": "sound_alike"}
_IDENTIFIERS = re.compile(r"\b(?:" + "|".join((*_FIELDS, *_DIRECTIONS)) + r")\b")


def _role_fields(value, fields: dict[str, str], *, encode: bool = False):
    """Adapt provider objects without rewriting quoted text, e.g. a sentence about Dutch."""

    if isinstance(value, list):
        return [_role_fields(item, fields, encode=encode) for item in value]
    if isinstance(value, dict):
        result = {fields.get(key, key): _role_fields(item, fields, encode=encode) for key, item in value.items()}
        if encode and isinstance(direction := result.get("direction"), str):
            result["direction"] = _DIRECTIONS.get(direction, direction)
        return result
    return value


def _label_schema(schema: dict) -> None:
    """Expose the same role names in strict JSON Schema, e.g. require learning_text in each sentence draft."""

    if props := schema.get("properties"):
        schema["properties"] = {_FIELDS.get(key, key): value for key, value in props.items()}
        schema["required"] = [_FIELDS.get(key, key) for key in schema.get("required", ())]
        for key in props.keys() & _FIELDS.keys():
            props[key]["title"] = _FIELDS[key].replace("_", " ").capitalize()
    for value in schema.values():
        if isinstance(value, dict):
            _label_schema(value)
        elif isinstance(value, list):
            for item in value:
                if isinstance(item, dict):
                    _label_schema(item)


class StructuredGenerator:
    """Keep HTTP policy outside linguistic tasks; e.g. a failed correction can be retried explicitly."""

    _purpose = ai_profiles.Purpose.PRACTICE

    def __init__(
        self, args: argparse.Namespace | None = None, *, pair: language_pairs.LanguagePair,
    ) -> None:
        """Use the dedicated practice model; e.g. verb exercises do not change subtitle settings."""

        self._args = ai_profiles.for_purpose(args, self._purpose)
        self.pair = pair
        self._args.openai_timeout = 90.0
        self._args.openai_max_retries = 0
        self.reasoning = getattr(self._args, "openai_practice_reasoning", cfg.DEFAULT_PRACTICE_REASONING)

    @property
    def model(self) -> str:
        """Attribute new exercises to the model that will actually generate them."""

        if identity := ai_profiles.text_identity(self._args):
            return identity
        return getattr(self._args, "openai_practice_model", cfg.DEFAULT_PRACTICE_MODEL)

    @staticmethod
    def _draft_batch[T: pd.BaseModel](batch: type[T], draft: type[pd.BaseModel], id_field: str,
                                    ids: Collection[int], **fields) -> type[T]:
        """Constrain array size and IDs at the provider, e.g. only two planned sentence anchors can appear."""
        fields[id_field] = (Literal[tuple(ids)], ...)
        item = pd.create_model(draft.__name__, __base__=draft, **fields)
        size = pd.Field(min_length=len(ids), max_length=len(ids))
        return pd.create_model(batch.__name__, __base__=batch, questions=(list[item], size))

    def _request[T: pd.BaseModel](self, model: type[T], prompt: str, document: dict, *, timeout: float | None = None) -> T:
        """Validate a complete strict-schema result; e.g. refusal or truncated JSON never becomes a grade."""

        if control := task_cancel.current():
            control.checkpoint()
        learning, reference = (language_pairs.language_name(code) for code in self.pair)
        prompt = prompt.replace("<learning>", learning).replace("<reference>", reference)
        schema = model.model_json_schema()
        use_roles = self.pair != language_pairs.DEFAULT
        if use_roles:
            # Keep catalog keys out of the model's language instructions and response schema.
            keys = _FIELDS | _DIRECTIONS
            prompt = _IDENTIFIERS.sub(lambda match: keys[match[0]], prompt)
            prompt = (f"Learning language: {learning}. Reference language: {reference}. "
                      f"Use {learning} in learning_text and learning_forms, and {reference} in reference_text, "
                      "reference_forms and reference_translation whenever those fields are requested. "
                      "Only teach grammatical features applicable to the specified languages. " + prompt)
            document = _role_fields(document, _FIELDS, encode=True)
            _label_schema(schema)
        payload = {"model": self.model, "instructions": prompt,
                   "input": json.dumps(document, ensure_ascii=False), "store": False,
                   "reasoning": {"effort": self.reasoning},
                   "text": {"format": {"type": "json_schema", "name": model.__name__.lower(),
                                       "strict": True, "schema": schema}}}
        args = self._args
        if timeout is not None:
            args = argparse.Namespace(**vars(self._args))
            args.openai_timeout = timeout
        # A socket timeout alone resets every time the provider sends another byte.
        limit = ai_http.budget(min(90, args.openai_timeout)) if ai_http.preparing.get() else contextlib.nullcontext()
        with limit:
            result = openai_client.responses_api_request(args, payload)
        if control := task_cancel.current():
            control.checkpoint()
        output = openai_client.response_output_text(result)
        if use_roles:
            output = json.dumps(_role_fields(json.loads(output), _STORED_FIELDS), ensure_ascii=False)
        return model.model_validate_json(output)
