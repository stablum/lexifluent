"""Turn recent Dutch translation mistakes into short, locally checked gaps."""

import re
from collections import Counter
from typing import NamedTuple

from yt_whisper_subs import i18n
from yt_whisper_subs import practice


class Gap(NamedTuple):
    """Keep the prompt and answer together, e.g. 'Ik wacht ____ de bus.' takes 'op'."""

    text: str
    answer: str
    explanation: str


_LABELS = {
    "article": i18n.mark("Definite articles"),
    "adjective_ending": i18n.mark("Adjective endings"),
    "preposition": i18n.mark("Fixed prepositions"),
}
_GAPS = {
    "article": (
        Gap("Ik zet de kopjes op ____ tafel.", "de", "Tafel is een de-woord. Je zegt de tafel."),
        Gap("We blijven vandaag in ____ huis.", "het", "Huis is een het-woord. Je zegt het huis."),
        Gap("Hang je jas maar aan ____ kapstok.", "de", "Kapstok is een de-woord. Je zegt de kapstok."),
        Gap("Ze gaf me ____ sleuteltje terug.", "het", "Een verkleinwoord krijgt het in het enkelvoud."),
        Gap("Ik heb ____ ramen dichtgedaan.", "de", "Een meervoud krijgt de, ook al zeg je in het enkelvoud het raam."),
        Gap("Kun je ____ raam even opendoen?", "het", "Raam is een het-woord. Je zegt het raam."),
    ),
    "adjective_ending": (
        Gap("We huren een ____ (groot) huis.", "groot", "Na een krijgt een bijvoeglijk naamwoord bij een enkelvoudig het-woord meestal geen -e."),
        Gap("Het ____ (groot) huis staat leeg.", "grote", "Na het krijgt het bijvoeglijk naamwoord voor het zelfstandig naamwoord meestal -e."),
        Gap("Ze heeft een ____ (nieuw) fiets.", "nieuwe", "Ook na een krijgt het bijvoeglijk naamwoord bij een de-woord meestal -e."),
        Gap("Dat is een ____ (mooi) verhaal.", "mooi", "Verhaal is een het-woord. Na een blijft mooi hier zonder -e."),
        Gap("Ik lees de ____ (nieuw) berichten.", "nieuwe", "Bij een meervoud krijgt het bijvoeglijk naamwoord voor het zelfstandig naamwoord meestal -e."),
        Gap("Ik kocht een ____ (klein) cadeautje.", "klein", "Cadeautje is een het-woord. Na een blijft klein hier zonder -e."),
    ),
    "preposition": (
        Gap("Ik wacht ____ de bus die zo komt.", "op", "Je wacht op iemand of iets dat nog moet komen."),
        Gap("Ze nam deel ____ de wedstrijd.", "aan", "De vaste combinatie is deelnemen aan iets."),
        Gap("Ik ben benieuwd ____ je antwoord.", "naar", "Als je iets graag wilt weten, ben je benieuwd naar het antwoord."),
        Gap("Deze tas bestaat ____ gerecycled plastic.", "uit", "Gebruik bestaan uit om te zeggen waar iets van gemaakt is."),
        Gap("Hij twijfelt ____ de juistheid van dat bericht.", "aan", "Als je niet zeker weet of iets klopt, twijfel je aan de juistheid ervan."),
        Gap("We houden rekening ____ de drukte onderweg.", "met", "De vaste combinatie is rekening houden met iets."),
    ),
}
_INSTRUCTIONS = {
    "article": i18n.mark("Fill in the definite article."),
    "adjective_ending": i18n.mark("Type the correct form of the adjective in parentheses."),
    "preposition": i18n.mark("Complete the fixed expression with a preposition."),
}
_WORDS = re.compile(r"[^\W\d_]+")


def topics(grade: dict) -> set[str]:
    """Use concrete diagnostics, e.g. de/het or a failed adjective-ending assessment."""

    found = set()
    for error in grade["errors"]:
        kind = error["kind"]
        if kind == "preposition":
            found.add(kind)
        elif kind == "article" and {"de", "het"}.intersection(_WORDS.findall(error["correction"].casefold())):
            found.add(kind)
        elif kind == "agreement":
            before = set(_WORDS.findall(error["evidence"].casefold()))
            after = set(_WORDS.findall(error["correction"].casefold()))
            changed = before - after
            if any(word + "e" in after or (word.endswith("e") and word[:-1] in after) for word in changed):
                found.add("adjective_ending")
    if any(form["feature"] == "adjective_ending" and form["correct"] is False
           for word in grade["words"] for form in word["forms"]):
        found.add("adjective_ending")
    return found


def plan(mistakes: list[dict], seen: dict[str, float], source_id: int | None = None) -> list[tuple[str, Gap]]:
    """Prioritize repeated topics across distinct questions, e.g. retry the open correction first."""

    focus = set()
    diagnoses = set()
    counts = Counter()
    for row in mistakes:
        for topic in sorted(topics(row["grade"])):
            if row["id"] == source_id:
                focus.add(topic)
            key = row["question_id"], topic
            if key not in diagnoses:
                diagnoses.add(key)
                counts[topic] += 1
    ordered = sorted(counts, key=lambda topic: (topic not in focus, -counts[topic]))
    if not ordered:
        return []
    gaps = {topic: iter(sorted(_GAPS[topic], key=lambda gap: seen.get(gap.text, 0))) for topic in ordered}
    sequence = (ordered * 3)[:3]
    return [(topic, next(gaps[topic])) for topic in sequence]


def instruction(topic: str) -> str:
    """Give the objective with the topic name, e.g. ask for the inflected adjective."""

    return f"{i18n.tr(_LABELS[topic])} · {i18n.tr(_INSTRUCTIONS[topic])}"


def check(gap: Gap, text: str) -> bool:
    """Grade the exact form locally, e.g. 'Grote' fills the same gap as 'grote'."""

    return practice.recall_key(text) == practice.recall_key(gap.answer)
