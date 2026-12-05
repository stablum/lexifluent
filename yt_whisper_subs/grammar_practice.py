"""Plan Dutch grammar rounds from the syllabus, due reviews and translation evidence."""

import re
from collections import Counter
from typing import NamedTuple

import pydantic as pd

from yt_whisper_subs import i18n
from yt_whisper_subs import practice


class Gap(NamedTuple):
    """Keep the prompt and answer together, e.g. 'Ik wacht ____ de bus.' takes 'op'."""

    text: str
    answer: str
    explanation: str
    pattern: str = ""


class Options(practice.Content):
    """Choose a mixed or focused round, for example eight gaps on adjective endings."""

    topic: str = ""
    count: int = pd.Field(default=8, ge=1, le=20)
    include_early: bool = False

    @pd.field_validator("topic")
    @classmethod
    def _known_topic(cls, topic: str) -> str:
        """Validate saved preferences against the topics actually available."""

        if topic and topic not in LABELS:
            raise ValueError(f"Unknown grammar topic: {topic}")
        return topic


class Target(NamedTuple):
    """Focus a topic and, when supported, the exact expression that was missed."""

    topic: str
    pattern: str = ""


LABELS = {
    "article": i18n.mark("Definite articles"),
    "adjective_ending": i18n.mark("Adjective endings"),
    "preposition": i18n.mark("Fixed prepositions"),
}
GAPS = {
    "article": (
        Gap("Ik zet de kopjes op ____ tafel.", "de", "Tafel is een de-woord. Je zegt de tafel."),
        Gap("We blijven vandaag in ____ huis.", "het", "Huis is een het-woord. Je zegt het huis."),
        Gap("Hang je jas maar aan ____ kapstok.", "de", "Kapstok is een de-woord. Je zegt de kapstok."),
        Gap("Ze gaf me ____ sleuteltje terug.", "het", "Een verkleinwoord krijgt het in het enkelvoud."),
        Gap("Ik heb ____ ramen dichtgedaan.", "de", "Een meervoud krijgt de, ook al zeg je in het enkelvoud het raam."),
        Gap("Kun je ____ raam even opendoen?", "het", "Raam is een het-woord. Je zegt het raam."),
        Gap("Ik ben mijn boek vergeten in ____ trein.", "de", "Trein is een de-woord. Je zegt de trein."),
        Gap("Ze maakten een foto van ____ station.", "het", "Station is een het-woord. Je zegt het station."),
        Gap("Wil je ____ brief op tafel leggen?", "de", "Brief is een de-woord. Je zegt de brief."),
        Gap("Waar staat ____ koffiezetapparaat?", "het", "Bij dit samenstellingswoord bepaalt apparaat het lidwoord: het apparaat."),
    ),
    "adjective_ending": (
        Gap("We huren een ____ (groot) huis.", "groot", "Na een krijgt een bijvoeglijk naamwoord bij een enkelvoudig het-woord meestal geen -e."),
        Gap("Het ____ (groot) huis staat leeg.", "grote", "Na het krijgt het bijvoeglijk naamwoord voor het zelfstandig naamwoord meestal -e."),
        Gap("Ze heeft een ____ (nieuw) fiets.", "nieuwe", "Ook na een krijgt het bijvoeglijk naamwoord bij een de-woord meestal -e."),
        Gap("Dat is een ____ (mooi) verhaal.", "mooi", "Verhaal is een het-woord. Na een blijft mooi hier zonder -e."),
        Gap("Ik lees de ____ (nieuw) berichten.", "nieuwe", "Bij een meervoud krijgt het bijvoeglijk naamwoord voor het zelfstandig naamwoord meestal -e."),
        Gap("Ik kocht een ____ (klein) cadeautje.", "klein", "Cadeautje is een het-woord. Na een blijft klein hier zonder -e."),
        Gap("Ze bestelde een ____ (warm) soep.", "warme", "Soep is een de-woord. Ook na een krijgt warm hier -e."),
        Gap("Hij is op zoek naar een ____ (rustig) plekje.", "rustig", "Plekje is een het-woord. Na een blijft rustig hier zonder -e."),
        Gap("Wie heeft het ____ (rood) schrift gezien?", "rode", "Na het krijgt rood hier -e. De spelling verandert van rood naar rode."),
        Gap("Er staan twee ____ (leeg) glazen op tafel.", "lege", "Voor een meervoud krijgt leeg hier -e. De spelling verandert van leeg naar lege."),
    ),
    "preposition": (
        Gap("Ik wacht ____ de bus die zo komt.", "op", "Je wacht op iemand of iets dat nog moet komen.", "wachten op"),
        Gap("We wachten ____ de monteur die om drie uur komt.", "op", "Gebruik wachten op voor degene die nog moet komen.", "wachten op"),
        Gap("Ze wacht ____ een antwoord van haar huisarts.", "op", "Je wacht op een antwoord dat je nog niet hebt gekregen.", "wachten op"),
        Gap("Ze nam deel ____ de wedstrijd.", "aan", "De vaste combinatie is deelnemen aan iets.", "deelnemen aan"),
        Gap("Volgend jaar neemt hij deel ____ de marathon.", "aan", "Het werkwoord deelnemen hoort bij het voorzetsel aan.", "deelnemen aan"),
        Gap("Ik ben benieuwd ____ je antwoord.", "naar", "Als je iets graag wilt weten, ben je benieuwd naar het antwoord.", "benieuwd naar"),
        Gap("We zijn benieuwd ____ de uitslag.", "naar", "Bij benieuwd gebruik je naar voor wat je graag wilt weten.", "benieuwd naar"),
        Gap("Deze tas bestaat ____ gerecycled plastic.", "uit", "Gebruik bestaan uit om te zeggen waar iets van gemaakt is.", "bestaan uit"),
        Gap("Het team bestaat ____ zes spelers.", "uit", "De vaste combinatie bestaan uit geeft de onderdelen of leden aan.", "bestaan uit"),
        Gap("Hij twijfelt ____ de juistheid van dat bericht.", "aan", "Als je niet zeker weet of iets klopt, twijfel je aan de juistheid ervan.", "twijfelen aan"),
        Gap("We houden rekening ____ de drukte onderweg.", "met", "De vaste combinatie is rekening houden met iets.", "rekening houden met"),
    ),
}
_INSTRUCTIONS = {
    "article": i18n.mark("Fill in the definite article."),
    "adjective_ending": i18n.mark("Type the correct form of the adjective in parentheses."),
    "preposition": i18n.mark("Complete the fixed expression with a preposition."),
}
_WORDS = re.compile(r"[^\W\d_]+")
_EXPRESSIONS = {
    "wachten op": r"\b(?:wacht(?:en|te|ten|end)?|gewacht)\b",
    "deelnemen aan": r"\b(?:deel(?:nemen|neemt?|genomen|nam(?:en)?)|(?:neemt?|nemen|nam(?:en)?)\b.{0,30}\bdeel)\b",
    "benieuwd naar": r"\bbenieuwd\b",
    "bestaan uit": r"\b(?:bestaat|bestaan|bestond(?:en)?)\b",
    "twijfelen aan": r"\b(?:twijfel(?:t|en|de|den)?|getwijfeld)\b",
    "rekening houden met": (r"\b(?:houdt?|houden|hield(?:en)?|gehouden)\b.{0,35}\brekening\b"
                            r"|\brekening\b.{0,35}\b(?:houdt?|houden|hield(?:en)?|gehouden)\b"),
}


