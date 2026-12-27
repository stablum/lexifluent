"""Plan grammar rounds from each language's topics, due reviews and translation evidence.

Example: Dutch starts from the built-in gaps below, German asks the AI provider to write gaps on its cases.
"""

import re
from collections import Counter
from typing import NamedTuple

import pydantic as pd

from lexifluent import i18n
from lexifluent import language_pairs
from lexifluent import practice


class Gap(NamedTuple):
    """Keep the prompt and answer together, e.g. 'Ik wacht ____ de bus.' takes 'op'."""

    text: str
    answer: str
    explanation: str
    pattern: str = ""
    translation: str = ""


class Topic(NamedTuple):
    """Say what to practise, where it exists and what a writer must supply, e.g. case forms need the dictionary form."""

    label: str
    instruction: str
    langs: frozenset[str] = frozenset()  # Languages whose gaps are written by AI.
    brief: str = ""
    clue: bool = False


class Options(practice.Content):
    """Choose a mixed or focused round, for example eight gaps on adjective endings."""

    topic: str = ""
    count: int = pd.Field(default=5, ge=1, le=20)
    include_early: bool = False

    @pd.field_validator("topic")
    @classmethod
    def _known_topic(cls, topic: str) -> str:
        """Validate saved preferences against the topics actually available."""

        if topic and topic not in TOPICS:
            raise ValueError(f"Unknown grammar topic: {topic}")
        return topic


class Target(NamedTuple):
    """Focus a topic and, when supported, the exact expression that was missed."""

    topic: str
    pattern: str = ""


def _langs(codes: str) -> frozenset[str]:
    """Reject codes that cannot be learned, e.g. a typo would silently hide a topic."""

    found = frozenset(codes.split())
    if unknown := found - language_pairs.SPEECH_CODES:
        raise ValueError(f"Unknown languages: {unknown}")
    return found


