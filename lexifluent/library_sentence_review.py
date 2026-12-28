"""Highlight authoritative correction evidence and provide local hover explanations.

Example: hovering zekerder shows veiliger and its explanation without another language-model call.
"""

import html
import re

import pydantic as pd
from PySide6 import QtCore
from PySide6 import QtGui
from PySide6 import QtWidgets

from lexifluent import library_theme
from lexifluent import i18n
from lexifluent import library_practice_labels as labels
from lexifluent import library_problems as problems
from lexifluent import library_written_controls as written


class Mark(pd.BaseModel):
    """Keep Unicode text positions with literal teaching feedback; e.g. repeated wrong words each receive their own hover region."""

    start: int
    end: int
    correction: str
    explanation: str
    kind: str = "other"


def marks(text: str, grade: dict, direction: str) -> list[Mark]:
    """Locate saved evidence without guessing errors from a paraphrase; e.g. a valid synonym is never marked merely because it differs from the reference."""

    evidence = [(row["evidence"], row["correction"], row["explanation"], row.get("kind", "other")) for row in grade["errors"]]
    target = "learning_text" if direction == "to_learning" else "reference_text"
    evidence.extend((row["typed"], " … ".join(row[target]), row["note"], "vocabulary") for row in grade.get("vocabulary", []))
    return _locate(text, evidence)


def source_marks(row: dict) -> list[Mark]:
    """Map mistakes back to their source concepts; e.g. a wrong slimmere highlights cleverest in the English question."""

    # The source role is the language shown in the question, e.g. reference when writing the learning language.
    source, target = ("reference", "learning") if row["direction"] == "to_learning" else ("learning", "reference")
    grade, content = row["grade"], row["content"]
    words = {word["word_id"]: word for word in content["words"]}
    evidence = []
    for error in grade["errors"]:
        forms = error.get("source_forms", [])
        if not forms:
            forms = [form for word_id in error["word_ids"] if word_id in words for form in words[word_id][f"{source}_forms"]]
        evidence.extend((form, error["correction"], error["explanation"], error.get("kind", "other")) for form in forms)
    for fix in grade.get("vocabulary", []):
        evidence.extend((form, " … ".join(fix[f"{target}_text"]), fix["note"], "vocabulary") for form in fix[f"{source}_text"])
    return _locate(content[f"{source}_text"], evidence)


def _locate(text: str, evidence: list[tuple[str, str, str, str]]) -> list[Mark]:
    """Share exact whole-word evidence matching across both texts; e.g. zeker never marks the unrelated zekerdere."""

    result, seen = [], set()
    for original, correction, explanation, kind in evidence:
        if not original:
            continue
        pattern = re.escape(original)
        pattern = (r"(?<!\w)" if original[0].isalnum() else "") + pattern
        pattern += r"(?!\w)" if original[-1].isalnum() else ""
        for found in re.finditer(pattern, text, re.IGNORECASE):
            key = found.start(), found.end(), correction, explanation, kind
            if key not in seen:
                seen.add(key)
                result.append(Mark(start=found.start(), end=found.end(), correction=correction, explanation=explanation, kind=kind))
    return result


def _related_corrections(left: str, right: str) -> bool:
    """Identify a corrected word within its fuller phrase; e.g. wetsvoorstelletje and kleine wetsvoorstelletje express the same local correction."""

    tokens = [tuple(re.findall(r"\w+", text.casefold())) for text in (left, right)]
    short, long = sorted(tokens, key=len)
    return bool(short) and any(long[idx:idx + len(short)] == short for idx in range(len(long) - len(short) + 1))


