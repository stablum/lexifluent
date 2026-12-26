"""Define grounded passage exercises and criterion-based feedback.

Example: reading and listening share an audited story but keep independent attempts and progress.
"""

from collections import Counter
import enum
import json
import re
from typing import Literal

import pydantic as pd

from lexifluent import i18n
from lexifluent import practice
from lexifluent import verb_practice
from lexifluent import vocabulary_learning as learning


EXACT_MATCH = 'approved_exact_match'

# The author receives a numbered sentence map. Learners see paragraphs or hear continuous speech.
_SOURCE_LABEL = re.compile(r"\b(?:sentence|zin|satz|frase|phrase|oración)\s*#?\s*\d+\b", re.I)


def _fact_key(answer: str) -> tuple[str, ...]:
    """Match restated long answers on shared evidence, e.g. a German reason with the verb moved last."""
    words = verb_practice.normalized(answer).split()
    if len(words) >= 6 and words[0] in {"weil", "omdat", "because", "perché", "porque"}:
        words = words[1:]
    # Keep short answers order-sensitive, e.g. who helped whom.
    return tuple(sorted(words) if len(words) >= 5 else words)


class Direction(str, enum.Enum):
    """Name the two input modalities; e.g. listening never requires translating into English."""

    READ = "read"
    LISTEN = "listen"

    @property
    def label(self) -> str:
        """Name the modality in the UI language; e.g. Dutch uses Leesbegrip beside Luisterbegrip."""

        return i18n.tr('Reading comprehension') if self == self.READ else i18n.tr('Listening comprehension')


class Level(enum.StrEnum):
    """Share the available CEFR levels across saved options and the UI; e.g. A1 is the first choice."""

    A1 = 'A1'
    A2 = 'A2'
    B1 = 'B1'
    B2 = 'B2'
    C1 = 'C1'

    @property
    def beginner(self) -> bool:
        """Identify the levels where unsuitable vocabulary can prevent a viable passage, e.g. A1."""

        return self in (self.A1, self.A2)

    @property
    def min_paragraph_words(self) -> int:
        """Allow very short A1 paragraphs; e.g. two short sentences can form a paragraph."""

        return 10 if self == self.A1 else 20


GENRES = {"mixed": i18n.mark('Mixed'), "story": i18n.mark('Story'), "article": i18n.mark('Fictional news article'), "essay": i18n.mark('Reflective essay')}
SKILLS = {"detail": i18n.mark('Details'), "inference": i18n.mark('Inferences'), "cause": i18n.mark('Cause and effect'),
          "argument": i18n.mark('Arguments'), "tone": i18n.mark('Tone and intent'), "reference": i18n.mark('Connections and references')}


class Options(pd.BaseModel):
    """Configure content independently from narration, e.g. two choice questions and one open response."""

    direction: Direction = Direction.READ
    genre: Literal["mixed", "story", "article", "essay"] = "mixed"
    level: Level = Level.B2
    paragraphs: int = pd.Field(default=5, ge=2, le=10)
    mc: int = pd.Field(default=2, ge=0, le=20)
    open: int = pd.Field(default=1, ge=0, le=15)
    words: int = pd.Field(default=8, ge=0, le=20)
    include_early: bool = False

    @pd.model_validator(mode="after")
    def questions_required(self):
        """Require a bounded real round; e.g. zero open questions is valid when multiple-choice questions remain."""

        if not 1 <= self.mc + self.open <= 30:
            raise ValueError(i18n.tr('Choose a total of 1–30 questions.'))
        return self

    @property
    def count(self) -> int:
        """Count questions across both formats, e.g. 2 + 1 gives three questions per passage."""

        return self.mc + self.open

    def content_key(self, *, include_counts: bool = True) -> str:
        """Reuse unused content across narration changes; e.g. changing a speaker spends no passage-generation tokens."""

        exclude = {"direction", "include_early"}
        if not include_counts:
            exclude.update(("mc", "open"))
        data = self.model_dump(mode="json", exclude=exclude)
        return json.dumps(data, sort_keys=True)


