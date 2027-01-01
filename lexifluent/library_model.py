"""Qt table model and formatting policy for the native video catalog.

Example: `VideoTableModel().set_records(db.videos())`.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Any
from typing import NamedTuple

from PySide6 import QtCore

from lexifluent import i18n
from lexifluent import library_artifacts
from lexifluent import library_types as types
from lexifluent import library_views as views
from lexifluent import playback_progress as playback
from lexifluent import pipeline_progress as progress
from lexifluent import library_pipeline_text as pipeline_text
from lexifluent import library_problems as problems


SORT_ROLE = QtCore.Qt.ItemDataRole.UserRole + 1
PROGRESS_ROLE = QtCore.Qt.ItemDataRole.UserRole + 2
WATCHED_ROLE = QtCore.Qt.ItemDataRole.UserRole + 3

PIPELINE_COLUMN = 0
WATCHED_COLUMN = 1
TITLE_COLUMN = 2
CHANNEL_COLUMN = 3
PUBLISHED_COLUMN = 4
DOWNLOADED_COLUMN = 5
DURATION_COLUMN = 6
SIZE_COLUMN = 7
VIEWS_COLUMN = 8
_UNCHECKED = object()


class WatchedProgress(NamedTuple):
    """Provide the watched bar's normalized value, wording, and explanation.

    Example: `WatchedProgress(.5, "50%", tooltip, False, True)` paints halfway.
    """

    fraction: float
    label: str
    tooltip: str
    completed: bool
    started: bool


def format_timestamp(value: int | None) -> str:
    """Render a local date and time without inventing unavailable metadata.

    Example: `format_timestamp(None)` returns an em dash.
    """

    if value is None:
        return "—"
    try:
        timestamp = datetime.fromtimestamp(value).astimezone()
    except (OSError, OverflowError, ValueError):
        return "—"
    return i18n.date_text(timestamp, '%Y-%m-%d  %H:%M')


def format_duration(seconds: float | None) -> str:
    """Render seconds as compact hour/minute/second text.

    Example: `format_duration(65)` returns `1:05`.
    """

    if seconds is None:
        return "—"
    total = max(0, round(seconds))
    hours, remainder = divmod(total, 3600)
    minutes, secs = divmod(remainder, 60)
    return f"{hours}:{minutes:02}:{secs:02}" if hours else f"{minutes}:{secs:02}"


def format_size(size_bytes: int | None) -> str:
    """Render file bytes with readable binary units.

    Example: `format_size(1048576)` returns `1.0 MiB`.
    """

    if size_bytes is None:
        return "—"
    size = float(size_bytes)
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if size < 1024 or unit == "TiB":
            digits = ".0f" if unit in {"B", "KiB"} else ".1f"
            return f"{i18n.number(size, digits)} {unit}"
        size /= 1024
    return "—"


def format_count(value: int | None) -> str:
    """Render a whole number with the separators of the interface language, e.g. `12,345` views."""

    return "—" if value is None else i18n.number(value)


class _Field(NamedTuple):
    """Describe one plain column: the value it sorts by, and how to write that value out for display.

    Example: sorting compares Unix times, and only the rows on screen turn theirs into a date.
    """

    value: Callable[[types.VideoRecord], str | float | None]
    text: Callable[[Any], str] = str

    def sort_key(self, record: types.VideoRecord) -> str | float:
        """Ignore capitals and put unknown values first, without the cost of formatting, e.g. 0 for no date."""

        value = self.value(record)
        return value.casefold() if isinstance(value, str) else value or 0


_FIELDS = {
    TITLE_COLUMN: _Field(lambda record: record.meta.identity.title),
    CHANNEL_COLUMN: _Field(lambda record: record.meta.origin.channel),
    PUBLISHED_COLUMN: _Field(lambda record: record.meta.origin.published_at, format_timestamp),
    DOWNLOADED_COLUMN: _Field(
        lambda record: (record.local or record.history).downloaded_at if record.local or record.history else None,
        format_timestamp,
    ),
    DURATION_COLUMN: _Field(lambda record: record.meta.details.duration, format_duration),
    SIZE_COLUMN: _Field(lambda record: record.local.size_bytes if record.local else None, format_size),
    VIEWS_COLUMN: _Field(lambda record: record.meta.details.view_count, format_count),
}


def watched_progress(
    record: types.VideoRecord,
    update: playback.Update | None = None,
    policy: playback.WatchPolicy = playback.WatchPolicy(),
) -> WatchedProgress | None:
    """Apply the shared watched rule to both saved and live progress.

    Example: `watched_progress(record).fraction` feeds sorting and painting.
    """

    previously_downloaded = bool(record.history and record.history.downloaded_at is not None)
    if not record.downloaded and not previously_downloaded and not record.playback and not update:
        return None
    stored = record.playback
    stored_position = stored.position_seconds if stored else 0.0
    live_position = update.position_seconds if update else 0.0
    position = max(stored_position, live_position)
    duration_candidates = (
        update.duration_seconds if update else None,
        stored.duration_seconds if stored else None,
        record.meta.details.duration,
    )
    duration = next((value for value in duration_candidates if value and value > 0), None)
    completed = bool(stored and stored.completed_at is not None) or bool(update and update.completed)
    normalized = playback.make(record.meta.identity.video_id, position, duration, completed, policy=policy)
    completed = normalized.completed
    fraction = playback.fraction(normalized)
    if duration:
        # Whole-percent rounding must not claim the end before it is reached.
        percent = min(round(fraction * 100), 99 if fraction < 1 else 100)
        label = f"{percent}%"
        tooltip = i18n.tr('Watched to {format_duration} of {format_duration2}', format_duration=format_duration(position), format_duration2=format_duration(duration))
    elif position or completed:
        label = i18n.tr('Started')
        tooltip = i18n.tr('Watched to {format_duration}; duration unavailable', format_duration=format_duration(position))
    else:
        label = "0%"
        tooltip = i18n.tr('Not watched yet')
    if completed:
        label = f"✓ {label}" if duration else i18n.tr('✓ Watched')
        marked = (
            i18n.tr('Marked watched {format_timestamp}', format_timestamp=format_timestamp(stored.completed_at))
            if stored and stored.completed_at is not None
            else i18n.tr('Watched: more than {percent:g}% reached or mpv reported the end', percent=policy.percent)
        )
        tooltip = f"{tooltip}\n{marked}"
    return WatchedProgress(fraction, label, tooltip, completed, position > 0 or completed)


def accepts_view(
    record: types.VideoRecord,
    watched: WatchedProgress | None,
    view: views.VideoView,
    issue: str | None | object = _UNCHECKED,
    pipeline: progress.Update | None = None,
) -> bool:
    """Apply one smart-view strategy without coupling it to Qt widgets.

    Example: `accepts_view(record, watched, views.VideoView.CONTINUE)` detects partial viewing.
    """

    if view is views.VideoView.ALL:
        return True
    if view is views.VideoView.ON_DEVICE:
        return record.downloaded
    if view is views.VideoView.AVAILABLE:
        return not record.downloaded
    if view is views.VideoView.REMOVED:
        return record.removed
    if view is views.VideoView.PIPELINE:
        return progress.active(pipeline)
    if view is views.VideoView.ISSUES:
        resolved = library_artifacts.pipeline_issue(record) if issue is _UNCHECKED else issue
        return bool(record.download_error or (resolved and not progress.unfinished(pipeline)))
    if not watched:
        return False
    if view is views.VideoView.WATCHED:
        return watched.completed
    if view is views.VideoView.CONTINUE:
        return watched.started and not watched.completed
    if view is views.VideoView.UNWATCHED:
        return not watched.started
    return True


def record_progress(
    record: types.VideoRecord,
    issue: str | None | object = _UNCHECKED,
) -> progress.Update:
    """Represent durable catalog state through the shared progress vocabulary.

    Example: `record_progress(downloaded).stage` is `Stage.READY`.
    """

    video_id = record.meta.identity.video_id
    error = record.download_error or (library_artifacts.pipeline_issue(record) if issue is _UNCHECKED else issue)
    if error:
        return progress.make(video_id, progress.Stage.FAILED, 0.0, error)
    if record.downloaded:
        return progress.make(video_id, progress.Stage.READY, 1.0)
    if record.removed:
        return progress.make(video_id, progress.Stage.REMOVED)
    live_status = record.meta.details.live_status
    if live_status == "is_live":
        return progress.make(video_id, progress.Stage.LIVE)
    if live_status == "is_upcoming":
        return progress.make(video_id, progress.Stage.UPCOMING)
    if live_status == "post_live":
        return progress.make(video_id, progress.Stage.POST_LIVE)
    if live_status == types.LIVE_UNKNOWN:
        return progress.make(video_id, progress.Stage.LIVE_UNKNOWN)
    return progress.make(video_id, progress.Stage.AVAILABLE)


class VideoTableModel(QtCore.QAbstractTableModel):
    """Expose typed catalog records as a sortable, read-only Qt table.

    Example: `model.record(index.row())` returns the selected video.
    """

    facets_changed = QtCore.Signal()

    _columns = (
        (i18n.mark('Pipeline'), 230),
        (i18n.mark('Watched'), 120),
        (i18n.mark('Title'), 420),
        (i18n.mark('Channel'), 190),
        (i18n.mark('Published'), 145),
        (i18n.mark('Downloaded'), 145),
        (i18n.mark('Duration'), 85),
        (i18n.mark('Size'), 90),
        (i18n.mark('Views'), 90),
    )

    def __init__(self) -> None:
        super().__init__()
        self._records: list[types.VideoRecord] = []
        self._row_by_id: dict[str, int] = {}
        self._issues: dict[str, str | None] = {}
        self._durable_progress: dict[str, progress.Update] = {}
        self._progress: dict[str, progress.Update] = {}
        self._watched: dict[str, playback.Update] = {}
        self._watched_views: dict[str, WatchedProgress | None] = {}
        self._watch_policy = playback.WatchPolicy()

    def set_records(
        self,
        records: list[types.VideoRecord],
        issues: dict[str, str | None] | None = None,
        *,
        watch_policy: playback.WatchPolicy | None = None,
    ) -> None:
        """Replace table contents in one reset for reliable proxy filtering.

        Example: `model.set_records(db.videos())` after a check.
        """

        self.beginResetModel()
        if watch_policy is not None:
            self._watch_policy = watch_policy
        self._records = records
        self._row_by_id = {
            record.meta.identity.video_id: row
            for row, record in enumerate(records)
        }
        self._issues = (
            issues
            if issues is not None
            else {
                record.meta.identity.video_id: library_artifacts.pipeline_issue(record)
                for record in records
            }
        )
        self._durable_progress = {
            record.meta.identity.video_id: record_progress(
                record,
                self._issues.get(record.meta.identity.video_id),
            )
            for record in records
        }
        video_ids = self._row_by_id.keys()
        self._progress = {
            video_id: update
            for video_id, update in self._progress.items()
            if video_id in video_ids and progress.unfinished(update)
        }
        self._watched = {
            video_id: update
            for video_id, update in self._watched.items()
            if video_id in video_ids
        }
        self._watched_views = {
            record.meta.identity.video_id: watched_progress(
                record,
                self._watched.get(record.meta.identity.video_id),
                self._watch_policy,
            )
            for record in records
        }
        self.endResetModel()

    def record(self, row: int) -> types.VideoRecord | None:
        """Return the catalog object behind a valid model row.

        Example: `record = model.record(source_index.row())`.
        """

        return self._records[row] if 0 <= row < len(self._records) else None

    def set_progress(self, update: progress.Update) -> None:
        """Store an ephemeral pipeline update and repaint its visible row.

        Example: `model.set_progress(update)` advances one video's bar.
        """

        was_active = progress.active(self._progress.get(update.video_id))
        self._progress[update.video_id] = update
        row = self._row_by_id.get(update.video_id)
        if row is not None:
            cell = self.index(row, PIPELINE_COLUMN)
            roles = [QtCore.Qt.ItemDataRole.DisplayRole, PROGRESS_ROLE, SORT_ROLE]
            self.dataChanged.emit(cell, cell, roles)
            if was_active != progress.active(update):
                self.facets_changed.emit()

    def set_watched_progress(self, update: playback.Update) -> bool:
        """Repaint live progress and report the first transition into Watched.

        Example: a `True` result lets the activity trace announce completion once.
        """

        self._watched[update.video_id] = update
        row = self._row_by_id.get(update.video_id)
        if row is not None:
            prev = self._watched_views.get(update.video_id)
            current = watched_progress(self._records[row], update, self._watch_policy)
            self._watched_views[update.video_id] = current
            cell = self.index(row, WATCHED_COLUMN)
            roles = [QtCore.Qt.ItemDataRole.DisplayRole, WATCHED_ROLE, SORT_ROLE]
            self.dataChanged.emit(cell, cell, roles)
            self.facets_changed.emit()
            return bool(current and current.completed and not (prev and prev.completed))
        return False

    def progress_at(self, row: int) -> progress.Update | None:
        """Return live progress or the durable fallback for a table row.

        Example: `model.progress_at(0)` supplies the progress delegate.
        """

        record = self.record(row)
        if not record:
            return None
        video_id = record.meta.identity.video_id
        update = self._progress.get(video_id) or self._durable_progress.get(video_id)
        return pipeline_text.status(update, self.problem_at(row))

    def problem_at(self, row: int) -> problems.Problem | None:
        """Explain why a row is not ready, e.g. a failed download or damaged subtitles."""

        record = self._records[row]
        error = record.download_error or self.issue_at(row)
        return problems.explain(error, record.meta.identity.title) if error else None

    def issue_at(self, row: int) -> str | None:
        """Return cached artifact health without touching the filesystem.

        Example: smart views call `model.issue_at(row)` during filtering.
        """

        record = self.record(row)
        return self.issue_for(record.meta.identity.video_id) if record else None

    def issue_for(self, video_id: str) -> str | None:
        """Resolve cached health for action wording by stable YouTube ID.

        Example: `model.issue_for(video_id)` decides whether Repair is shown.
        """

        return self._issues.get(video_id)

    def set_issue(self, video_id: str, issue: str | None) -> None:
        """Reconcile one row after an explicit file-stamp health check.

        Example: selecting a row refreshes externally edited subtitle state.
        """

        if self._issues.get(video_id) == issue:
            return
        row = self._row_by_id.get(video_id)
        if row is None:
            return
        self._issues[video_id] = issue
        self._durable_progress[video_id] = record_progress(self._records[row], issue)
        cell = self.index(row, PIPELINE_COLUMN)
        roles = [QtCore.Qt.ItemDataRole.DisplayRole, PROGRESS_ROLE, SORT_ROLE]
        self.dataChanged.emit(cell, cell, roles)
        self.facets_changed.emit()

    def watched_at(self, row: int) -> WatchedProgress | None:
        """Return merged durable and live progress for one downloaded row.

        Example: `model.watched_at(0)` supplies the watched-bar delegate.
        """

        record = self.record(row)
        if not record:
            return None
        return self._watched_views.get(record.meta.identity.video_id)

    def title_for(self, video_id: str) -> str:
        """Resolve a progress event's video title for global status wording.

        Example: `model.title_for(update.video_id)` labels the status bar.
        """

        row = self._row_by_id.get(video_id)
        return self._records[row].meta.identity.title if row is not None else video_id

    def row_for(self, video_id: str) -> int | None:
        """Resolve a stable YouTube ID to its source row in constant time.

        Example: selection restoration calls `model.row_for(video_id)`.
        """

        return self._row_by_id.get(video_id)

    def rowCount(self, parent: QtCore.QModelIndex = QtCore.QModelIndex()) -> int:
        """Return only top-level video rows.

        Example: Qt calls `rowCount()` while laying out the table.
        """

        return 0 if parent.isValid() else len(self._records)

    def columnCount(self, parent: QtCore.QModelIndex = QtCore.QModelIndex()) -> int:
        """Return the stable number of video fields shown by the table.

        Example: Qt calls `columnCount()` for the header.
        """

        return 0 if parent.isValid() else len(self._columns)

    def headerData(
        self,
        section: int,
        orientation: QtCore.Qt.Orientation,
        role: int = QtCore.Qt.ItemDataRole.DisplayRole,
    ) -> Any:
        """Provide horizontal field names and readable default widths.

        Example: Qt requests `headerData(0, Horizontal)`.
        """

        if orientation == QtCore.Qt.Orientation.Horizontal and role == QtCore.Qt.ItemDataRole.DisplayRole:
            return i18n.tr(self._columns[section][0])
        if orientation == QtCore.Qt.Orientation.Horizontal and role == QtCore.Qt.ItemDataRole.SizeHintRole:
            return QtCore.QSize(self._columns[section][1], 34)
        if (
            orientation == QtCore.Qt.Orientation.Horizontal
            and section == PIPELINE_COLUMN
            and role == QtCore.Qt.ItemDataRole.ToolTipRole
        ):
            return i18n.tr('Preparing · Download · Audio · Speech-to-text · Translation · Final files')
        if (
            orientation == QtCore.Qt.Orientation.Horizontal
            and section == WATCHED_COLUMN
            and role == QtCore.Qt.ItemDataRole.ToolTipRole
        ):
            return i18n.tr('Furthest observed position; 100% requires mpv to reach end-of-file')
        return None

    def data(self, index: QtCore.QModelIndex, role: int = QtCore.Qt.ItemDataRole.DisplayRole) -> Any:
        """Render, sort, color, and expose one nested video record field.

        Example: Qt requests `data(index, DisplayRole)` for a cell.
        """

        if not index.isValid():
            return None
        record = self._records[index.row()]
        if role == QtCore.Qt.ItemDataRole.UserRole:
            return record
        if role == PROGRESS_ROLE:
            return self.progress_at(index.row())
        if role == WATCHED_ROLE:
            return self.watched_at(index.row())
        column = index.column()
        if role in {QtCore.Qt.ItemDataRole.DisplayRole, SORT_ROLE}:
            if column == PIPELINE_COLUMN:
                update = self.progress_at(index.row())
                if not update:
                    return None
                if role == QtCore.Qt.ItemDataRole.DisplayRole:
                    return pipeline_text.caption(update)
                return progress.overall_fraction(update)
            if column == WATCHED_COLUMN:
                watched = self.watched_at(index.row())
                if role == QtCore.Qt.ItemDataRole.DisplayRole:
                    return watched.label if watched else "—"
                return watched.fraction if watched else -1.0
            field = _FIELDS[column]
            return field.sort_key(record) if role == SORT_ROLE else field.text(field.value(record))
        if role == QtCore.Qt.ItemDataRole.ToolTipRole:
            if column == PIPELINE_COLUMN and record.removed:
                return i18n.tr('Video and yields removed {format_timestamp}; history retained', format_timestamp=format_timestamp(record.history.removed_at))
            if column == DOWNLOADED_COLUMN and record.history:
                text = i18n.tr('Last downloaded {format_timestamp}', format_timestamp=format_timestamp(record.history.downloaded_at))
                if record.history.removed_at is not None:
                    text += i18n.tr(' · Last removed {format_timestamp}', format_timestamp=format_timestamp(record.history.removed_at))
                return text
            if column == PIPELINE_COLUMN and (update := self.progress_at(index.row())):
                return pipeline_text.tooltip(update, self.problem_at(index.row()), self._progress.get(update.video_id))
            if column == WATCHED_COLUMN and (watched := self.watched_at(index.row())):
                return watched.tooltip
            update = self.progress_at(index.row())
            busy = progress.unfinished(update)
            if not busy and (problem := self.problem_at(index.row())):
                return problem.tooltip()
            return record.meta.identity.title
        if role == QtCore.Qt.ItemDataRole.TextAlignmentRole and column in {
            DURATION_COLUMN,
            SIZE_COLUMN,
            VIEWS_COLUMN,
        }:
            return int(QtCore.Qt.AlignmentFlag.AlignRight | QtCore.Qt.AlignmentFlag.AlignVCenter)
        return None


class VideoFilterModel(QtCore.QSortFilterProxyModel):
    """Compose search and one task-oriented smart view with stable sorting.

    Example: `proxy.set_view(views.VideoView.CONTINUE)` shows partial viewing.
    """

    criteria_changed = QtCore.Signal()

    def __init__(self) -> None:
        super().__init__()
        self._search = ""
        self._view = views.VideoView.ALL
        self._channel_ids: frozenset[int] | None = None
        self._added_only = False
        self.setSortRole(SORT_ROLE)
        self.setDynamicSortFilter(True)

    def set_search(self, text: str) -> None:
        """Update the case-insensitive free-text table filter.

        Example: `proxy.set_search(search_box.text())`.
        """

        search = text.strip().casefold()
        if search == self._search:
            return
        self.beginFilterChange()
        self._search = search
        self.endFilterChange(QtCore.QSortFilterProxyModel.Direction.Rows)
        self.criteria_changed.emit()

    @property
    def view(self) -> views.VideoView:
        """Expose the active smart view for persistence and filter-bar state.

        Example: `proxy.view is views.VideoView.ALL` identifies an unfiltered catalog.
        """

        return self._view

    def set_view(self, view: views.VideoView) -> None:
        """Replace the active smart view while retaining search and sorting.

        Example: `proxy.set_view(views.VideoView.AVAILABLE)` shows remote-only rows.
        """

        if view is self._view:
            return
        self.beginFilterChange()
        self._view = view
        self.endFilterChange(QtCore.QSortFilterProxyModel.Direction.Rows)
        self.criteria_changed.emit()

    def set_channels(self, channel_ids: frozenset[int] | None, *, added_only: bool = False) -> None:
        """Scope the resident catalog to subscriptions without reloading SQL.

        Example: `proxy.set_channels(frozenset({7, 8}))` combines two channels.
        """

        if channel_ids == self._channel_ids and added_only == self._added_only:
            return
        self.beginFilterChange()
        self._channel_ids = channel_ids
        self._added_only = added_only
        self.endFilterChange(QtCore.QSortFilterProxyModel.Direction.Rows)
        self.criteria_changed.emit()

    def facet_counts(self) -> dict[views.VideoView, int]:
        """Count every smart view within the current channel and search scope.

        Example: the filter bar uses `facet_counts()[views.VideoView.CONTINUE]`.
        """

        counts = {spec.view: 0 for spec in views.VIDEO_VIEWS}
        model = self.sourceModel()
        if not isinstance(model, VideoTableModel):
            return counts
        for row in range(model.rowCount()):
            record = model.record(row)
            if not record or not self._matches_scope(record) or not self._matches_search(record):
                continue
            watched = model.watched_at(row)
            update = model.progress_at(row)
            # Missing subtitles are no problem yet while this video still waits for its transcription.
            issue = None if progress.unfinished(update) else model.issue_at(row)
            counts[views.VideoView.ALL] += 1
            availability = views.VideoView.ON_DEVICE if record.downloaded else views.VideoView.AVAILABLE
            counts[availability] += 1
            counts[views.VideoView.REMOVED] += int(record.removed)
            counts[views.VideoView.PIPELINE] += int(progress.active(update))
            counts[views.VideoView.ISSUES] += int(bool(record.download_error or issue))
            if watched:
                if watched.completed:
                    counts[views.VideoView.WATCHED] += 1
                elif watched.started:
                    counts[views.VideoView.CONTINUE] += 1
                else:
                    counts[views.VideoView.UNWATCHED] += 1
        return counts

    def filterAcceptsRow(self, source_row: int, source_parent: QtCore.QModelIndex) -> bool:
        """Match search text against title, channel, and YouTube ID.

        Example: Qt calls this for each candidate source row.
        """

        model = self.sourceModel()
        if not isinstance(model, VideoTableModel):
            return True
        record = model.record(source_row)
        if not record:
            return False
        if not self._matches_scope(record) or not self._matches_search(record):
            return False
        if self._view is views.VideoView.ALL:
            return True
        watched = model.watched_at(source_row)
        issue = model.issue_at(source_row)
        pipeline = model.progress_at(source_row)
        return accepts_view(record, watched, self._view, issue, pipeline)

    def _matches_scope(self, record: types.VideoRecord) -> bool:
        """Apply the sidebar's subscription scope against an in-memory record.

        Example: `None` accepts all videos; an empty set accepts none.
        """

        if self._added_only:
            return record.manually_added
        return self._channel_ids is None or record.subscription_id in self._channel_ids

    def _matches_search(self, record: types.VideoRecord) -> bool:
        """Match one record against normalized title, channel, or YouTube ID text.

        Example: facet counts call this before evaluating every smart view.
        """

        if not self._search:
            return True
        ident = record.meta.identity
        haystack = " ".join((ident.title, record.meta.origin.channel, ident.video_id)).casefold()
        return self._search in haystack
