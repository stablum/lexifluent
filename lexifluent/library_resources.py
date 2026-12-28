"""Show disk inventory, network history, and reported AI usage in one workspace."""

from __future__ import annotations

import sqlite3
from collections import defaultdict
from collections.abc import Callable, Sequence
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import NamedTuple

from PySide6 import QtCore
from PySide6 import QtGui
from PySide6 import QtWidgets

from lexifluent import ai_profiles, i18n
from lexifluent import language_pairs
from lexifluent import library_problem_view as problem_view
from lexifluent import library_resource_charts as charts
from lexifluent import library_workers
from lexifluent import practice_tracks
from lexifluent import resource_storage as storage
from lexifluent import resource_usage as usage


_BUCKET = {
    storage.Bucket.VIDEO: i18n.mark("Downloaded videos"),
    storage.Bucket.AUDIO: i18n.mark("Extracted audio"),
    storage.Bucket.PRIMARY: i18n.mark("Primary subtitle archives"),
    storage.Bucket.TRANSLATED: i18n.mark("Translated subtitle archives"),
    storage.Bucket.SIDECARS: i18n.mark("Playback subtitle copies"),
    storage.Bucket.CHECKPOINTS: i18n.mark("Subtitle backups and checkpoints"),
    storage.Bucket.CHAPTERS: i18n.mark("Chapters"),
    storage.Bucket.METADATA: i18n.mark("Video metadata"),
    storage.Bucket.CATALOG: i18n.mark("Catalog and settings"),
    storage.Bucket.BACKUPS: i18n.mark("Catalog backups"),
    storage.Bucket.PRACTICE_AUDIO: i18n.mark("Cached practice audio"),
    storage.Bucket.PIPER: i18n.mark("Piper voice models"),
    storage.Bucket.LOGS: i18n.mark("Run logs"),
    storage.Bucket.TEMP: i18n.mark("Temporary and partial files"),
    storage.Bucket.OTHER: i18n.mark("Other output"),
    storage.Bucket.ENVIRONMENT: i18n.mark("Python environment"),
    storage.Bucket.WHISPER: i18n.mark("Local Whisper models"),
    storage.Bucket.ZONOS: i18n.mark("ZONOS runtime and models"),
}
_KIND = {
    usage.Kind.MEDIA: i18n.mark("Video downloads"),
    usage.Kind.METADATA: i18n.mark("Channel feed metadata"),
    usage.Kind.MODEL: i18n.mark("Model downloads"),
    usage.Kind.TEXT: i18n.mark("Text generation"),
    usage.Kind.TRANSCRIPTION: i18n.mark("Hosted transcription"),
    usage.Kind.SPEECH: i18n.mark("Cloud speech"),
}
_EMPTY_DISK = storage.Breakdown((), ())
_NUMERIC = QtCore.Qt.ItemDataRole.UserRole


def _scope_label(scope: str, profiles: language_pairs.Registry) -> str:
    """Use the switcher's labels, e.g. Spanish · English (2)."""

    labels = {
        storage.ALL_OUTPUT: i18n.tr("All output folders"),
        storage.STANDALONE: i18n.tr("Standalone CLI runs"),
        storage.RUNTIMES: i18n.tr("Local runtimes and shared caches"),
    }
    if scope in labels:
        return labels[scope]
    return profiles.label(language_pairs.Profile.parse(scope), i18n.language())


def _note(text: str = "") -> QtWidgets.QLabel:
    """Create readable secondary text below a chart or table."""

    label = QtWidgets.QLabel(text)
    label.setObjectName("settingsNote")
    label.setWordWrap(True)
    return label


def _scrolled_tab(tabs: QtWidgets.QTabWidget, label: str) -> QtWidgets.QVBoxLayout:
    """Keep the entire dashboard usable on the smallest window."""

    panel = QtWidgets.QWidget()
    layout = QtWidgets.QVBoxLayout(panel)
    layout.setContentsMargins(2, 12, 12, 12)
    layout.setSpacing(12)
    scroller = QtWidgets.QScrollArea()
    scroller.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
    scroller.setWidgetResizable(True)
    scroller.setWidget(panel)
    tabs.addTab(scroller, label)
    return layout