class Evidence(practice.Content):
    """Anchor a conclusion to exact source text; e.g. a distractor cannot be justified with outside knowledge."""

    paragraph: int = pd.Field(ge=1, le=10)
    quote: str = pd.Field(min_length=3, max_length=1200)


class Target(practice.Content):
    """Identify real inflected vocabulary evidence; e.g. veilig may appear as veiligere in the passage."""

    word_id: int
    forms: list[str] = pd.Field(min_length=1, max_length=6)

    def appears_in(self, text: str) -> bool:
        """Require complete surface evidence, e.g. Buch in a passage or answer cannot match Buchhandlung."""
        return all(form.strip() and re.search(r"(?<!\w)" + re.escape(form) + r"(?!\w)", text, re.I)
                   for form in self.forms)


class Choice(practice.Content):
    """Retain a specific distractor rationale for later feedback; e.g. almost true still needs a concrete contradiction."""

    text: str = pd.Field(min_length=2, max_length=600)
    explanation: str = pd.Field(min_length=3, max_length=1000)


class Criterion(practice.Content):
    """Define fixed content credit before seeing the learner's answer; e.g. naming a cause and consequence gives two criteria."""

    key: str = pd.Field(min_length=1, max_length=50)
    text: str = pd.Field(min_length=3, max_length=600)


class Topic(practice.Content):
    """Keep the skill independent of prompt construction, e.g. an inference with two requested facts."""

    skill: Literal["detail", "inference", "cause", "argument", "tone", "reference"]


class Stem(Topic):
    """Share the visible prompt, e.g. a choice question or a complete stored open question."""

    prompt: str = pd.Field(min_length=8, max_length=1200)


class Question(Stem):
    """Keep answer keys private until feedback; e.g. an inference question has exactly one defensible choice."""

    key: int = pd.Field(ge=1, le=30)
    kind: Literal["mc", "open"]
    evidence: list[Evidence] = pd.Field(min_length=1, max_length=4)
    choices: list[Choice] = pd.Field(max_length=4)
    correct_idx: int | None
    answer: str = pd.Field(min_length=2, max_length=1800)
    rubric: list[Criterion] = pd.Field(max_length=5)
    word_ids: list[int] = pd.Field(max_length=8)

    def points(self) -> list[dict]:
        """Pair each credit with its own question, e.g. "Whom did he need?" and "Why?" in one prompt."""

        asks = [part.strip() for part in re.findall(r"[^?]+\?", self.prompt)]
        if len(asks) != len(self.rubric):
            asks = [self.prompt] * len(self.rubric)
        return [dict(key=item.key, question=ask, sample_answer=item.text) for ask, item in zip(asks, self.rubric, strict=True)]


class Text(practice.Content):
    """Share the source between authoring and review, e.g. a short story with optional word tags."""

    title: str = pd.Field(min_length=3, max_length=180)
    genre: Literal["story", "article", "essay"]
    paragraphs: list[str] = pd.Field(min_length=2, max_length=10)
    targets: list[Target] = pd.Field(max_length=20)

    def sources(self) -> dict[int, Evidence]:
        """Index verbatim passages for citations, e.g. sentence 7 in paragraph 2."""
        lines = {}
        for idx, paragraph in enumerate(self.paragraphs, 1):
            for sentence in re.split(r'(?<=[.!?。！？])\s+', paragraph.strip()):
                if 3 <= len(sentence) <= 1200:
                    lines[len(lines) + 1] = Evidence(paragraph=idx, quote=sentence)
        if not lines:
            raise DraftRejected("The passage has no usable supporting sentences.")
        return lines

    def check_text(self, opts: Options) -> None:
        """Reject an unusable text before spending quota on questions, e.g. a very short B2 article."""
        if len(self.paragraphs) != opts.paragraphs or any(len(p.split()) < opts.level.min_paragraph_words for p in self.paragraphs):
            raise DraftRejected("The passage has the wrong paragraph count or length.")
        if opts.genre != "mixed" and self.genre != opts.genre:
            raise DraftRejected("The passage genre does not match the request.")

    def grounded(self, candidates: set[int], limit: int) -> list[Target]:
        """Drop unsupported optional tags before review, e.g. a lemma absent from the inflected text."""

        text = "\n\n".join(self.paragraphs)
        found = {}
        for target in self.targets:
            if target.word_id not in candidates or len(found) >= limit:
                continue
            if target.appears_in(text):
                found.setdefault(target.word_id, target)
        return list(found.values())