def tooltip_html(matching: list[Mark]) -> str:
    """Present each correction once with focused context; e.g. a grammar explanation supersedes a duplicate dictionary note."""

    contextual = [row for row in matching if row.kind != "vocabulary"]
    rows = [row for row in matching if row.kind != "vocabulary"
            or not any(_related_corrections(row.correction, other.correction) for other in contextual)]
    groups = {}
    for row in rows:
        key = " ".join(row.correction.casefold().split())
        group = groups.setdefault(key, {"correction": row.correction, "notes": {}})
        note_key = " ".join(re.findall(r"\w+", row.explanation.casefold()))
        group["notes"].setdefault(note_key, row.explanation)
    parts = []
    title = library_theme.scaled("<tr><td><span style='font-size:18pt;font-weight:600;color:#83e5af'>", exercise=True)
    title = library_theme.themed(title)
    detail = library_theme.scaled("<br><span style='font-size:12pt'>", exercise=True)
    for group in groups.values():
        heading = html.escape(group["correction"])
        notes = "<br>".join(html.escape(note) for note in group["notes"].values() if note)
        description = detail + notes + "</span>" if notes else ""
        parts.append(title + heading + "</span>" + description + "</td></tr>")
    # QTextDocument supports table width and explicit breaks, but ignores a div's CSS max-width.
    return "<table width='440' cellspacing='0' cellpadding='0'>" + "<tr><td height='10'></td></tr>".join(parts) + "</table>"


def show_tip(matching: list[Mark], global_pos, widget) -> None:
    """Render literal teaching feedback below either text; e.g. source and answer highlights share one escaped tooltip style."""

    if not matching:
        QtWidgets.QToolTip.hideText()
        return
    QtWidgets.QToolTip.showText(global_pos + QtCore.QPoint(12, 20), tooltip_html(matching), widget)


class SourceLabel(QtWidgets.QLabel):
    """Keep the source sentence literal until feedback, then highlight its affected concepts; e.g. no translation is exposed during writing."""

    continued = QtCore.Signal()

    def __init__(self) -> None:
        """Use local hover links without opening URLs; e.g. clicking a highlighted phrase still continues the review."""

        super().__init__()
        self._plain = ""
        self._marks: list[Mark] = []
        self.setOpenExternalLinks(False)
        self.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.LinksAccessibleByMouse)
        self.linkHovered.connect(self._hover)
        self.linkActivated.connect(lambda _link: self.continued.emit())

    def setText(self, text: str) -> None:
        """Reset annotations whenever another question is displayed; e.g. literal angle brackets never become markup."""

        self._plain = text
        self._marks = []
        self.setProperty("themeHtml", None)
        self.setTextFormat(QtCore.Qt.TextFormat.PlainText)
        QtWidgets.QToolTip.hideText()
        super().setText(text)

    def annotate(self, row: dict) -> None:
        """Render nonoverlapping rich-text regions with all relevant explanations; e.g. grammar and lexical feedback can refer to the same source word."""

        self._marks = source_marks(row)
        points = sorted({0, len(self._plain), *(mark.start for mark in self._marks), *(mark.end for mark in self._marks)})
        parts = []
        for start, end in zip(points, points[1:]):
            text = html.escape(self._plain[start:end]).replace("\n", "<br>")
            matching = [str(idx) for idx, mark in enumerate(self._marks) if mark.start <= start and mark.end >= end]
            if matching:
                key = ",".join(matching)
                text = (f'<a href="error:{key}" style="color:#ffd166;background-color:#59333b;'
                        f'text-decoration:underline;font-weight:700">{text}</a>')
            parts.append(text)
        self.setTextFormat(QtCore.Qt.TextFormat.RichText)
        library_theme.rich_text(self, "".join(parts))

    def _hover(self, link: str) -> None:
        """Use the same correction popup as the answer editor; e.g. hovering cleverest teaches the expected slimste."""

        indices = link.removeprefix("error:").split(",") if link else []
        matching = [self._marks[int(idx)] for idx in indices if idx.isdigit() and int(idx) < len(self._marks)]
        show_tip(matching, QtGui.QCursor.pos(), self)