def _row(layout: QtWidgets.QVBoxLayout, *widgets: QtWidgets.QWidget) -> None:
    """Place two related charts side by side, for example history and category totals."""

    row = QtWidgets.QHBoxLayout()
    row.setSpacing(12)
    for widget in widgets:
        row.addWidget(widget, 1)
    layout.addLayout(row)


def _section(layout: QtWidgets.QVBoxLayout, title: str) -> None:
    """Attach a table title that identifies the values below it."""

    heading = QtWidgets.QLabel(title)
    heading.setObjectName("resourceChartTitle")
    layout.addWidget(heading)


class _NumericCell(QtWidgets.QTableWidgetItem):
    """Keep human-readable units and numeric sort order together."""

    def __init__[T: (int, float)](self, value: T, formatter: Callable[[T], str]) -> None:
        """Store raw bytes or tokens separately from the formatted number."""

        super().__init__(formatter(value))
        self.setData(_NUMERIC, value)
        self.setTextAlignment(QtCore.Qt.AlignmentFlag.AlignRight | QtCore.Qt.AlignmentFlag.AlignVCenter)

    def __lt__(self, other: QtWidgets.QTableWidgetItem) -> bool:
        """Compare magnitudes even when the displayed units differ."""

        value = other.data(_NUMERIC)
        return value is not None and self.data(_NUMERIC) < value


class _Table(QtWidgets.QTableWidget):
    """Show inspectable exact values alongside the resource charts."""

    def __init__(self, headers: tuple[str, ...], height: int, *, stretch: int = 0) -> None:
        """Create a read-only table with native numeric sorting."""

        super().__init__(0, len(headers))
        self.setHorizontalHeaderLabels(headers)
        self.setMinimumHeight(height)
        self.setAlternatingRowColors(True)
        self.setEditTriggers(QtWidgets.QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectionBehavior.SelectRows)
        self.setWordWrap(False)
        self.verticalHeader().hide()
        self.verticalHeader().setDefaultSectionSize(29)
        self.horizontalHeader().setSectionResizeMode(QtWidgets.QHeaderView.ResizeMode.ResizeToContents)
        self.horizontalHeader().setSectionResizeMode(stretch, QtWidgets.QHeaderView.ResizeMode.Stretch)

    def changeEvent(self, event: QtCore.QEvent) -> None:
        """Keep single-line rows readable, e.g. after changing the interface font."""

        super().changeEvent(event)
        if event.type() == QtCore.QEvent.Type.FontChange:
            self.verticalHeader().setDefaultSectionSize(max(29, self.fontMetrics().height() + 6))

    def fill(self, rows: Sequence[Sequence[str | QtWidgets.QTableWidgetItem]], sort_col: int) -> None:
        """Replace one snapshot, for example totals after changing the date range."""

        header = self.horizontalHeader()
        was_sorting = self.isSortingEnabled()
        col = header.sortIndicatorSection() if was_sorting else sort_col
        order = header.sortIndicatorOrder() if was_sorting else QtCore.Qt.SortOrder.DescendingOrder
        self.setSortingEnabled(False)
        self.setRowCount(len(rows))
        for idx, row in enumerate(rows):
            for col_idx, value in enumerate(row):
                item = QtWidgets.QTableWidgetItem(value) if isinstance(value, str) else value
                self.setItem(idx, col_idx, item)
        self.setSortingEnabled(True)
        self.sortItems(col, order)


