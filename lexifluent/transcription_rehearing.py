"""Repair subtitle lines that no one-word correction could settle, by listening to them again.

Example: `Rehearing(judge, requests, video, 40)` finds geruif, and turns 'zand en geruif' into 'dan zal er geweld'.
"""

from __future__ import annotations

from itertools import batched

from lexifluent import openai_client
from lexifluent import transcription_review_api as api
from lexifluent import transcription_rules as rules


# Lines heard again per video: 20 took one to two minutes on a laptop's graphics card. A processor is much slower.
_MAX_CUES = {"cuda": 20}
_MAX_CUES_CPU = 6
_CONTEXT_CUES = 3
_WORDS_PER_CUE = 5  # A rare word takes one short line in a request, where a reviewed cue needs its neighbors and a reply.


def max_cues(device: str | None) -> int:
    """Limit the lines that are heard again to what the machine decodes in reasonable time, e.g. 20 with CUDA."""

    return _MAX_CUES.get(device, _MAX_CUES_CPU)


class Rehearing:
    """Let the AI explain several hearings of one line together, because each is wrong in its own way."""

    def __init__(self, judge: rules.Rules, requests: api.ReviewRequests, video: dict, batch_cues: int) -> None:
        """Bind the corrected transcript and the page of its video, e.g. a title about the riot police."""

        self._judge = judge
        self._requests = requests
        self._video = video
        self._batch_cues = batch_cues

    def unclear(self, unsettled: list[rules.Unsettled]) -> list[rules.Unsettled]:
        """Add broken words that the reviewer passed over to those it could not correct, e.g. geruif without any proposal."""

        rare = {idx: self._judge.rare_words(idx) for idx in range(1, len(self._judge.cues) + 1)}
        found = [item for item in unsettled if item.word in rare.get(item.cue, ())]
        seen = {(item.cue, item.word) for item in found}
        others = [(idx, word) for idx, words in rare.items() for word in dict.fromkeys(words) if (idx, word) not in seen]
        for part in batched(others, self._batch_cues * _WORDS_PER_CUE):
            candidates = [{"index": n, "word": word, "line": self._line(idx)} for n, (idx, word) in enumerate(part, 1)]
            try:
                broken = self._requests.broken({"video": self._video, "candidates": candidates})
            except (api.InvalidReply, openai_client.StructuredOutputError) as exc:
                print(f"Could not look for more broken words: {exc}", flush=True)
                break
            found.extend(rules.Unsettled(*part[n - 1]) for n in sorted(broken))
        return found

    def _line(self, cue: int) -> str:
        """Show a wrapped subtitle as one line, e.g. 'zand en geruif worden gebruikt'."""

        return " ".join(self._judge.cues[cue - 1].text.split())

    def repairs(self, unsettled: list[rules.Unsettled], hearings: dict[int, list[str]]) -> list[api.Edit]:
        """Propose, bound and independently check repairs, e.g. one request of each kind for most videos."""

        approved = []
        for cues in batched(hearings, self._batch_cues):
            document = self._document([item for item in unsettled if item.cue in cues], hearings)
            try:
                eligible = self._eligible(self._requests.repair(document), hearings)
                candidates = {edit: self._rivals(edit, unsettled) for edit in eligible}
                approved.extend(self._requests.check_repairs(candidates, document) if candidates else [])
            except (api.InvalidReply, openai_client.StructuredOutputError) as exc:
                print(f"Kept the lines that were heard again: {exc}", flush=True)  # They are no worse than before.
        for edit in approved:
            print(f"Transcription cue {edit.cue}: {edit.original!r} → {edit.replacement!r} (heard again)", flush=True)
        return approved

    def _document(self, unsettled: list[rules.Unsettled], hearings: dict[int, list[str]]) -> dict:
        """Show each line beside its hearings and neighbors, e.g. the order to leave that comes before a warning."""

        targets = sorted({item.cue for item in unsettled})
        nearby = {idx + shift for idx in targets for shift in range(-_CONTEXT_CUES, _CONTEXT_CUES + 1)}
        text = {idx: self._line(idx) for idx in sorted(nearby) if 1 <= idx <= len(self._judge.cues)}
        return {"video": self._video, "cues": [{"cue": idx, "text": line} for idx, line in text.items()],
                "editable_cues": targets,
                "unsettled": [{"cue": item.cue, "text": text[item.cue], "word": item.word, "elsewhere": self._elsewhere(item),
                               "hearings": hearings[item.cue]} for item in unsettled]}

    def _elsewhere(self, item: rules.Unsettled) -> list[dict]:
        """Quote the speakers' own use of a similar word, e.g. techproducten twenty seconds before techbedrukte."""

        return [{"word": word, "line": self._line(cue)} for cue, word in self._judge.resembling(item)]

    def _rivals(self, edit: api.Edit, unsettled: list[rules.Unsettled]) -> list[dict]:
        """List other readings, e.g. the refused gruis. Only the check sees that one, because a proposer avoids or copies it."""

        items = [item for item in unsettled if item.cue == edit.cue and item.word in edit.original.split(" ")]
        readings = [reading for item in items for reading in [{"word": item.refused}, *self._elsewhere(item)]]
        return [reading for reading in readings if reading["word"] and reading["word"].lower() not in edit.replacement.lower()]

    def _eligible(self, proposed: list[api.Repair], hearings: dict[int, list[str]]) -> list[api.Edit]:
        """Keep short, separate repairs that the sound supports, e.g. two in one line but no rewritten sentence."""

        eligible: list[api.Edit] = []
        for repair in proposed:
            edit, heard = self._judge.phrase(repair), hearings.get(repair.cue)
            if edit is None or heard is None:
                reason = "original text has no single place in a line that was heard again"
            elif not self._judge.separate([*(other for other in eligible if other.cue == edit.cue), edit]):
                reason = "overlaps another repair"
            else:
                reason = self._judge.phrase_rejection(edit, heard)
            change = f"transcription cue {repair.cue}: {repair.original!r} → {repair.replacement!r}"
            if reason:
                print(f"Rejected {change} ({reason}).", flush=True)
            else:
                print(f"Proposed {change} (heard again)", flush=True)
                eligible.append(edit)
        return eligible