class Writing(Text):
    """Keep unfinished drafts separate from playable passages, e.g. three of eight questions after a timeout."""

    kinds: list[Literal["mc", "open"]] = pd.Field(min_length=1, max_length=30)
    questions: list[Question] = pd.Field(default_factory=list)


class Passage(Text):
    """Store a complete auditable exercise before media preparation; e.g. failed speech synthesis never discards paid text."""

    questions: list[Question] = pd.Field(min_length=1, max_length=30)

    def check(self, opts: Options, candidate_ids: set[int]) -> None:
        """Check the requested shape and collect question defects for focused repair, e.g. a wrong quote."""

        self.check_text(opts)
        if sum(q.kind == "mc" for q in self.questions) != opts.mc or sum(q.kind == "open" for q in self.questions) != opts.open:
            raise DraftRejected("The multiple-choice or open question count does not match the request.")
        target_ids = {t.word_id for t in self.targets}
        if len(target_ids) > opts.words:
            raise DraftRejected(f"The passage uses more than {opts.words} selected words.")
        if target_ids - candidate_ids or len(self.targets) != len(target_ids):
            raise DraftRejected("The passage refers to unknown or duplicate vocabulary targets.")
        if self.grounded(candidate_ids, opts.words) != self.targets:
            raise DraftRejected("A reported word form is missing from the passage.")
        if {q.key for q in self.questions} != set(range(1, opts.count + 1)):
            raise DraftRejected("Question numbers are missing or duplicated.")
        issues = []
        prompts, facts = set(), set()
        for q in self.questions:
            issue = self._question_issue(q, target_ids)
            if not issue:
                # Different wording can still ask for the same fact, e.g. what was on the kitchen table.
                prompt = verb_practice.normalized(q.prompt)
                # One sample answer for two points misses at least one of their questions, e.g. "whom" and "which problem".
                answers = [q.answer, *(c.text for c in q.rubric)] if q.kind == "open" else [q.choices[q.correct_idx].text]
                keys = set(map(_fact_key, answers))
                support = {(key, item.paragraph, item.quote) for key in keys for item in q.evidence}
                if prompt in prompts or facts.intersection(support):
                    issue = "This repeats an earlier question. Ask about a different fact with different evidence."
                else:
                    prompts.add(prompt)
                    facts.update(support)
            if issue:
                issues.append(QuestionIssue(key=q.key, explanation=issue))
        if issues:
            raise DraftRejected.from_issues(tuple(issues))

    def _question_issue(self, q: Question, target_ids: set[int]) -> str | None:
        """Identify a local violation, e.g. repeated options cannot pass independent review."""

        texts = [q.prompt, q.answer, *(choice.text for choice in q.choices)]
        for text in texts:
            for label in _SOURCE_LABEL.finditer(text):
                if not any(label[0].casefold() in p.casefold() for p in self.paragraphs):
                    return "Remove private sentence numbers. Ask about the event or quote the relevant words instead."
        if len(q.word_ids) != len(set(q.word_ids)) or set(q.word_ids) - target_ids:
            return "The question refers to unknown or duplicate vocabulary targets."
        for item in q.evidence:
            if item.paragraph > len(self.paragraphs) or item.quote not in self.paragraphs[item.paragraph - 1]:
                return "An evidence quote is missing from its stated paragraph."
        if q.kind == "mc":
            if len(q.choices) != 4 or q.correct_idx not in range(4) or q.rubric:
                return "A multiple-choice question needs four choices and one correct answer."
            if len({c.text.casefold().strip() for c in q.choices}) != 4:
                return "Answer choices are duplicated."
            # A verbatim sentence among three short answers can expose the key without testing comprehension.
            lengths = [len(choice.text.split()) for choice in q.choices]
            others = [size for idx, size in enumerate(lengths) if idx != q.correct_idx]
            if lengths[q.correct_idx] > max(6, 2 * max(others)):
                return "The supported option stands out by length. Give four concise answers of comparable length."
        elif q.choices or q.correct_idx is not None or not 1 <= len(q.rubric) <= 5:
            return "An open question needs fixed scoring criteria."
        if any(len(set(parts)) != len(q.rubric) for parts in ([c.key for c in q.rubric], [_fact_key(c.text) for c in q.rubric])):
            return "Scoring criteria are duplicated."
        return None