class _Disk:
    """Display volume headroom, app footprint, and the files that account for it."""

    def __init__(self, layout: QtWidgets.QVBoxLayout, profiles: language_pairs.Registry) -> None:
        """Build storage charts and the clickable largest-files breakdown."""

        self._profiles = profiles
        self._data = storage.Snapshot({}, 0, 0, 0)
        controls = QtWidgets.QHBoxLayout()
        self._scope = QtWidgets.QComboBox()
        self._scope.setSizeAdjustPolicy(QtWidgets.QComboBox.SizeAdjustPolicy.AdjustToContents)
        scope_label = QtWidgets.QLabel(i18n.tr("Storage scope"))
        scope_label.setBuddy(self._scope)
        controls.addWidget(scope_label)
        controls.addWidget(self._scope)
        controls.addStretch()
        self._volume_label = _note()
        self._volume_label.setWordWrap(False)
        controls.addWidget(self._volume_label)
        layout.addLayout(controls)
        self._volume_meter = QtWidgets.QProgressBar()
        self._volume_meter.setObjectName("outputDriveMeter")
        self._volume_meter.setTextVisible(False)
        self._volume_meter.setFixedHeight(8)
        self._volume_meter.setRange(0, 1000)
        layout.addWidget(self._volume_meter)
        self._buckets = charts.Ranking(i18n.tr("Storage by yield"), charts.byte_size)
        self._scopes = charts.Ranking(i18n.tr("Storage by catalog"), charts.byte_size, color="#af95ef")
        _row(layout, self._buckets, self._scopes)
        _section(layout, i18n.tr("Storage breakdown"))
        self._groups = _Table((i18n.tr("Yield type"), i18n.tr("Files"), i18n.tr("Size"), i18n.tr("Share")), 200)
        layout.addWidget(self._groups)
        _section(layout, i18n.tr("Largest files"))
        self._files = _Table((i18n.tr("Filename"), i18n.tr("Yield type"), i18n.tr("Size")), 200)
        self._files.itemDoubleClicked.connect(self._open_folder)
        layout.addWidget(self._files)
        self._details = _note()
        layout.addWidget(self._details)
        self._scope.currentIndexChanged.connect(self._show_scope)

    def populate(self, data: storage.Snapshot) -> None:
        """Update the disk view while preserving the chosen language-pair scope."""

        self._data = data
        self.refresh_profiles()
        self._volume_meter.setVisible(bool(data.drive_total))
        if data.drive_total:
            label = i18n.tr("{free} free of {total} on the output drive",
                            free=charts.byte_size(data.drive_free), total=charts.byte_size(data.drive_total))
            self._volume_label.setText(label)
            self._volume_meter.setAccessibleName(label)
            self._volume_meter.setValue(round(1000 * (data.drive_total - data.drive_free) / data.drive_total))
        else:
            self._volume_label.clear()
        notes = [
            i18n.tr("Sizes are file lengths. Double-click a file to open its folder."),
        ]
        if data.unreadable:
            notes.append(i18n.tr("Some files or folders were unavailable ({count}).", count=charts.count(data.unreadable)))
        self._details.setText(" ".join(notes))
        self._show_scope()

    def refresh_profiles(self) -> None:
        """Relabel saved measurements without a disk scan, e.g. after a rename."""

        scope = self._scope.currentData() or storage.ALL_OUTPUT
        scopes = self._data.scopes
        keys = (storage.ALL_OUTPUT, *sorted(key for key in scopes if key != storage.ALL_OUTPUT))
        labels = {key: _scope_label(key, self._profiles) for key in keys}
        with QtCore.QSignalBlocker(self._scope):
            self._scope.clear()
            for key, label in labels.items():
                self._scope.addItem(label, key)
            self._scope.setCurrentIndex(max(0, self._scope.findData(scope)))
        self._scopes.set_rows([(labels[key], value.size) for key, value in scopes.items()
                               if key not in {storage.ALL_OUTPUT, storage.RUNTIMES}])

    def _show_scope(self) -> None:
        """Apply the scope selection to yield sizes and drill-down files."""

        data = self._data.scopes.get(self._scope.currentData(), _EMPTY_DISK)
        total = data.size
        self._buckets.set_rows([(i18n.tr(_BUCKET[group.bucket]), group.size) for group in data.groups])
        self._groups.fill([
            (i18n.tr(_BUCKET[group.bucket]), _NumericCell(group.files, charts.count),
             _NumericCell(group.size, charts.byte_size),
             _NumericCell(group.size, lambda n: i18n.number(n / total if total else 0, ".1%")))
            for group in data.groups
        ], 2)
        files = []
        for file in data.largest:
            name = QtWidgets.QTableWidgetItem(file.path.name)
            name.setToolTip(str(file.path))
            name.setData(_NUMERIC, str(file.path))
            files.append((name, i18n.tr(_BUCKET[file.bucket]), _NumericCell(file.size, charts.byte_size)))
        self._files.fill(files, 2)

    def _open_folder(self, item: QtWidgets.QTableWidgetItem) -> None:
        """Reveal a large yield without launching or deleting its contents."""

        path = self._files.item(item.row(), 0).data(_NUMERIC)
        QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(str(Path(path).parent)))