class ReviewEdit(written.SentenceEdit):
    """Render mistake spans while preserving selectable original input; e.g. highlighting never replaces the learner's stored answer."""

    def __init__(self) -> None:
        """Enable immediate pointer feedback; e.g. corrections appear just below the hovered word."""

        super().__init__()
        self._marks: list[Mark] = []
        self.viewport().setMouseTracking(True)
        self.textChanged.connect(self.clear_marks)

    def clear_marks(self) -> None:
        """Remove feedback before another question is typed; e.g. an old error cannot appear on a new draft."""

        self._marks.clear()
        self.setExtraSelections([])
        QtWidgets.QToolTip.hideText()

    def annotate(self, grade: dict, direction: str) -> None:
        """Style only audited evidence; e.g. red underlines and a warm background distinguish mistakes without relying on colour alone."""

        self.clear_marks()
        self._marks = marks(self.toPlainText(), grade, direction)
        self._paint_marks()

    def changeEvent(self, event: QtCore.QEvent) -> None:
        """Recolor visible marks, e.g. on a reviewed answer during a theme switch."""

        super().changeEvent(event)
        if event.type() == QtCore.QEvent.Type.PaletteChange and self.extraSelections():
            self._paint_marks()

    def _paint_marks(self) -> None:
        """Keep error highlighting separate from the text and its undo history."""

        text = self.toPlainText()
        selections = []
        for mark in self._marks:
            selection = QtWidgets.QTextEdit.ExtraSelection()
            cursor = QtGui.QTextCursor(self.document())
            # Qt uses UTF-16 offsets; Python spans count Unicode code points, including emoji before the error.
            start = len(text[:mark.start].encode("utf-16-le")) // 2
            end = len(text[:mark.end].encode("utf-16-le")) // 2
            cursor.setPosition(start)
            cursor.setPosition(end, QtGui.QTextCursor.MoveMode.KeepAnchor)
            selection.cursor = cursor
            selection.format.setForeground(library_theme.color("#ffd166"))
            selection.format.setBackground(library_theme.color("#59333b"))
            selection.format.setFontWeight(QtGui.QFont.Weight.Bold)
            selection.format.setUnderlineStyle(QtGui.QTextCharFormat.UnderlineStyle.SingleUnderline)
            selection.format.setUnderlineColor(library_theme.color("#ff8b9e"))
            selections.append(selection)
        self.setExtraSelections(selections)

    def refresh_hover(self) -> None:
        """Refresh a tooltip under the pointer when its gloss arrives, e.g. while hovering a misheard phrase."""

        global_pos = QtGui.QCursor.pos()
        point = self.viewport().mapFromGlobal(global_pos)
        if self.viewport().rect().contains(point):
            self._hover(point, global_pos)

    def viewportEvent(self, event) -> bool:
        """Show correction text below the pointer; e.g. overlapping grammar and vocabulary evidence can share one tooltip."""

        if event.type() == QtCore.QEvent.Type.ToolTip:
            self._hover(event.pos(), event.globalPos())
            return True
        if event.type() == QtCore.QEvent.Type.Leave:
            QtWidgets.QToolTip.hideText()
        return super().viewportEvent(event)

    def mouseMoveEvent(self, event) -> None:
        """Update hover immediately rather than waiting for the platform tooltip delay; e.g. moving between errors refreshes the explanation."""

        self._hover(event.position().toPoint(), event.globalPosition().toPoint())
        super().mouseMoveEvent(event)

    def _hover(self, point, global_pos) -> None:
        """Map the mouse to saved evidence with proper Unicode offsets; e.g. Dutch diacritics and emoji preserve hit testing."""

        offset = self.cursorForPosition(point).position()
        encoded = self.toPlainText().encode("utf-16-le")[:offset * 2]
        idx = len(encoded.decode("utf-16-le", errors="ignore"))
        matching = [row for row in self._marks if row.start <= idx < row.end]
        show_tip(matching, global_pos, self.viewport())


