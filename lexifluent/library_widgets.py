"""Reusable controls, dialogs, and details for the native library.

Example: `AddSourceDialog(parent).values()` returns a recognized video or channel.
"""

from __future__ import annotations

import enum
import html
from datetime import datetime

from PySide6 import QtCore
from PySide6 import QtGui
from PySide6 import QtWidgets

from lexifluent import ai_http
from lexifluent import i18n
from lexifluent import chapters
from lexifluent import cfg
from lexifluent import library_feed
from lexifluent import library_model
from lexifluent import library_problem_view
from lexifluent import library_types as types
from lexifluent import library_views as views
from lexifluent import openai_chapters
from lexifluent import youtube


class SmartFilterBar(QtWidgets.QFrame):
    """Present task-oriented catalog views as counted, exclusive filter chips.

    Example: `bar.set_counts(proxy.facet_counts(), proxy.rowCount(), False)`.
    """

    view_changed = QtCore.Signal(int)
    reset_requested = QtCore.Signal()

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("filterBar")
        layout = QtWidgets.QHBoxLayout(self)
        layout.setContentsMargins(11, 9, 11, 9)
        layout.setSpacing(6)
        eyebrow = QtWidgets.QLabel(i18n.tr('SHOW'))
        eyebrow.setObjectName("filterEyebrow")
        layout.addWidget(eyebrow)

        # Qt provides a native overflow menu instead of wrapping or clipping filters.
        self._views = QtWidgets.QToolBar()
        self._views.setObjectName("filterViews")
        self._views.setToolButtonStyle(QtCore.Qt.ToolButtonStyle.ToolButtonTextOnly)
        self._views.setMovable(False)
        self._views.setFloatable(False)
        extension = self._views.findChild(QtWidgets.QToolButton, "qt_toolbar_ext_button")
        # Text-only chips must not suppress Qt's icon-only overflow arrow.
        extension.setToolButtonStyle(QtCore.Qt.ToolButtonStyle.ToolButtonIconOnly)
        extension.setArrowType(QtCore.Qt.ArrowType.RightArrow)
        extension.setToolTip(i18n.tr('More video filters'))
        extension.setAccessibleName(i18n.tr('More video filters'))
        layout.addWidget(self._views, 1)
        self._group = QtGui.QActionGroup(self)
        self._group.setExclusive(True)
        self._view_actions: dict[views.VideoView, QtGui.QAction] = {}
        for spec in views.VIDEO_VIEWS:
            action = self._views.addAction(i18n.tr(spec.label))
            action.setCheckable(True)
            action.setData(int(spec.view))
            action.setToolTip(i18n.tr(spec.tooltip))
            self._group.addAction(action)
            self._view_actions[spec.view] = action
            self._views.widgetForAction(action).setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        self._view_actions[views.VideoView.ALL].setChecked(True)
        self._group.triggered.connect(lambda action: self.view_changed.emit(action.data()))
        self._result = QtWidgets.QLabel(i18n.tr('0 videos'))
        self._result.setObjectName("filterResult")
        self._clear = QtWidgets.QPushButton(i18n.tr('Clear'))
        self._clear.setObjectName("clearFilters")
        self._clear.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        self._clear.clicked.connect(lambda: self.reset_requested.emit())
        self._clear.hide()
        layout.addWidget(self._result)
        layout.addWidget(self._clear)
        self._actions = QtWidgets.QToolButton()
        self._actions.setText("...")
        self._actions.setObjectName("filterActions")
        self._actions.setToolTip(i18n.tr('Actions for all videos matching the current filters'))
        self._actions.setAccessibleName(i18n.tr('Filtered video actions'))
        self._actions.setPopupMode(QtWidgets.QToolButton.ToolButtonPopupMode.InstantPopup)
        self._actions.setMenu(QtWidgets.QMenu(self._actions))
        layout.addWidget(self._actions)

    def add_details_toggle(self, action: QtGui.QAction) -> None:
        """Keep Details outside the overflow menu, e.g. at 1024px."""

        button = QtWidgets.QToolButton()
        button.setObjectName("detailsToggle")
        button.setDefaultAction(action)
        button.setToolButtonStyle(QtCore.Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        button.setArrowType(QtCore.Qt.ArrowType.RightArrow)
        action.toggled.connect(lambda shown: button.setArrowType(
            QtCore.Qt.ArrowType.DownArrow if shown else QtCore.Qt.ArrowType.RightArrow
        ))
        self.layout().addWidget(button)

    def set_removal_action(self, action: QtGui.QAction) -> None:
        """Share the window's filtered cleanup action; e.g. Watched → ... → Remove."""

        self._actions.menu().addAction(action)

    def set_view(self, view: views.VideoView) -> None:
        """Synchronize checked chip state without synthesizing a user click.

        Example: startup restores a persisted `views.VideoView.CONTINUE` selection.
        """

        self._view_actions[view].setChecked(True)

    def set_counts(
        self,
        counts: dict[views.VideoView, int],
        visible: int,
        search_active: bool,
    ) -> None:
        """Refresh chip badges, availability, result wording, and reset affordance.

        Example: zero-result inactive views become quiet and non-clickable.
        """

        active = views.VideoView(self._group.checkedAction().data())
        labels = {spec.view: i18n.tr(spec.label) for spec in views.VIDEO_VIEWS}
        for view, action in self._view_actions.items():
            count = counts.get(view, 0)
            action.setText(f"{labels[view]}  {i18n.number(count)}")
            action.setEnabled(bool(count) or view in {active, views.VideoView.ALL})

        available = counts.get(views.VideoView.ALL, 0)
        if visible == available:
            text = (i18n.nt("{count:,} match", "{count:,} matches", visible) if search_active else
                    i18n.nt("{count:,} video", "{count:,} videos", visible))
        else:
            text = (i18n.nt("{visible:,} of {count:,} match", "{visible:,} of {count:,} matches", available, visible=visible)
                    if search_active else i18n.nt("{visible:,} of {count:,} video", "{visible:,} of {count:,} videos", available, visible=visible))
        self._result.setText(text)
        self._clear.setVisible(search_active or active is not views.VideoView.ALL)


class DetailPanel(QtWidgets.QFrame):
    """Present selected-video metadata and navigable bilingual chapters.

    Example: `detail.set_record(record, chapter_set)` updates the inspector.
    """

    chapter_activated = QtCore.Signal(float)
    generate_requested = QtCore.Signal()

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("detailPanel")
        self.setMinimumHeight(170)
        layout = QtWidgets.QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        info = QtWidgets.QWidget()
        info.setObjectName("detailInfo")
        info_layout = QtWidgets.QVBoxLayout(info)
        info_layout.setContentsMargins(18, 14, 18, 14)
        self._title = QtWidgets.QLabel(i18n.tr('Select a video'))
        self._title.setObjectName("detailTitle")
        self._title.setWordWrap(True)
        self._facts = QtWidgets.QLabel("")
        self._facts.setObjectName("detailFacts")
        self._facts.setWordWrap(True)
        self._facts.setTextFormat(QtCore.Qt.TextFormat.RichText)
        self._facts.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextBrowserInteraction)
        self._facts.setOpenExternalLinks(True)
        self.problem = library_problem_view.ProblemCard()
        self._description = QtWidgets.QTextEdit()
        self._description.setReadOnly(True)
        self._description.setAcceptRichText(False)
        self._description.setLineWrapMode(QtWidgets.QTextEdit.LineWrapMode.WidgetWidth)
        self._description.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
        self._description.setSizeAdjustPolicy(
            QtWidgets.QAbstractScrollArea.SizeAdjustPolicy.AdjustIgnored
        )
        self._description.setHorizontalScrollBarPolicy(
            QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        self._description.setVerticalScrollBarPolicy(
            QtCore.Qt.ScrollBarPolicy.ScrollBarAsNeeded
        )
        self._description.setSizePolicy(
            QtWidgets.QSizePolicy.Policy.Expanding,
            QtWidgets.QSizePolicy.Policy.Ignored,
        )
        self._description.setObjectName("detailDescription")
        self._title.setTextFormat(QtCore.Qt.TextFormat.PlainText)
        self.read = QtGui.QAction(i18n.tr("Expand description"), self)
        self.read.setEnabled(False)
        self.read.triggered.connect(self._read_description)
        expand = QtWidgets.QToolButton()
        expand.setObjectName("expandDescription")
        expand.setDefaultAction(self.read)
        heading = QtWidgets.QHBoxLayout()
        heading.addWidget(self._title, 1)
        heading.addWidget(expand)
        info_layout.addLayout(heading)
        info_layout.addWidget(self.problem)
        info_layout.addWidget(self._facts)
        info_layout.addWidget(self._description, 1)

        chapter_panel = QtWidgets.QFrame()
        chapter_panel.setObjectName("chapterPanel")
        chapter_panel.setMinimumWidth(430)
        chapter_layout = QtWidgets.QVBoxLayout(chapter_panel)
        chapter_layout.setContentsMargins(14, 10, 12, 10)
        chapter_layout.setSpacing(5)
        heading_layout = QtWidgets.QHBoxLayout()
        self._chapter_heading = QtWidgets.QLabel(i18n.tr('CHAPTERS'))
        self._chapter_heading.setObjectName("chapterHeading")
        self._generate = QtWidgets.QPushButton(i18n.tr('✦  Generate'))
        self._generate.setObjectName("chapterGenerate")
        self._generate.clicked.connect(self.generate_requested.emit)
        heading_layout.addWidget(self._chapter_heading)
        heading_layout.addStretch(1)
        heading_layout.addWidget(self._generate)
        self._chapter_hint = QtWidgets.QLabel(i18n.tr('Select a downloaded video'))
        self._chapter_hint.setObjectName("chapterHint")
        self._chapters = QtWidgets.QListWidget()
        self._chapters.setObjectName("chapterList")
        self._chapters.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._chapters.itemDoubleClicked.connect(self._activate_chapter)
        chapter_layout.addLayout(heading_layout)
        chapter_layout.addWidget(self._chapter_hint)
        chapter_layout.addWidget(self._chapters, 1)

        # Scrolling keeps a problem and its buttons at their full size in a low panel.
        scroll = QtWidgets.QScrollArea()
        scroll.setObjectName("detailScroll")
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(info)
        layout.addWidget(scroll, 1)
        layout.addWidget(chapter_panel)
        self._chapter_panel = chapter_panel
        self._downloaded = False
        self._busy = False
        self._generate.setEnabled(False)

    def set_record(
        self,
        record: types.VideoRecord | None,
        chapter_set: chapters.ChapterSet | None = None,
        issue: str | None = None,
    ) -> None:
        """Render a selected record with its chapter plan and file issue, or the empty state.

        Example: `detail.set_record(None)` clears stale selection.
        """

        self.read.setEnabled(record is not None)
        self._chapters.clear()
        self._downloaded = bool(record and record.downloaded)
        if not record:
            self.problem.set_error(None)
            self._title.setText(i18n.tr('Select a video'))
            self._facts.clear()
            self._description.clear()
            self._chapter_heading.setText(i18n.tr('CHAPTERS'))
            self._chapter_hint.setText(i18n.tr('Select a downloaded video'))
            self._generate.setText(i18n.tr('✦  Generate'))
            self._update_generate_action()
            return
        meta = record.meta
        self.problem.set_error(record.download_error or issue, meta.identity.title)
        self._title.setText(meta.identity.title)
        published = library_model.format_timestamp(meta.origin.published_at)
        # Only the validated ID can introduce markup into the selectable facts.
        video_id = meta.identity.video_id
        link = html.escape(video_id)
        if youtube.YOUTUBE_VIDEO_ID_RE.fullmatch(video_id):
            link = f'<a href="{youtube.watch_url(video_id)}">{video_id}</a>'
        facts = [
            html.escape(meta.origin.channel),
            html.escape(i18n.tr('Published {published}', published=published)),
            i18n.tr('YouTube ID {video_id}', video_id=link),
        ]
        if record.local:
            facts.append(html.escape(str(record.local.path)))
        if record.history:
            if record.history.downloaded_at is not None:
                facts.append(i18n.tr('Last downloaded {value}', value=library_model.format_timestamp(record.history.downloaded_at)))
            if record.history.removed_at is not None:
                label = i18n.tr('Video + yields removed') if record.removed else i18n.tr('Previously removed')
                facts.append(f"{label} {library_model.format_timestamp(record.history.removed_at)}")
        self._facts.setText("  ·  ".join(facts))
        self._description.setPlainText(meta.details.description.strip() or meta.identity.url)
        self._render_chapters(chapter_set)

    def _read_description(self) -> None:
        """Read a snapshot without losing the list position, e.g. during feed updates."""

        dialog = QtWidgets.QDialog(self)
        dialog.setAttribute(QtCore.Qt.WidgetAttribute.WA_DeleteOnClose)
        dialog.setWindowTitle(self._title.text())
        layout = QtWidgets.QVBoxLayout(dialog)
        text = QtWidgets.QTextEdit(readOnly=True)
        text.setObjectName("descriptionReader")
        text.document().setDocumentMargin(18)
        title = html.escape(self._title.text())
        body = html.escape(self._description.toPlainText())
        text.setHtml(f"<h2>{title}</h2><p style='white-space: pre-wrap'>{body}</p>")
        layout.addWidget(text)
        buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        available = self.screen().availableGeometry().size()
        dialog.resize((available * 0.85).boundedTo(QtCore.QSize(850, 900)))
        dialog.open()

    def set_job(self, busy: bool, retry_at: int | None = None, *, cooldown: bool = False) -> None:
        """Follow this video's pending work and its scheduled retry.

        Example: `detail.set_job(True)` disables generation after queue admission.
        """

        self._busy = busy
        self.problem.set_job(busy, retry_at)
        self.problem.fix.setEnabled(not cooldown)
        self._update_generate_action()

    def _render_chapters(self, chapter_set: chapters.ChapterSet | None) -> None:
        """Populate bilingual jump rows or explain how to create them.

        Example: `_render_chapters(chapter_set)` displays exact timestamps.
        """

        if not self._downloaded:
            self._chapter_heading.setText(i18n.tr('CHAPTERS'))
            self._chapter_hint.setText(i18n.tr('Download this video to create chapters'))
            self._generate.setText(i18n.tr('✦  Generate'))
            self._update_generate_action()
            return
        if not chapter_set:
            self._chapter_heading.setText(i18n.tr('CHAPTERS'))
            self._chapter_hint.setText(i18n.tr('No chapter plan yet · generated from your subtitles'))
            self._generate.setText(i18n.tr('✦  Generate'))
            self._update_generate_action()
            return

        self._chapter_heading.setText(i18n.tr('CHAPTERS  ·  {len}', len=len(chapter_set.chapters)))
        self._chapter_hint.setText(i18n.tr('Double-click a chapter to jump to that moment'))
        self._generate.setText(i18n.tr('↻  Regenerate'))
        for chapter in chapter_set.chapters:
            timestamp = openai_chapters.format_time(chapter.start_ms)
            text = f"{timestamp:>7}    {chapter.primary_title}\n          {chapter.reference_title}"
            item = QtWidgets.QListWidgetItem(text)
            item.setData(QtCore.Qt.ItemDataRole.UserRole, chapter.start_ms / 1000)
            item.setToolTip(i18n.tr('Jump to {timestamp}', timestamp=timestamp))
            self._chapters.addItem(item)
        self._update_generate_action()

    def _activate_chapter(self, item: QtWidgets.QListWidgetItem) -> None:
        """Emit the trusted local seek time stored on one chapter row.

        Example: double-clicking `12:30` emits `750.0` seconds.
        """

        start_seconds = item.data(QtCore.Qt.ItemDataRole.UserRole)
        if isinstance(start_seconds, (int, float)):
            self.chapter_activated.emit(float(start_seconds))

    def _update_generate_action(self) -> None:
        """Apply download and busy constraints to the contextual AI action.

        Example: `_update_generate_action()` disables remote-only videos.
        """

        self._generate.setEnabled(self._downloaded and not self._busy)
        # An explained problem needs the width more than a video that has no chapters.
        self._chapter_panel.setVisible(self.problem.isHidden() or self._chapters.count() > 0)


class _ProviderEvents(QtCore.QObject):
    """Deliver worker messages to live windows, e.g. during practice preparation."""

    message = QtCore.Signal(str)


_provider_events = _ProviderEvents()


class ActivityTrace(QtWidgets.QDockWidget):
    """Retain timestamped GUI and subprocess activity in an optional dock.

    Example: `trace.append_message("Downloading 25%")` records live progress.
    """

    def __init__(self, parent: QtWidgets.QWidget | None = None) -> None:
        super().__init__(i18n.tr('Activity trace'), parent)
        self.setObjectName("activityTraceDock")
        self.setAllowedAreas(QtCore.Qt.DockWidgetArea.BottomDockWidgetArea)
        features = (
            QtWidgets.QDockWidget.DockWidgetFeature.DockWidgetClosable
            | QtWidgets.QDockWidget.DockWidgetFeature.DockWidgetMovable
            | QtWidgets.QDockWidget.DockWidgetFeature.DockWidgetFloatable
        )
        self.setFeatures(features)
        dock = _TracePanel()
        self.setWidget(dock)
        self._output = dock.output
        self.page = _TracePanel()
        self.page.output.setDocument(self._output.document())
        _provider_events.message.connect(self.append_message)
        ai_http.activity = _provider_events.message.emit

    @QtCore.Slot(str)
    def append_message(self, message: str) -> None:
        """Append non-empty lines with one local timestamp and auto-scroll.

        Example: `append_message("Whisper started")` adds a dated trace row.
        """

        lines = message.replace("\r\n", "\n").replace("\r", "\n").splitlines()
        lines = [line.rstrip() for line in lines if line.strip()]
        if not lines:
            return
        timestamp = i18n.date_text(datetime.now().astimezone(), '%Y-%m-%d %H:%M:%S')
        text = "\n".join(f"[{timestamp}] {line}" for line in lines)
        self._output.appendPlainText(text)
        for view in (self._output, self.page.output):
            scroll_bar = view.verticalScrollBar()
            scroll_bar.setValue(scroll_bar.maximum())

    def reveal(self, error: str, label: str) -> None:
        """Select an error on the trace tab, adding one that was saved before a restart, e.g. yesterday's."""

        error = error.strip()
        start = f"· {error.splitlines()[0].rstrip()}"
        if not self._last_with(start).isValid():
            self.append_message(f"✗ {label} · {i18n.tr('Error saved earlier')} · {error}")
        block = self._last_with(start)
        cursor = QtGui.QTextCursor(block)
        cursor.movePosition(QtGui.QTextCursor.MoveOperation.EndOfBlock)
        # Ending at the start of the line keeps a long error from scrolling sideways.
        cursor.setPosition(block.position(), QtGui.QTextCursor.MoveMode.KeepAnchor)
        self.page.output.setTextCursor(cursor)
        self.page.output.centerCursor()

    def _last_with(self, text: str) -> QtGui.QTextBlock:
        """Find the newest line with this text, e.g. the last of several failed attempts, or an invalid block."""

        block = self._output.document().lastBlock()
        while block.isValid() and text not in block.text():
            block = block.previous()
        return block


class _TracePanel(QtWidgets.QWidget):
    """Give each view independent controls, e.g. copy from the tab while the dock floats."""

    def __init__(self) -> None:
        """Build a read-only viewer for live output, e.g. download progress."""
        super().__init__()
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 10)
        layout.setSpacing(6)
        toolbar = QtWidgets.QHBoxLayout()
        note = QtWidgets.QLabel(i18n.tr('Live output is retained while this panel is hidden.'))
        note.setObjectName("traceNote")
        copy = QtWidgets.QPushButton(i18n.tr('Copy all'))
        clear = QtWidgets.QPushButton(i18n.tr('Clear'))
        toolbar.addWidget(note, 1)
        toolbar.addWidget(copy)
        toolbar.addWidget(clear)
        self.output = QtWidgets.QPlainTextEdit()
        self.output.setObjectName("activityTrace")
        self.output.setReadOnly(True)
        self.output.setLineWrapMode(QtWidgets.QPlainTextEdit.LineWrapMode.NoWrap)
        self.output.document().setMaximumBlockCount(cfg.DEFAULT_LIBRARY_TRACE_LINES)
        copy.clicked.connect(self._copy_all)
        clear.clicked.connect(self.output.clear)
        layout.addLayout(toolbar)
        layout.addWidget(self.output, 1)

    def _copy_all(self) -> None:
        """Copy the complete retained trace without changing selection state.

        Example: the Copy all button invokes `_copy_all()`.
        """

        QtGui.QGuiApplication.clipboard().setText(self.output.toPlainText())


