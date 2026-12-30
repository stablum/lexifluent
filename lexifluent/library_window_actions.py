"""Selection, settings, and download actions for the library window.

Example: `LibraryWindow` mixes these slots into its native Qt shell.
"""

from __future__ import annotations

from PySide6 import QtCore
from PySide6 import QtGui
from PySide6 import QtWidgets

from lexifluent import library_locale
from lexifluent import library_theme
from lexifluent import i18n
from lexifluent import cfg
from lexifluent import library_artifacts
from lexifluent import library_notifications
from lexifluent import library_practice_reminders
from lexifluent import library_problem_view as problem_view
from lexifluent import library_settings
from lexifluent import library_types as types
from lexifluent import library_widgets
from lexifluent import library_workers


class WindowActionsMixin:
    """Keep record selection and user-initiated mutations outside UI construction.

    Example: the Download button invokes `_download_selected()` from this mixin.
    """

    def _add_source(self) -> None:
        """Let the pasted address decide between one video and a subscription, e.g. from the sidebar's Add button."""

        dialog = library_widgets.AddSourceDialog(self)
        if dialog.exec() != QtWidgets.QDialog.DialogCode.Accepted:
            return
        kind, address, download = dialog.values()
        add = self._add_video if kind is library_widgets.SourceKind.VIDEO else self._add_channel
        add(address, download)

    def _add_video(self, video_id: str, download: bool) -> None:
        """Queue just the chosen video, e.g. while another video is transcribing."""

        self._show_library()
        self._filter_key = ("added", None)
        self._clear_filters()
        self._refresh_channels()
        task = library_workers.BackgroundTask(lambda _: self._service.add_video(video_id, download=download))
        self._queue_addition(i18n.tr("Adding {title}…", title=video_id), task)

    def _download_selected(self, *, force_live_check: bool = False) -> None:
        """Download a remote row or repair an incomplete local pipeline.

        Example: a live-row double-click forces a fresh status lookup.
        """

        record = self._selected_record()
        if not record:
            return
        video_id = record.meta.identity.video_id
        job = self._service.db.jobs.get(video_id)
        if job and job.state.waiting:
            self._service.db.jobs.retry_now(video_id, force_live_check=True if force_live_check else None)
            self._continue_video_queue()
            return
        issue = self._service.pipeline_issue(record)
        if record.downloaded and not issue and not record.download_error:
            self._play_selected()
            return

        self._queue_video_task(video_id, types.PipelineKind.DOWNLOAD, force_live_check=force_live_check)

    def _activate_video(self, index: QtCore.QModelIndex) -> None:
        """Play, process, or request playback after an already pending pipeline.

        Example: double-clicking Available starts without a confirmation prompt.
        """

        if not index.isValid():
            return
        self._ui.catalog.table.selectRow(index.row())
        record = self._record_from_proxy_index(index)
        if record and self._is_video_pending(record.meta.identity.video_id):
            video_id = record.meta.identity.video_id
            message = i18n.tr('Will play when processing finishes · {title}', title=record.meta.identity.title)
            if video_id not in self._play_after_pipeline:
                self._play_after_pipeline.add(video_id)
                self._ui.trace.append_message(message)
            self.statusBar().showMessage(message, 5_000)
            return
        job = self._service.db.jobs.get(record.meta.identity.video_id) if record else None
        issue = self._service.pipeline_issue(record) if record else None
        recoverable = bool(job and job.state is types.PipelineJobState.INTERRUPTED)
        if record and record.downloaded and not issue and not record.download_error and not recoverable:
            self._play_selected()
        elif record:
            if record.meta.details.live_status in types.LIVE_BLOCKED:
                self._download_selected(force_live_check=True)
            else:
                self._download_selected()

    def _load_settings(self) -> library_settings.SettingsValues:
        """Read the selected catalog's saved preferences for the Settings tab."""

        raw_recent = self._service.db.setting(
            "channel_recent_limit",
            str(cfg.DEFAULT_LIBRARY_CHANNEL_RECENT_LIMIT),
        )
        try:
            recent = int(raw_recent)
        except ValueError:
            recent = cfg.DEFAULT_LIBRARY_CHANNEL_RECENT_LIMIT
        return library_settings.SettingsValues(
            float(self._service.db.setting("check_hours", str(cfg.DEFAULT_LIBRARY_CHECK_HOURS))),
            self._service.db.setting("cookies_from_browser", ""),
            self._service.db.setting(
                "minimize_to_tray",
                str(int(cfg.DEFAULT_LIBRARY_MINIMIZE_TO_TRAY)),
            )
            in {"1", "True", "true"},
            library_settings.startup.is_enabled(self._app_root),
            recent,
            self._service.db.setting("channel_published_after", ""),
            self._service.video_prefs(),
            self._service.db.watch_policy(),
            library_notifications.NotificationPrefs.load(self._service.db),
            playback=self._service.playback_prefs(),
            practice_reminders=library_practice_reminders.ReminderPrefs.load(self._service.db),
            ui_font_size=library_theme.saved_size(self._app_db),
            ui_language=self._app_db.setting("ui_language", "en"),
        )

    def _save_settings(self, values: library_settings.SettingsValues, current: library_settings.SettingsValues) -> bool:
        """Apply changes from the Settings tab and update live scheduling and clients."""

        if values.start_at_login != current.start_at_login and library_settings.startup.supported():
            try:
                library_settings.startup.set_enabled(values.start_at_login, self._app_root)
            except (OSError, RuntimeError) as exc:
                problem_view.warn(self, i18n.tr('Could not update automatic startup'), str(exc))
                return False
        language_changed = values.ui_language != current.ui_language
        cookies_changed = bool(values.cookies_from_browser.strip()) and (
            values.cookies_from_browser.strip() != current.cookies_from_browser.strip()
        )
        self._service.db.set_setting("check_hours", values.check_hours)
        if values.ui_font_size != current.ui_font_size:
            self._app_db.set_setting(library_theme.FONT_SIZE_KEY, values.ui_font_size)
            library_theme.apply_size(values.ui_font_size)
        if language_changed:
            self._app_db.set_setting("ui_language", values.ui_language)
            library_locale.switch(QtWidgets.QApplication.instance(), values.ui_language)
        self._service.db.set_setting("cookies_from_browser", values.cookies_from_browser)
        self._service.db.set_setting("minimize_to_tray", int(values.minimize_to_tray))
        self._service.db.set_setting("channel_recent_limit", values.channel_recent_limit)
        self._service.db.set_setting("channel_published_after", values.channel_published_after)
        self._service.db.set_setting("video_resolution", values.download.resolution)
        self._service.db.set_setting("allow_higher_resolution", int(values.download.allow_higher))
        self._service.db.set_setting("mpv_speed_percent", values.playback.speed_percent)
        self._service.db.set_setting("mpv_seek_seconds", values.playback.seek_seconds)
        self._service.reload_clients()
        self._service.db.set_watch_policy(values.watch)
        values.notifications.save(self._service.db)
        self._notifications.configure(values.notifications)
        values.practice_reminders.save(self._service.db)
        self._notifications.configure_practice(values.practice_reminders)
        self.refresh()
        if cookies_changed:
            released = self._service.db.metadata.reset_attempts()
            if released:
                self._ui.trace.append_message(
                    i18n.tr('Metadata · Retrying {released:,} deferred item(s) with updated browser cookies', released=released)
                )
                self._schedule_metadata_backfill(immediate=True)
        pruned = self._service.apply_retention()
        if pruned:
            self._ui.trace.append_message(i18n.tr('Retention · Removed {pruned:,} dated remote-only video(s)', pruned=pruned))
            self.refresh()
        self._schedule_next()
        return True

    def _adjust_font_size(self, step: int) -> None:
        """Apply and save a one-point shortcut change without saving other edits."""

        current = library_theme.saved_size(self._app_db)
        size = min(library_theme.MAX_SIZE, max(library_theme.MIN_SIZE, current + step))
        if size != current:
            self._app_db.set_setting(library_theme.FONT_SIZE_KEY, size)
            library_theme.apply_size(size)
            if self._settings is not None:
                self._settings.refresh_font_size(size)
        self.statusBar().showMessage(i18n.tr("Interface font size · {size} pt", size=size), 3000)

    @QtCore.Slot(str)
    def _notification_video(self, video_id: str) -> None:
        """Reveal a notified title without triggering a download or playback.

        Example: clicking a balloon title clears stale filters and selects it.
        """

        self._show_library()
        self._filter_key = ("pinned", None)
        self._clear_filters()
        self.refresh()
        if video_id:
            self._restore_video_selection(video_id)

    def _open_selected_url(self) -> None:
        """Open the selected video's canonical YouTube page externally.

        Example: Video -> Open on YouTube invokes this method.
        """

        record = self._selected_record()
        if record:
            QtGui.QDesktopServices.openUrl(QtCore.QUrl(record.meta.identity.url))

    def _mark_watched(self) -> None:
        """Mark the selected entry watched without running playback or changing its position.

        Example: the toolbar, Video menu, and table context menu share this action.
        """

        record = self._selected_record()
        if record is None:
            return
        self._service.db.mark_watched(record.meta.identity.video_id)
        self.refresh()
        message = i18n.tr('Marked watched · {title}', title=record.meta.identity.title)
        self._ui.trace.append_message(message)
        self.statusBar().showMessage(message, 5000)

    def _show_video_context_menu(self, pos: QtCore.QPoint) -> None:
        """Offer the same watched action for the row under the pointer.

        Example: right-clicking a different row targets that video rather than the old selection.
        """

        table = self._ui.catalog.table
        index = table.indexAt(pos)
        if not index.isValid():
            return
        table.selectRow(index.row())
        menu = QtWidgets.QMenu(self)
        menu.addAction(self._watched_action)
        menu.addAction(self._ui.catalog.detail.read)
        record = self._selected_record()
        remove = None
        if record and record.manually_added:
            remove = menu.addAction(i18n.tr("Remove from Added videos"))
        chosen = menu.exec(table.viewport().mapToGlobal(pos))
        if remove is not None and chosen == remove:
            self._service.db.forget_added_video(record.meta.identity.video_id)
            self.refresh()

    def _channel_filter_changed(
        self,
        current: QtWidgets.QListWidgetItem | None,
        previous: QtWidgets.QListWidgetItem | None,
    ) -> None:
        """Filter the resident table for a sidebar library/channel selection.

        Example: Qt passes the new and previous sidebar items.
        """

        del previous
        if current and (key := current.data(QtCore.Qt.ItemDataRole.UserRole)):
            self._filter_key = tuple(key)
            self._apply_channel_scope()
            self._ui.catalog.table.clearSelection()
            self._ui.catalog.detail.set_record(None)
            self._update_actions()

    def _apply_channel_scope(self) -> None:
        """Resolve sidebar navigation using the current subscription snapshot.

        Example: Pinned and Other channels select complementary channel groups.
        """

        kind, channel_id = self._filter_key
        channel_ids = None
        if kind in {"pinned", "unpinned"}:
            pinned = kind == "pinned"
            channel_ids = frozenset(
                channel.channel_id for channel in self._channels_by_id.values()
                if channel.pinned == pinned
            )
        elif kind == "channel" and channel_id is not None:
            channel_ids = frozenset({channel_id})
        self._ui.catalog.proxy.set_channels(channel_ids, added_only=kind == "added")

    def _selection_changed(self) -> None:
        """Update detail text and action availability for the selected row.

        Example: table selection changes invoke `_selection_changed()`.
        """

        record = self._selected_record()
        if record:
            video_id = record.meta.identity.video_id
            issue = self._service.pipeline_issue(record)
            self._ui.catalog.detail.set_record(record, self._service.chapter_set(video_id), issue)
            self._ui.catalog.model.set_issue(video_id, issue)
        else:
            self._ui.catalog.detail.set_record(None)
        self._update_actions()

    def _selected_record(self) -> types.VideoRecord | None:
        """Resolve the current proxy selection back to its catalog record.

        Example: `_selected_record()` powers Download, Play, and Remove.
        """

        rows = self._ui.catalog.table.selectionModel().selectedRows()
        return self._record_from_proxy_index(rows[0]) if rows else None

    def _record_from_proxy_index(self, index: QtCore.QModelIndex) -> types.VideoRecord | None:
        """Map one proxy row to the typed source-model record.

        Example: `_record_from_proxy_index(table.currentIndex())`.
        """

        source = self._ui.catalog.proxy.mapToSource(index)
        return self._ui.catalog.model.record(source.row())

    def _selected_channel(self) -> types.Channel | None:
        """Return the sidebar channel object or None for library filters.

        Example: `_selected_channel()` gates channel menu actions.
        """

        kind, channel_id = self._filter_key
        if kind != "channel" or channel_id is None:
            return None
        channels = getattr(self, "_channels_by_id", {})
        return channels.get(channel_id) or self._service.db.channel(channel_id)

    def _restore_video_selection(self, video_id: str | None) -> None:
        """Restore a previous video selection after a model reset when possible.

        Example: `refresh()` calls `_restore_video_selection(id)`.
        """

        if not video_id:
            self._ui.catalog.detail.set_record(None)
            return
        source_row = self._ui.catalog.model.row_for(video_id)
        if source_row is None:
            return
        source = self._ui.catalog.model.index(source_row, 0)
        proxy = self._ui.catalog.proxy.mapFromSource(source)
        if proxy.isValid():
            self._ui.catalog.table.selectRow(proxy.row())

    def _update_actions(self) -> None:
        """Keep process, playback, removal, and cancellation controls honest.

        Example: a corrupt local SRT enables Repair while active work enables Cancel.
        """

        record = self._selected_record()
        model = getattr(self._ui.catalog, "model", None)
        row = model.row_for(record.meta.identity.video_id) if model and record else None
        watched = model.watched_at(row) if row is not None else None
        self._watched_action.setEnabled(bool(record and not (watched and watched.completed)))
        pending_fn = getattr(self, "_is_video_pending", lambda _video_id: False)
        active_fn = getattr(self, "_is_video_active", lambda _video_id: False)
        issue = None
        if record:
            issue = (
                model.issue_for(record.meta.identity.video_id)
                if model
                else library_artifacts.pipeline_issue(record)
            )
        job = self._service.db.jobs.get(record.meta.identity.video_id) if record else None
        remote = job and not job.fetched and job.state.waiting
        cooldown = self._service.youtube_schedule.retry_at() if remote else 0
        if cooldown:
            job = job.with_cooldown(cooldown)
        recoverable = bool(job and job.state is types.PipelineJobState.INTERRUPTED)
        video_id = record.meta.identity.video_id if record else ""
        pending = bool(record and pending_fn(video_id))
        active = bool(record and active_fn(video_id))
        can_process = bool(
            record
            and not pending
            and (recoverable or not record.downloaded or issue or record.download_error)
        )
        can_play = bool(record and record.downloaded and issue != "video file is missing")
        self._ui.catalog.detail.set_job(pending, job.retry_at if job else None, cooldown=bool(cooldown))
        needs_repair = bool(record and record.downloaded and (issue or record.download_error))
        if active:
            process_text = i18n.tr('●  Processing')
        elif pending:
            process_text = i18n.tr('○  Queued')
        else:
            process_text = i18n.tr('▶  Resume') if recoverable else (i18n.tr('↻  Repair') if needs_repair else i18n.tr('↓  Download'))
        self._ui.header.download.setText(process_text)
        self._ui.header.download.setEnabled(can_process and not cooldown)
        self._ui.header.play.setEnabled(can_play)
        check = self._check_task
        self._ui.header.check.setText(i18n.tr('■  Stop check') if check else i18n.tr('↻  Check now'))
        self._ui.header.check.setEnabled(not (check and check.cancel_requested))
        run = self._controlled_run
        pipeline_active = bool(run and run.progress)
        paused = bool(run and run.task.paused)
        self._ui.header.pause.setVisible(pipeline_active)
        self._ui.header.pause.setText(i18n.tr('▶  Resume') if paused else i18n.tr('Ⅱ  Pause'))
        self._ui.header.pause.setEnabled(pipeline_active)
        self._ui.header.cancel.setVisible(run is not None)
        stoppable = bool(run and not run.task.cancel_requested)
        self._ui.header.cancel.setEnabled(stoppable)
        self._cancel_action.setEnabled(stoppable)
        # Two videos can run at once, so tell which one these buttons reach.
        controlled = model.title_for(run.video_id) if run and run.video_id else ""
        for button in (self._ui.header.pause, self._ui.header.cancel):
            button.setToolTip(controlled)
        self._pause_action.setText(i18n.tr('Resume current pipeline') if paused else i18n.tr('Pause current pipeline'))
        self._pause_action.setEnabled(pipeline_active)
        self._remove_action.setEnabled(self._can_remove(record))
        self._remove_filtered_action.setEnabled(self._cleanup_task is None)
        pin_action = getattr(self, "_pin_channel_action", None)
        if pin_action:
            channel = self._selected_channel()
            pin_action.setEnabled(channel is not None)
            pin_action.setText(i18n.tr('Unpin selected channel') if channel and channel.pinned else i18n.tr('Pin selected channel'))
        if cancel_waiting := getattr(self, "_cancel_waiting_action", None):
            cancel_waiting.setEnabled(bool(job and job.state.waiting and not active))

    def _toggle_channel_pin(self) -> None:
        """Move the selected subscription into or out of quick access.

        Example: Channel -> Pin selected channel updates the starred shelf.
        """

        channel = self._selected_channel()
        if not channel:
            QtWidgets.QMessageBox.information(self, i18n.tr('Pinned channels'), i18n.tr('Select a tracked channel first.'))
            return
        self._service.db.set_channel_pinned(channel.channel_id, not channel.pinned)
        self._refresh_channels()
        self._update_actions()

    def _show_channel_context_menu(self, position: QtCore.QPoint) -> None:
        """Offer direct pinning and subscription controls beside a channel.

        Example: right-clicking a channel exposes Pin without menu hunting.
        """

        widget = self._ui.catalog.channels
        item = widget.itemAt(position)
        if not item or not item.data(QtCore.Qt.ItemDataRole.UserRole):
            return
        widget.setCurrentItem(item)
        channel = self._selected_channel()
        if not channel:
            return
        menu = QtWidgets.QMenu(widget)
        pin = menu.addAction(i18n.tr('Unpin from quick access') if channel.pinned else i18n.tr('Pin to quick access'))
        pin.triggered.connect(self._toggle_channel_pin)
        auto = menu.addAction(
            i18n.tr('Disable automatic download') if channel.auto_download else i18n.tr('Enable automatic download')
        )
        auto.triggered.connect(self._toggle_channel_auto)
        menu.addSeparator()
        if channel.last_error:
            details = menu.addAction(i18n.tr("Technical details"))
            details.triggered.connect(lambda: self.show_trace(channel.last_error, channel.title))
        remove = menu.addAction(i18n.tr('Stop tracking'))
        remove.triggered.connect(self._remove_channel)
        menu.exec(widget.mapToGlobal(position))