class _MarkerDelegate(QtWidgets.QStyledItemDelegate):
    """Draw one history marker, e.g. a coloured › beside a green 03 ✓, whose lettering blinks while its correction is unread."""

    UNSEEN = QtCore.Qt.ItemDataRole.UserRole + 1  # Marks a row whose correction has not been opened.
    POINTER = "›"
    _POINTER_COLOR = "#c4a1ff"  # Violet, because every other accent already names an outcome or queue state.
    bold = True  # Whether the current half of the blink shows the bold lettering.

    def paint(self, painter: QtGui.QPainter, option: QtWidgets.QStyleOptionViewItem, index: QtCore.QModelIndex) -> None:
        """Change only the drawing, so row sizes keep following the bold text, e.g. while the rail measures its width."""

        row = QtWidgets.QStyleOptionViewItem(option)
        self.initStyleOption(row, index)
        style, element = row.widget.style(), QtWidgets.QStyle.ControlElement.CE_ItemViewItem
        pointed = row.text.startswith(self.POINTER)
        row.text = " " + row.text[1:]
        wide = QtGui.QFont(row.font)
        if index.data(self.UNSEEN) and not self.bold:
            thin = QtGui.QFont(wide)
            thin.setBold(False)
            # Spread the narrower letters over the bold width, or the number and symbol would shift at every blink.
            gap = QtGui.QFontMetricsF(wide).horizontalAdvance(row.text) - QtGui.QFontMetricsF(thin).horizontalAdvance(row.text)
            thin.setLetterSpacing(QtGui.QFont.SpacingType.AbsoluteSpacing, gap / len(row.text))
            row.font = thin
        style.drawControl(element, row, painter, row.widget)
        if pointed:
            # The focus shade covers the text, so a second one would dull the marker.
            row.state &= ~QtWidgets.QStyle.StateFlag.State_HasFocus
            wide.setBold(True)
            row.text, row.font = self.POINTER, wide
            row.palette.setColor(QtGui.QPalette.ColorRole.Text, library_theme.color(self._POINTER_COLOR))
            style.drawControl(element, row, painter, row.widget)