class SourceKind(enum.Enum):
    """Pair what an address adds with its download option, e.g. a subscription for an @handle."""

    VIDEO = (
        i18n.mark("Only this video will be added to your library."),
        i18n.mark("Download and generate subtitles now"),
    )
    CHANNEL = (
        i18n.mark(
            "This channel will be tracked. Recent uploads become browsable; automatic download starts only for videos discovered by later checks."
        ),
        i18n.mark("Automatically download future videos"),
    )

    def __init__(self, effect: str, option: str) -> None:
        """Name the two source messages, e.g. `SourceKind.VIDEO.option` labels the checkbox."""

        self.effect = effect
        self.option = option

    @classmethod
    def recognize(cls, text: str) -> tuple[SourceKind, str] | None:
        """Tell videos from channels by address alone, e.g. a watch link naming both is one video."""

        if video_id := youtube.single_video_id(text):
            return cls.VIDEO, video_id
        try:
            return cls.CHANNEL, library_feed.normalize_channel_url(text)
        except ValueError:
            return None


class AddSourceDialog(QtWidgets.QDialog):
    """Say what a pasted address will add before it is accepted, e.g. one video or a subscription."""

    def __init__(self, parent: QtWidgets.QWidget | None = None) -> None:
        """Localize the form when opened, e.g. after changing interface language."""

        super().__init__(parent)
        title = i18n.tr("Add a YouTube video or channel")
        self.setWindowTitle(title)
        self.setMinimumWidth(500)
        self._found: tuple[SourceKind, str] | None = None
        heading = QtWidgets.QLabel(title)
        heading.setObjectName("dialogHeading")
        prompt = QtWidgets.QLabel(i18n.tr("Paste a video link, a channel link or an @handle."))
        prompt.setWordWrap(True)
        self._url = QtWidgets.QLineEdit()
        self._url.setPlaceholderText("https://www.youtube.com/watch?v=…  ·  @channel")
        self._url.setAccessibleName(prompt.text())
        self._url.textChanged.connect(self._explain)
        self._notice = QtWidgets.QLabel()  # The effect of a recognized address, or why it was refused.
        self._notice.setWordWrap(True)
        self._notice.hide()
        self._download = QtWidgets.QCheckBox()
        self._download.hide()
        buttons = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.StandardButton.Cancel | QtWidgets.QDialogButtonBox.StandardButton.Ok
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout = QtWidgets.QVBoxLayout(self)
        layout.addWidget(heading)
        layout.addWidget(prompt)
        layout.addSpacing(8)
        for widget in (self._url, self._notice, self._download, buttons):
            layout.addWidget(widget)
        self._url.setFocus()

    def _explain(self, text: str) -> None:
        """Show the effect while typing, e.g. replacing a video link with a channel link."""

        self._found = SourceKind.recognize(text)
        self._notice.setVisible(self._found is not None)
        self._download.setVisible(self._found is not None)
        if self._found is not None:
            kind, _ = self._found
            self._notice.setText(i18n.tr(kind.effect))
            option = i18n.tr(kind.option)
            if option != self._download.text():
                self._download.setText(option)
                self._download.setChecked(False)  # Downloading one video is not consent to download a channel.
        self._fit()

    def _fit(self) -> None:
        """Follow the wrapped notice, which Qt would clip, e.g. a channel's longer explanation."""

        self.resize(self.width(), self.heightForWidth(self.width()))

    def accept(self) -> None:
        """Keep unrecognized input editable, e.g. a playlist without a video."""

        if self._found is None:
            self._notice.setText(i18n.tr(
                "Enter a link to a YouTube video or channel, an @handle or an 11-character video ID."
            ))
            self._notice.show()
            self._fit()
            self._url.setFocus()
            self._url.selectAll()
            return
        super().accept()

    def values(self) -> tuple[SourceKind, str, bool]:
        """Return an accepted source and its download choice, e.g. a video ID with download off."""

        kind, address = self._found
        return kind, address, self._download.isChecked()
