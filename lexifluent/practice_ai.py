"""Shared structured Responses transport for practice providers.

Example: vocabulary generation and verb correction share credentials and strict schema handling.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import time
from collections.abc import Collection
from typing import Literal

import pydantic as pd

from lexifluent import ai_health, ai_http, ai_profiles
from lexifluent import cfg
from lexifluent import language_pairs
from lexifluent import openai_client
from lexifluent import task_cancel


_PATIENCE = 180  # Seconds one request may wait for a free slot, e.g. not until a daily allowance resets.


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
        # Stored fields already carry language roles, so every pair shares one provider contract.
        prompt = (f"Learning language: {learning}. Reference language: {reference}. "
                  f"Use {learning} in learning_text and learning_forms, and {reference} in reference_text, "
                  "reference_forms and reference_translation whenever those fields are requested. "
                  "Only teach grammatical features applicable to the specified languages. "
                  + prompt.replace("<learning>", learning).replace("<reference>", reference))
        payload = {"model": self.model, "instructions": prompt,
                   "input": json.dumps(document, ensure_ascii=False), "store": False,
                   "reasoning": {"effort": self.reasoning},
                   "text": {"format": {"type": "json_schema", "name": model.__name__.lower(),
                                       "strict": True, "schema": model.model_json_schema()}}}
        args = self._args
        if timeout is not None:
            args = argparse.Namespace(**vars(self._args))
            args.openai_timeout = timeout
        result = self._prepare(args, payload) if ai_http.preparing.get() else openai_client.responses_api_request(args, payload)
        if control := task_cancel.current():
            control.checkpoint()
        return model.model_validate_json(openai_client.response_output_text(result))

    @staticmethod
    def _prepare(args, payload) -> dict:
        """Sit out short limits on every profile, e.g. a minute after parallel exercises filled a free account."""

        end = time.monotonic() + _PATIENCE
        while True:
            try:
                # A socket timeout alone resets every time the provider sends another byte.
                with ai_http.budget(min(90, args.openai_timeout)):
                    return openai_client.responses_api_request(args, payload)
            except ai_http.RequestError as exc:
                chain = ai_profiles.text_chain(args)
                # A single profile has no recorded cooldown to wait for.
                if exc.status != 429 or len(chain) < 2:
                    raise
                # Another worker's request can end at any moment, so check a busy profile every second.
                pause = max(1, ai_health.current.cooldown(chain))
                if time.monotonic() + pause > end:
                    raise
            if control := task_cancel.current():
                control.delay(pause)
            else:
                time.sleep(pause)