class QuestionIssue(practice.Content):
    """Pin a repair note to one question, e.g. its evidence is absent from paragraph two."""

    key: int
    explanation: str


class Decision(practice.Content):
    """Keep the review independent of numbering, e.g. the response slot identifies question five."""

    explanation: str
    valid: bool
    answer_idx: int | None
    unsupported_word_ids: list[int]
    unasked_criteria: list[str]


class SampleCheck(practice.Content):
    """Let the reviewer answer before judging the sample, e.g. "the boy with the key" exposes one about the locked door."""

    own_answer: str
    sample: Literal["fits", "misses"]

    def fault(self, point: dict, *, valid: bool) -> str:
        """Tell the writer what the passage really answers, or nothing if the sample fits."""

        # Weak reviewers sometimes refuse a sample of a valid question while giving much the same answer themselves.
        sample, own = (set(verb_practice.normalized(text).split()) for text in (point["sample_answer"], self.own_answer))
        if self.sample == "fits" or valid and 2 * len(sample & own) >= len(sample):
            return ""
        return f'"{point["sample_answer"]}" does not answer "{point["question"]}". The passage says: {self.own_answer}'


class AuditQuestion(Decision, QuestionIssue):
    """Bind the blind answer and rubric check to the stored question, e.g. for focused repair."""

    missed: list[str] = []  # Sample answers that do not answer their own question.


class DraftRejected(ValueError):
    """Carry quality feedback and its repairable parts, e.g. a typo and two questions that give each other away."""

    def __init__(self, message: str, questions: tuple[QuestionIssue, ...] = (), passage_issue: str = "") -> None:
        """Keep the reviewer notes available for a focused repair, e.g. of the text and question four together."""

        super().__init__(message)
        self.questions, self.passage_issue = questions, passage_issue

    @classmethod
    def from_issues(cls, questions: tuple[QuestionIssue, ...], passage_issue: str = "") -> DraftRejected:
        """Keep question numbers in the diagnostic, e.g. a later audit can identify a repeat defect."""

        notes = [f"Question {q.key}: {q.explanation}" for q in questions]
        return cls("\n".join(filter(None, (passage_issue, *notes))), questions, passage_issue)


class AuditIncomplete(ValueError):
    """Keep the draft when the reviewer omitted or invented a verdict, e.g. a duplicate question number."""


class Audit(practice.Content):
    """Approve every question explicitly; e.g. omitted verdicts are never treated as approval."""

    passage_issue: str
    questions: list[AuditQuestion]

    def check(self, passage: Passage) -> dict[int, set[int]]:
        """Require independent content approval and return only confirmed bad vocabulary tags for removal."""

        expected = {q.key: q for q in passage.questions}
        verdicts = {q.key: q for q in self.questions}
        if verdicts.keys() != expected.keys() or len(verdicts) != len(self.questions):
            raise AuditIncomplete("The reviewer omitted or duplicated question decisions.")
        unsupported = {key: set(q.unsupported_word_ids) for key, q in verdicts.items()}
        if any(ids.difference(expected[key].word_ids) for key, ids in unsupported.items()):
            raise AuditIncomplete("The reviewer referred to unknown vocabulary targets.")
        rejected, text_issue = [], self.passage_issue.strip()
        for q in self.questions:
            question = expected[q.key]
            unknown = set(q.unasked_criteria) - {criterion.key for criterion in question.rubric}
            if unknown and not text_issue:
                raise AuditIncomplete("The reviewer referred to unknown rubric criteria.")
            # A stray key must not hide a fault of the text, whose repair leads to a new review anyway.
            notes = q.missed.copy()
            if q.unasked_criteria and not unknown:
                keys = ", ".join(q.unasked_criteria)
                notes.append(f"Only score distinct requested facts covered by the sample answers. Revise {keys}.")
            if notes:
                rejected.append(QuestionIssue(key=q.key, explanation=" ".join([*notes, q.explanation])))
            elif not q.valid or q.answer_idx != question.correct_idx:
                rejected.append(q)
        if rejected or text_issue:
            raise DraftRejected.from_issues(tuple(rejected), text_issue)
        return unsupported