def targets(grade: dict) -> set[Target]:
    """Use concrete diagnostics, e.g. de/het or a failed adjective-ending assessment."""

    found = set()
    for error in grade["errors"]:
        kind = error["kind"]
        if kind == "preposition":
            correction = set(_WORDS.findall(error["correction"].casefold()))
            evidence = error["evidence"] + " " + error["correction"]
            matching = [pattern for pattern, stem in _EXPRESSIONS.items()
                        if pattern.split()[-1] in correction and re.search(stem, evidence, re.IGNORECASE)]
            if not matching:
                matching = [pattern for pattern, stem in _EXPRESSIONS.items()
                            if pattern.split()[-1] in correction and re.search(stem, grade["corrected"], re.IGNORECASE)]
            found.add(Target(kind, matching[0] if len(matching) == 1 else ""))
        elif kind == "article" and {"de", "het"}.intersection(_WORDS.findall(error["correction"].casefold())):
            found.add(Target(kind))
        elif kind == "agreement":
            before = set(_WORDS.findall(error["evidence"].casefold()))
            after = set(_WORDS.findall(error["correction"].casefold()))
            changed = before - after
            if any(word + "e" in after or (word.endswith("e") and word[:-1] in after) for word in changed):
                found.add(Target("adjective_ending"))
    if any(form["feature"] == "adjective_ending" and form["correct"] is False
           for word in grade["words"] for form in word["forms"]):
        found.add(Target("adjective_ending"))
    return found


def plan(rows: list[dict], opts: Options, mistakes: list[dict], *, now: float, focus: Target | None) -> list[int]:
    """Select due and fresh gaps, prioritizing patterns missed across distinct translations."""

    diagnoses = {(row["question_id"], target) for row in mistakes for target in targets(row["grade"])}
    topic_counts = Counter(topic for _, topic in {(ident, target.topic) for ident, target in diagnoses})
    pattern_counts = Counter(target for _, target in diagnoses if target.pattern)
    picked_topics = Counter()
    picked_patterns = Counter()

    def priority(row: dict) -> tuple:
        """Favor the selected expression, due reviews, and fresh examples within weak topics."""

        target = Target(row["topic"], row["pattern"])
        due = row["due_at"]
        focused = focus and focus.pattern and not picked_patterns[focus.pattern]
        review_group = 1 if due is None else 0 if due <= now else 2
        return (bool(focused and target != focus), row["reserved"], review_group, picked_topics[target.topic],
                picked_patterns[target.pattern] if target.pattern else 0, -pattern_counts[target],
                -topic_counts[target.topic], row["last_seen"], row["id"])

    eligible = [row for row in rows if
                (not opts.topic or row["topic"] == opts.topic)
                and (row["due_at"] is None or row["due_at"] <= now or opts.include_early
                     or (focus and focus.pattern and focus == Target(row["topic"], row["pattern"])))]
    selected = []
    while eligible and len(selected) < opts.count:
        row = min(eligible, key=priority)
        eligible.remove(row)
        selected.append(row["id"])
        picked_topics[row["topic"]] += 1
        picked_patterns[row["pattern"]] += 1
    return selected


def label(topic: str) -> str:
    """Localize the topic used by both the round and its progress table."""

    return i18n.tr(LABELS[topic])


def instruction(topic: str) -> str:
    """Give the objective with the topic name, e.g. ask for the inflected adjective."""

    return i18n.tr(_INSTRUCTIONS[topic])