# Broad typology rather than a full grammar. When in doubt a language is left out of a topic, because a missing
# topic is harmless and an invented one is not. Pronouns exist everywhere.
TOPICS = {
    "article": Topic(i18n.mark("Definite articles"), i18n.mark("Fill in the definite article.")),
    "article_choice": Topic(
        i18n.mark("Articles"), i18n.mark("Fill in the article."),
        _langs("br ca cy da de el en es fo fr gl ht haw hu it lb mi nn no oc pt ro sv yi"),
        "a definite, indefinite or partitive article. The sentence and its translation must show which one is meant."),
    "adjective_ending": Topic(
        i18n.mark("Adjective endings"), i18n.mark("Type the correct form of the adjective in parentheses."),
        _langs("ar be bg bs ca cs da de el es fo fr gl gu he hi hr is it la lb ln lt lv mk mr mt nn no oc pa pl pt ro "
               "ru sa sd sk sl sn sq sr sv sw uk ur yi"),
        "an adjective that agrees with its noun.", clue=True),
    "case": Topic(
        i18n.mark("Case forms"), i18n.mark("Type the word in parentheses in the correct case."),
        _langs("az ba be bs cs de el et eu fi fo hr hu hy is ka kk kn la lt lv ml mn pl ru sa sk sl sq sr ta te tk tr tt uk uz"),
        "a noun, pronoun or noun phrase in the case that a verb, preposition or role in the sentence requires.", clue=True),
    "verb_form": Topic(
        i18n.mark("Verb forms"), i18n.mark("Type the correct form of the verb in parentheses."),
        language_pairs.SPEECH_CODES - _langs("af bo haw ht km lo mi my nl th vi yo yue zh"),
        "a finite verb form. The sentence and its translation must fix the subject, tense and mood.", clue=True),
    "preposition": Topic(
        i18n.mark("Fixed prepositions"), i18n.mark("Complete the fixed expression with a preposition."),
        _langs("af am ar be bg br bs ca cs cy da de el en es fa fo fr gl ha haw he hr ht id is it jw km la lb lo lt lv mg mi "
               "mk ms mt nn no oc pl pt ro ru sk sl sq sr su sv sw tg th uk vi yi"),
        "a preposition that a particular verb, noun, adjective or fixed expression requires."),
    "particle": Topic(
        i18n.mark("Particles and postpositions"), i18n.mark("Fill in the missing particle or postposition."),
        _langs("as bn bo gu haw hi ht ja km ko lo mi mr my ne pa sd si th tl ur vi yo yue zh"),
        "a grammatical particle, postposition or marker, for example of topic, object, place, aspect or a question."),
    "counter": Topic(
        i18n.mark("Counters and measure words"), i18n.mark("Fill in the counter or measure word."),
        _langs("as bn ja km ko lo my th vi yue zh"),
        "the counter, classifier or measure word that belongs to a noun."),
    "pronoun": Topic(
        i18n.mark("Pronouns"), i18n.mark("Fill in the missing pronoun."),
        language_pairs.SPEECH_CODES - {"nl"},
        "an object, reflexive, possessive or relative pronoun. The sentence itself must fix person, number and politeness, "
        "so never leave open who a 'you' or 'they' of the translation is."),
}
_DUTCH = {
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
BUILT_IN = {"nl": _DUTCH}
GAP = "____"
_GAP_CLUE = re.compile(GAP + r"(?: \([^()]*\))?")
# Kinds of translation mistakes, with the topics that can practise them in order of preference.
_KINDS = {"article": ("article_choice",), "preposition": ("preposition", "particle"),
          "agreement": ("adjective_ending", "verb_form"), "verb_form": ("verb_form",)}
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


def topics(language: str) -> tuple[str, ...]:
    """List what a language offers, e.g. case forms for Polish and measure words for Chinese."""

    if gaps := BUILT_IN.get(language):
        return tuple(gaps)
    return tuple(key for key, topic in TOPICS.items() if language in topic.langs)


def _practises(kind: str, language: str) -> str | None:
    """Match a mistake to a topic of its language, e.g. a wrong Japanese preposition is really a particle."""

    offered = topics(language)
    return next((topic for topic in _KINDS.get(kind, ()) if topic in offered), None)


def targets(grade: dict, language: str) -> set[Target]:
    """Use concrete diagnostics, e.g. de/het or a failed adjective-ending assessment."""

    if language in BUILT_IN:
        found = _dutch_targets(grade)
    else:
        found = {Target(topic) for error in grade["errors"] if (topic := _practises(error["kind"], language))}
    if "adjective_ending" in topics(language) and any(
            form["feature"] == "adjective_ending" and form["correct"] is False
            for word in grade["words"] for form in word["forms"]):
        found.add(Target("adjective_ending"))
    return found


def corrections(grade: dict, language: str) -> list[dict]:
    """Show a writer what went wrong, e.g. 'für' corrected to 'auf' calls for more gaps on warten auf."""

    return [{"topic": topic, "wrong": error["evidence"], "right": error["correction"]}
            for error in grade["errors"] if (topic := _practises(error["kind"], language))]


def _dutch_targets(grade: dict) -> set[Target]:
    """Recognize the articles, endings and expressions of the built-in gaps, e.g. wachten op."""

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
    return found


def spread(pool: tuple[str, ...], count: int, *, made: Counter, missed: Counter) -> list[str]:
    """Choose topics for new gaps, e.g. repeated article mistakes earn articles up to three times their share."""

    made, chosen = made.copy(), []
    for _ in range(count):
        topic = min(pool, key=lambda key: (made[key] + 1) / (1 + min(missed[key], 2)))
        made[topic] += 1
        chosen.append(topic)
    return chosen


def plan(rows: list[dict], opts: Options, mistakes: list[dict], *, now: float, focus: Target | None) -> list[int]:
    """Select due and fresh gaps, prioritizing patterns missed across distinct translations."""

    diagnoses = {(row["question_id"], target) for row in mistakes for target in row["targets"]}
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

    return i18n.tr(TOPICS[topic].label)


def instruction(topic: str) -> str:
    """Give the objective with the topic name, e.g. ask for the inflected adjective."""

    return i18n.tr(TOPICS[topic].instruction)


def completed(prompt: str, answer: str) -> str:
    """Fill the gap and drop its clue, e.g. 'een ____ (groot) huis' becomes 'een groot huis'."""

    return _GAP_CLUE.sub(lambda _: answer, prompt)