class QuestionRepairs(practice.Content):
    """Replace only flagged questions, e.g. keep other independently supported answers verbatim."""

    questions: list[Question]

    def apply(self, passage: Passage, rejected: tuple[QuestionIssue, ...]) -> Passage:
        """Keep each question's number and kind so a repair cannot silently shrink the round."""

        replacements = {q.key: q for q in self.questions}
        wanted = {q.key for q in rejected}
        if replacements.keys() != wanted or len(self.questions) != len(wanted):
            raise ValueError("The repair omitted rejected questions or added unrelated ones.")
        questions = [replacements.get(q.key, q) for q in passage.questions]
        if any(old.kind != new.kind for old, new in zip(passage.questions, questions, strict=True)):
            raise ValueError("The repair changed the requested question types.")
        return passage.model_copy(update={'questions': questions})


class TextEdit(practice.Content):
    """Replace one exact fragment, e.g. erkllangen with erklangen."""

    wrong: str = pd.Field(min_length=1, max_length=300)
    right: str = pd.Field(min_length=1, max_length=300)

    def fits(self, passage: Text) -> bool:
        """Require one unmistakable place, e.g. skip a word that occurs twice."""

        return len(self._pattern().findall("\n".join((passage.title, *passage.paragraphs)))) == 1

    def fix(self, text: str) -> str:
        """Replace whole words only, e.g. Buch inside Buchhandlung stays."""

        return self._pattern().sub(lambda _: self.right, text)

    def _pattern(self) -> re.Pattern:
        """Match the fragment literally, e.g. a question mark is no wildcard."""

        return re.compile(r"(?<!\w)" + re.escape(self.wrong) + r"(?!\w)")


class TextRepair(practice.Content):
    """Sort a remark on a fixed story into edits and question faults, e.g. a typo and an unclear question four."""

    edits: list[TextEdit] = pd.Field(max_length=12)
    questions: list[QuestionIssue] = pd.Field(max_length=30)
    rewrite: bool  # Only a story that small edits cannot save, e.g. far above the requested level.

    def apply(self, passage: Passage) -> tuple[Passage, tuple[QuestionIssue, ...]]:
        """Carry edits into the supporting quotes and pass on question faults, e.g. a false alarm changes nothing."""

        fixed = passage.model_copy(deep=True)
        for edit in self.edits:
            if not edit.fits(fixed):
                continue
            fixed.title = edit.fix(fixed.title)
            fixed.paragraphs = [edit.fix(text) for text in fixed.paragraphs]
            for item in (item for q in fixed.questions for item in q.evidence):
                item.quote = edit.fix(item.quote)
        keys = {q.key for q in passage.questions}
        misfiled = tuple(item for item in self.questions if item.key in keys)
        if self.rewrite and not misfiled and fixed == passage:
            raise DraftRejected("The passage needs more than small corrections.")
        # A corrected word may no longer match its optional vocabulary tag.
        fixed.targets = fixed.grounded({t.word_id for t in fixed.targets}, len(fixed.targets))
        ids = {t.word_id for t in fixed.targets}
        for q in fixed.questions:
            q.word_ids = [wid for wid in q.word_ids if wid in ids]
        return fixed, misfiled


class CriterionResult(practice.Content):
    """Award one predefined content point; e.g. good paraphrases receive credit without requiring the model answer verbatim."""

    key: str
    met: bool
    explanation: str


class WordResult(practice.Content):
    """Separate lexical evidence from general comprehension; e.g. an unrelated inference error does not fail every passage word."""

    word_id: int
    correct: bool | None
    explanation: str