class QuestionRail(QtWidgets.QListWidget):
    """Provide a narrow clickable question history; e.g. symbols distinguish queued, checking and corrected answers without a large legend."""

    chosen = QtCore.Signal(int)

    def __init__(self, *, comprehension: bool = False, name: str | None = None) -> None:
        """Keep the overview beside the question; e.g. fifty answers scroll independently of their feedback."""

        super().__init__()
        self._comprehension = comprehension
        self.setAccessibleName(name or (i18n.tr('Questions and corrections') if comprehension else i18n.tr('Sentence question history')))
        self.setSelectionMode(QtWidgets.QAbstractItemView.SelectionMode.NoSelection)
        self.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        library_theme.style_widget(self, "QListWidget {background:#171e29;border:0;border-radius:8px;font-size:12pt;} "
                          "QListWidget::item {padding:9px 4px;border-radius:5px;} "
                          "QListWidget::item:selected {background:#33465e;border:1px solid #93b4db;}")
        self.itemClicked.connect(lambda item: self.chosen.emit(item.data(QtCore.Qt.ItemDataRole.UserRole)))
        self._marker = _MarkerDelegate(self)
        self.setItemDelegate(self._marker)
        self._blink = QtCore.QTimer(self)
        self._blink.timeout.connect(self._toggle)

    def _toggle(self) -> None:
        """Show the other half of the blink on all unread rows together."""

        self._marker.bold = not self._marker.bold
        self.viewport().update()

    def _sync_blink(self) -> None:
        """Blink while unread corrections are on screen, without restarting when another answer changes."""

        unseen = any(self.item(idx).data(_MarkerDelegate.UNSEEN) for idx in range(self.count()))
        if not (unseen and self.isVisible()):
            self._blink.stop()
        elif not self._blink.isActive():
            self._marker.bold = True
            # Follow the system's text cursor; where its blinking is turned off, the rows stay bold instead.
            if (period := QtGui.QGuiApplication.styleHints().cursorFlashTime()) > 0:
                self._blink.start(period // 2)

    def showEvent(self, event: QtGui.QShowEvent) -> None:
        """Start with bold rows, e.g. when returning to a page whose corrections arrived meanwhile."""

        super().showEvent(event)
        self._sync_blink()

    def hideEvent(self, event: QtGui.QHideEvent) -> None:
        """Rest on other pages, e.g. while the app waits in the tray."""

        super().hideEvent(event)
        self._sync_blink()

    def _fit_markers(self) -> None:
        """Reserve scrollbar space even before layout, e.g. when opening a long round."""

        self.ensurePolished()
        width = self.sizeHintForColumn(0) + self.verticalScrollBar().sizeHint().width()
        self.setFixedWidth(max(82, width + 2 * self.frameWidth()))

    def changeEvent(self, event: QtCore.QEvent) -> None:
        """Remeasure existing markers after live changes, e.g. exercise zoom."""

        super().changeEvent(event)
        if event.type() in (QtCore.QEvent.Type.FontChange, QtCore.QEvent.Type.StyleChange) and self.count():
            self._fit_markers()

    def refresh(self, rows: list[dict], current: int | None) -> None:
        """Derive outcomes from saved answers and queue state; e.g. an arrived wrong correction uses a red cross rather than a spinner."""

        scroll = self.verticalScrollBar().value()
        self.clear()
        next_id = next((row["id"] for row in rows if row["answer_text"] is None and row["outcome"] is None), None)
        states = {"correct": ("✓", "#83e5af", i18n.tr('Correction ready · Correct')), "wrong": ("✕", "#ff8b9e", i18n.tr('Correction ready · To revisit')),
                  "invalid": ("−", "#9aa7b7", i18n.tr('Reported')), "checking": ("↻", "#7fdbff", i18n.tr('Correction in progress')),
                  "queued": ("…", "#ffd166", i18n.tr('Correction queued')), "failed": ("!", "#ffb16b", i18n.tr('Correction needs retry'))}
        if self._comprehension:
            titles = dict(correct=i18n.tr('Well understood'), wrong=i18n.tr('To revisit'), invalid=i18n.tr('Reported'),
                          checking=i18n.tr('Correction in progress'), queued=i18n.tr('Correction queued'), failed=i18n.tr('Retry correction'))
            states = {key: (symbol, color, titles[key]) for key, (symbol, color, _) in states.items()}
        states['ready'] = ('●', '#7fdbff', i18n.tr('Correction ready'))
        for row in rows:
            state = row["outcome"] or row["state"] or ("queued" if row["answer_text"] is not None else "")
            symbol, color, title = states.get(state, ("○", "#9aa7b7", i18n.tr('Not answered')))
            if row["retry_at"]:
                title = labels.retry_note(row["retry_at"])
            # A pointer keeps current-question feedback visible without replacing its outcome colour with selection blue.
            pointer = _MarkerDelegate.POINTER if row["id"] == current else " "
            unseen = bool(row["outcome"] in {"correct", "wrong"} or row.get('feedback_ready')) and row["viewed_at"] is None
            item = QtWidgets.QListWidgetItem(f"{pointer} {row['ordinal']:02} {symbol}{'•' if unseen else ''}")
            item.setData(QtCore.Qt.ItemDataRole.UserRole, row["id"])
            item.setData(_MarkerDelegate.UNSEEN, unseen)
            library_theme.item_color(self, item, color)
            consulted = i18n.tr(' · Not viewed yet') if unseen else (i18n.tr(' · Viewed') if row["viewed_at"] is not None else "")
            hint = i18n.tr('Question {ordinal} · {title}{consulted}', ordinal=row['ordinal'], title=title, consulted=consulted)
            if row["error"]:
                hint += "\n" + problems.explain(row["error"], video=False).tooltip()
            item.setToolTip(hint)
            font = item.font()
            font.setBold(unseen)
            item.setFont(font)
            if row["shown_at"] is None and row["id"] != next_id:
                item.setFlags(item.flags() & ~QtCore.Qt.ItemFlag.ItemIsEnabled)
            if row.get("session_status") != "active" and row["answer_text"] is None and row["outcome"] is None:
                item.setFlags(item.flags() & ~QtCore.Qt.ItemFlag.ItemIsEnabled)
            self.addItem(item)
            if row["id"] == current:
                self.setCurrentItem(item)
        self._fit_markers()
        self.verticalScrollBar().setValue(scroll)
        self._sync_blink()