def _history(entries: Sequence[usage.Entry], days: int, today: date,
             values: Callable[[usage.Usage], tuple[int, ...]]) -> list[charts.Bar]:
    """Keep dates proportional and bin long histories to at most 32 bars."""

    if not entries:
        return []
    start = today - timedelta(days=days - 1) if days else min(entry.day for entry in entries)
    length = max(1, (today - start).days + 1)
    step = (length + 31) // 32
    amounts: defaultdict[int, usage.Usage] = defaultdict(usage.Usage)
    for entry in entries:
        idx = (entry.day - start).days // step
        amounts[idx] += entry.usage
    bars = []
    for offset in range(0, length, step):
        begin = start + timedelta(days=offset)
        end = min(today, begin + timedelta(days=step - 1))
        label = i18n.date_text(begin, "%b %Y" if start.year != today.year else "%b %d")
        hint = i18n.date_text(begin, "%b %d, %Y")
        if end != begin:
            hint += " – " + i18n.date_text(end, "%b %d, %Y")
        bars.append(charts.Bar(label, hint, values(amounts[offset // step])))
    return bars


def _totals(entries: Sequence[usage.Entry], key: Callable) -> dict:
    """Group usage counters, for example by provider and model."""

    grouped = defaultdict(usage.Usage)
    for entry in entries:
        grouped[key(entry)] += entry.usage
    return dict(grouped)


def _token_segments(metrics: usage.Usage) -> tuple[int, int, int]:
    """Keep total-only provider reports visible without guessing their input/output split."""

    split = metrics.input_tokens + metrics.output_tokens
    return metrics.input_tokens, metrics.output_tokens, max(0, metrics.tokens - split)


class _Activity:
    """Show app-wide network and provider usage using the same date window."""

    def __init__(self, tabs: QtWidgets.QTabWidget) -> None:
        """Build charts covering traffic, text models, and cloud speech."""

        network = _scrolled_tab(tabs, i18n.tr("Network"))
        self._traffic = charts.Timeline(
            i18n.tr("Transfer history"), (i18n.tr("Received"), i18n.tr("Sent")), charts.byte_size,
        )
        self._traffic_groups = charts.Ranking(i18n.tr("Transfer by activity"), charts.byte_size)
        _row(network, self._traffic, self._traffic_groups)
        _section(network, i18n.tr("Transfer details"))
        self._traffic_table = _Table(
            (i18n.tr("Activity"), i18n.tr("Source"), i18n.tr("Received"), i18n.tr("Sent"), i18n.tr("Attempts")), 236,
        )
        network.addWidget(self._traffic_table)
        network.addWidget(_note(i18n.tr(
            "Traffic covers measured HTTP bodies and estimates from YouTube download progress. "
            "Interruptions and unmetered downloads can leave gaps.",
        )))
        network.addStretch()

        ai = _scrolled_tab(tabs, i18n.tr("AI usage"))
        token_labels = (i18n.tr("Input tokens"), i18n.tr("Output tokens"), i18n.tr("Tokens without a split"))
        self._tokens = charts.Timeline(i18n.tr("Token history"), token_labels, charts.count)
        self._models = charts.Ranking(i18n.tr("Tokens by model"), charts.count)
        _row(ai, self._tokens, self._models)
        self._audio = charts.Ranking(i18n.tr("Audio submitted for transcription"), charts.duration, color="#af95ef")
        self._speech = charts.Ranking(i18n.tr("Characters submitted for speech"), charts.count, color="#e5b968")
        _row(ai, self._audio, self._speech)
        _section(ai, i18n.tr("Text model usage"))
        self._ai_table = _Table(
            (i18n.tr("Provider"), i18n.tr("Model"), i18n.tr("Usage reports"), i18n.tr("Input tokens"),
             i18n.tr("Cached input"), i18n.tr("Output tokens"), i18n.tr("Reasoning"), i18n.tr("Total tokens")),
            175, stretch=1,
        )
        ai.addWidget(self._ai_table)
        ai.addWidget(_note(i18n.tr(
            "Tokens come from provider responses. Cached input and reasoning are included in the reported totals. "
            "Speech activity shows submitted audio duration or text characters.",
        )))
        ai.addStretch()

    def populate(self, entries: Sequence[usage.Entry], days: int, today: date) -> usage.Usage:
        """Refresh all activity charts and return the period totals for the summary cards."""

        text = [entry for entry in entries if entry.kind == usage.Kind.TEXT]
        self._traffic.set_bars(_history(entries, days, today, lambda m: (m.received, m.sent)))
        self._tokens.set_bars(_history(text, days, today, _token_segments))
        grouped = _totals(entries, lambda row: row.kind)
        self._traffic_groups.set_rows([(i18n.tr(_KIND[kind]), m.received + m.sent) for kind, m in grouped.items()])
        sources = _totals(entries, lambda row: (row.kind, row.provider))
        self._traffic_table.fill([
            (i18n.tr(_KIND[kind]), provider, _NumericCell(m.received, charts.byte_size),
             _NumericCell(m.sent, charts.byte_size), _NumericCell(m.attempts, charts.count))
            for (kind, provider), m in sources.items()
        ], 2)
        self._fill_ai(entries, text)
        return sum(grouped.values(), usage.Usage())

    def _fill_ai(self, entries: Sequence[usage.Entry], text: Sequence[usage.Entry]) -> None:
        """Group reported tokens and hosted speech by model and provider."""

        models = _totals(text, lambda row: (row.provider, row.model))
        self._models.set_rows([(f"{provider} · {model}", m.tokens) for (provider, model), m in models.items()])
        providers = _totals(entries, lambda row: row.provider)
        self._audio.set_rows([(provider, m.audio_ms) for provider, m in providers.items()])
        self._speech.set_rows([(provider, m.characters) for provider, m in providers.items()])
        rows = []
        for (provider, model), m in models.items():
            reports = i18n.tr("{reports} of {responses}", reports=charts.count(m.reports), responses=charts.count(m.responses))
            numbers = (m.input_tokens, m.cached_tokens, m.output_tokens, m.reasoning_tokens, m.tokens)
            samples = (m.input_reports, m.cache_reports, m.output_reports, m.reasoning_reports, m.reports)
            counts = tuple(_NumericCell(n, charts.count) if available else _NumericCell(-1, lambda _n: "—")
                           for n, available in zip(numbers, samples, strict=True))
            rows.append((provider, model or "—", reports, *counts))
        self._ai_table.fill(rows, 7)


_STAGES = {"generate": i18n.mark("Generation"), "review": i18n.mark("Review"),
           "grade": i18n.mark("Correction"), "repair": i18n.mark("Repair")}


def _task_label(task: str) -> str:
    """Localize stable task keys at display time, e.g. Italian names for German exercises."""
    if task in ai_profiles.TASKS:
        return i18n.tr(ai_profiles.TASKS[task])
    if task == usage.Kind.TRANSCRIPTION:
        return i18n.tr("Transcription")
    try:
        track, course, stage = task.split("/")
        pair = language_pairs.LanguagePair.parse(course)
        name = practice_tracks.Track(track).label_for(pair).replace("\n", " · ")
        return f"{name} · {course} · {i18n.tr(_STAGES[stage])}"
    except (ValueError, KeyError):
        return task


def _rate(passed: int, total: int) -> _NumericCell:
    """Show sample size alongside the sortable rate, e.g. one out of one."""
    if not total:
        return _NumericCell(-1, lambda _: "—")
    return _NumericCell(passed / total, lambda n: f"{i18n.number(n, '.1%')} ({passed}/{total})")


class _Performance:
    """Compare models on one task at a time, e.g. writing or reviewing German word order."""

    def __init__(self, tabs: QtWidgets.QTabWidget) -> None:
        """Share date controls with AI usage while keeping model comparisons visible on small screens."""
        layout = _scrolled_tab(tabs, i18n.tr("Model performance"))
        self._data = {}
        self._task = QtWidgets.QComboBox()
        self._task.setAccessibleName(i18n.tr("Task"))
        self._task.currentIndexChanged.connect(self._show_task)
        layout.addWidget(self._task)
        metrics = (i18n.tr("Valid replies"), i18n.tr("Approved drafts"), i18n.tr("Invalid output"),
                   i18n.tr("Limits"), i18n.tr("Other failures"), i18n.tr("Average time"))
        # Leave room for complete model names on a compact laptop.
        headers = tuple(label.replace(" ", "\n", 1) for label in metrics)
        self._table = _Table((i18n.tr("Model"), *headers), 160)
        header = self._table.horizontalHeader()
        header.setSectionResizeMode(0, QtWidgets.QHeaderView.ResizeMode.ResizeToContents)
        header.setStretchLastSection(True)
        self._table.verticalHeader().setSectionResizeMode(QtWidgets.QHeaderView.ResizeMode.ResizeToContents)
        layout.addWidget(self._table, 1)
        layout.addWidget(_note(i18n.tr(
            "Valid replies passed format checks. Approved drafts passed exercise checks. "
            "Compare sample sizes before choosing a model. Limits include HTTP 402 and 429."
        )))

    def populate(self, results: Sequence[usage.Result]) -> None:
        """Pool daily counts by task and model without averaging percentages."""
        selected = self._task.currentData()
        self._data = defaultdict(lambda: defaultdict(usage.Performance))
        for row in results:
            self._data[row.task][row.provider, row.model] += row.stats
        with QtCore.QSignalBlocker(self._task):
            self._task.clear()
            for task in sorted(self._data, key=_task_label):
                self._task.addItem(_task_label(task), task)
            if not self._data:
                self._task.addItem(i18n.tr("Usage appears as work runs"))
            self._task.setEnabled(bool(self._data))
            self._task.setCurrentIndex(max(0, self._task.findData(selected)))
        self._show_task()

    def _show_task(self) -> None:
        """Rank usable replies first and allow sorting by approval or speed."""
        rows = []
        for (provider, model), m in self._data.get(self._task.currentData(), {}).items():
            other = m.attempts - m.usable - m.invalid - m.limited
            counts = [_NumericCell(n, charts.count) for n in (m.invalid, m.limited, other)]
            avg = m.elapsed_ms / (1000 * m.attempts) if m.attempts else 0
            rows.append((f"{model}\n{provider}", _rate(m.usable, m.attempts), _rate(m.approved, m.checked),
                         *counts, _NumericCell(avg, lambda n: i18n.number(n, ".2f") + " s")))
        self._table.fill(rows, 1)


class _Reading(NamedTuple):
    """Carry both measurements back to the main thread along with nonfatal read errors."""

    disk: storage.Snapshot
    history: tuple[usage.Entry, ...] | None
    error: str = ""
    results: tuple[usage.Result, ...] = ()


class ResourcesPage(QtWidgets.QWidget):
    """Refresh native resource charts on demand without blocking downloads or practice."""

    def __init__(self, profiles: language_pairs.Registry, venv: Path | None, parent: QtWidgets.QWidget) -> None:
        """Build the Resources workspace, with storage, network, and AI as separate views."""

        super().__init__(parent)
        self.setObjectName("resourcesPage")
        self._root, self._venv = profiles.base, venv
        self._pool = QtCore.QThreadPool(self)
        self._pool.setMaxThreadCount(1)
        self._task: library_workers.BackgroundTask | None = None
        self._last_scan: datetime | None = None
        self._history: tuple[usage.Entry, ...] = ()
        self._results: tuple[usage.Result, ...] = ()
        root_layout = QtWidgets.QVBoxLayout(self)
        root_layout.setContentsMargins(22, 14, 22, 10)
        root_layout.setSpacing(10)

        header = QtWidgets.QHBoxLayout()
        self._message = _note()
        header.addWidget(self._message, 1)
        self._period = QtWidgets.QComboBox()
        self._period.setAccessibleName(i18n.tr("Usage period"))
        for days, label in ((7, i18n.tr("Last 7 days")), (30, i18n.tr("Last 30 days")),
                            (90, i18n.tr("Last 90 days")), (0, i18n.tr("All recorded usage"))):
            self._period.addItem(label, days)
        self._period.setCurrentIndex(1)
        self._period.currentIndexChanged.connect(self._render_history)
        header.addWidget(self._period)
        self._refresh = QtWidgets.QPushButton(i18n.tr("Refresh"))
        self._refresh.clicked.connect(self.refresh)
        header.addWidget(self._refresh)
        root_layout.addLayout(header)

        cards = QtWidgets.QHBoxLayout()
        self._cards = []
        for label in (i18n.tr("Output on disk"), i18n.tr("Received"), i18n.tr("Sent"), i18n.tr("Total tokens")):
            card = QtWidgets.QFrame()
            card.setObjectName("resourceCard")
            panel = QtWidgets.QVBoxLayout(card)
            panel.addWidget(_note(label))
            value = QtWidgets.QLabel("—")
            value.setObjectName("resourceTotal")
            panel.addWidget(value)
            cards.addWidget(card, 1)
            self._cards.append(value)
        root_layout.addLayout(cards)

        tabs = QtWidgets.QTabWidget()
        tabs.tabBar().setObjectName("resourceViews")
        self._disk = _Disk(_scrolled_tab(tabs, i18n.tr("Disk usage")), profiles)
        self._activity = _Activity(tabs)
        self._performance = _Performance(tabs)
        root_layout.addWidget(tabs, 1)

    def refresh_profiles(self) -> None:
        """Include new catalogs on the next visit, e.g. immediately after adding a learner."""

        self._disk.refresh_profiles()
        self._last_scan = None

    def showEvent(self, event: QtGui.QShowEvent) -> None:
        """Refresh on return so a newly finished job shows up without a restart."""

        super().showEvent(event)
        if self._last_scan is None or (datetime.now() - self._last_scan).total_seconds() >= 5:
            self.refresh()

    def refresh(self) -> None:
        """Read the live filesystem and ledger away from the Qt event loop."""

        if self._task is not None:
            return
        self._message.setText(i18n.tr("Measuring resources…"))
        self._refresh.setEnabled(False)
        self._task = library_workers.BackgroundTask(self._scan)
        self._task.signals.finished.connect(self._render)
        self._task.signals.failed.connect(self._show_error)
        self._pool.start(self._task)

    def stop(self) -> None:
        """Cancel filesystem traversal when the containing window quits."""

        if self._task is not None:
            self._task.cancel()

    def _scan(self, _report) -> _Reading:
        """Return a disk snapshot even if a concurrent writer prevents reading the ledger."""

        disk = storage.scan(self._root, self._venv)
        try:
            ledger = usage.Ledger(self._root)
            return _Reading(disk, ledger.entries(), results=ledger.results())
        except (OSError, sqlite3.Error, ValueError) as exc:
            return _Reading(disk, None, str(exc))

    def _render(self, reading: _Reading) -> None:
        """Publish the new measurements and keep older history visible on read failure."""

        self._task = None
        self._last_scan = datetime.now()
        self._refresh.setEnabled(True)
        self._disk.populate(reading.disk)
        self._cards[0].setText(charts.byte_size(reading.disk.scopes.get(storage.ALL_OUTPUT, _EMPTY_DISK).size))
        if reading.history is not None:
            self._history = reading.history
            self._results = reading.results
        self._render_history()
        if reading.error:
            self._message.setText(problem_view.line(self, i18n.tr("Could not read usage history"), reading.error))
            return
        stamp = i18n.date_text(self._last_scan, "%H:%M")
        note = i18n.tr("Scanned at {time}", time=stamp)
        if self._history:
            since = i18n.date_text(self._history[0].day, "%b %d, %Y")
            note += " · " + i18n.tr("Usage recorded since {date}", date=since)
        else:
            note += " · " + i18n.tr("Usage appears as work runs")
        self._message.setText(note)

    def _render_history(self) -> None:
        """Apply the selected period to the charts and three usage totals together."""

        today = date.today()
        days = self._period.currentData()
        start = today - timedelta(days=days - 1) if days else date.min
        entries = [entry for entry in self._history if start <= entry.day <= today]
        self._performance.populate([r for r in self._results if start <= r.day <= today])
        totals = self._activity.populate(entries, days, today)
        self._cards[1].setText(charts.byte_size(totals.received))
        self._cards[2].setText(charts.byte_size(totals.sent))
        self._cards[3].setText(charts.count(totals.tokens) if totals.reports else "—")

    def _show_error(self, message: str, trace: str) -> None:
        """Leave Refresh available after a failed scan."""

        self._task = None
        self._refresh.setEnabled(True)
        self._message.setText(problem_view.line(self, i18n.tr("Could not measure resources"), message, trace))