class Error(practice.Content):
    """Locate a correction for hover feedback, e.g. highlight a wrong word in the submitted text."""

    kind: Literal['meaning', 'grammar', 'spelling', 'word_order', 'omission', 'extra', 'other']
    evidence: str
    correction: str
    explanation: str

    def shows_language_error(self) -> bool:
        """Separate writing evidence from a factual change, e.g. replacing Koffer with Buch is not a reorder."""
        before = verb_practice.normalized(self.evidence).split()
        after = verb_practice.normalized(self.correction).split()
        if not before or not after or before == after:
            return False
        if self.kind == 'word_order':
            # A reorder may also adjust a word, e.g. "weil er kann öffnen" to "weil er öffnen konnte".
            shared = (Counter(before) & Counter(after)).total()
            return 2 * shared > max(len(before), len(after))
        return self.kind in {'grammar', 'spelling'}


class Grade(practice.Content):
    """Grade writing and understanding separately, e.g. a correct idea retains credit despite an article error."""

    confident: bool
    criteria: list[CriterionResult]
    language_correct: bool
    corrected: str
    reference_translation: str
    explanation: str
    words: list[WordResult]
    errors: list[Error]
    vocabulary: list[learning.Correction]

    @classmethod
    def for_question(cls, question: Question) -> type[Grade]:
        """Constrain the provider to this rubric and its word tags, e.g. no invented vocabulary grades."""
        keys = tuple(item.key for item in question.rubric)
        ids = tuple(question.word_ids)
        criterion = pd.create_model('CriterionResult', __base__=CriterionResult, key=(Literal[keys], ...))
        word = WordResult
        if ids:
            word = pd.create_model('WordResult', __base__=word, word_id=(Literal[ids], ...))
        criteria = pd.Field(min_length=len(keys), max_length=len(keys))
        words = pd.Field(min_length=len(ids), max_length=len(ids))
        return pd.create_model('Grade', __base__=cls, criteria=(list[criterion], criteria), words=(list[word], words))

    def check(self, answer: str, question: Question) -> None:
        """Ground all grading in the frozen rubric and actual answer; e.g. uncertain grading never advances shared review state."""

        if not self.confident or not self.corrected.strip():
            raise ValueError("The assessment is uncertain. Your answer is saved.")
        if {c.key for c in self.criteria} != {c.key for c in question.rubric} or len(self.criteria) != len(question.rubric):
            raise ValueError("The reviewer did not assess every criterion separately.")
        if {w.word_id for w in self.words} != set(question.word_ids) or len(self.words) != len(question.word_ids):
            raise ValueError("The review did not assess every selected word.")
        if any(e.evidence and e.evidence.casefold() not in answer.casefold() for e in self.errors):
            raise ValueError('A marked error is missing from the submitted answer.')
        learning.Corrections(vocabulary=self.vocabulary).check(self.learning_document(answer))

    def ground_feedback(self, document: dict) -> None:
        """Resolve inconsistent annotations locally, e.g. Buuch can earn full content credit with a spelling error."""
        answer = document['learner_answer']
        self.errors = [e for e in self.errors if e.evidence or e.correction or e.explanation]
        # The learner sees this verdict right above the listed errors, so they must agree.
        if any(error.shows_language_error() for error in self.errors):
            self.language_correct = False
        targets = map(Target.model_validate, document.get('targets', ()))
        used = {target.word_id for target in targets if target.appears_in(answer)}
        for word in self.words:
            if word.correct is False and word.word_id not in used:
                word.correct = None
        if self.vocabulary:
            proposals = learning.Corrections(vocabulary=self.vocabulary)
            self.vocabulary = proposals.check(self.learning_document(answer), skip_invalid=True)

    @property
    def score(self) -> float:
        """Compute partial comprehension locally from fixed criteria; e.g. two of three points is 67%, independent from grammar."""

        return sum(c.met for c in self.criteria) / len(self.criteria) if self.criteria else 1.0

    def learning_document(self, answer: str) -> dict:
        """Adapt Dutch feedback to the shared bilingual vocabulary contract; e.g. zekerder can teach zeker and veilig without showing English in the exercise."""

        return dict(origin="comprehension", direction="to_learning", answer=answer, correct=self.score == 1 and self.language_correct,
                    learning_text=self.corrected, reference_text=self.reference_translation, errors=[e.model_dump() for e in self.errors], explanation=self.explanation)
