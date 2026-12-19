"""Edit account profiles and choose inference providers in the AI providers tab."""

import html
import sqlite3
import threading

from PySide6 import QtCore
from PySide6 import QtGui
from PySide6 import QtWidgets

from lexifluent import ai_profiles
from lexifluent import ai_probe
from lexifluent import cfg
from lexifluent import i18n
from lexifluent import library_theme
from lexifluent import ai_models, library_ai_models
from lexifluent import library_settings
from lexifluent import library_workers


# Allowances checked against these provider pages on 2026-12-07.
_GUIDE = {
    ai_profiles.Provider.OPENAI: (
        i18n.mark("Uses OpenAI API billing. Eligible accounts that opt in to share API traffic can receive daily "
                  "tokens with a positive API balance."),
        "https://help.openai.com/en/articles/10306912-sharing-feedback-evaluation-and-fine-tuning-data-and-api-inputs-and-outputs-with-openai",
    ),
    ai_profiles.Provider.CLAUDE: (
        i18n.mark("Install Claude Code and run claude auth login with your paid Claude plan. "
                  "Haiku uses the plan's usage limits."),
        "https://support.claude.com/en/articles/15036540-use-the-claude-agent-sdk-with-your-claude-plan",
    ),
    ai_profiles.Provider.FREEMODEL: (
        i18n.mark("Free includes 1 million tokens every 30 days. Verify through Telegram to create an API key. "
                  "No card required."),
        "https://freemodel.in/docs/free-plan",
    ),
    ai_profiles.Provider.OPENROUTER: (
        i18n.mark("Free variants need no credit purchase. Other models may require funding or charge per request."),
        "https://openrouter.ai/collections/free-models/",
    ),
    ai_profiles.Provider.GROQ: (
        i18n.mark("No card required on Free. Published daily limits include up to 200,000 Qwen tokens and "
                  "8 hours of Whisper audio. Shorter rate limits also apply."),
        "https://console.groq.com/docs/rate-limits",
    ),
    ai_profiles.Provider.CLOUDFLARE: (
        i18n.mark("No card required on Workers Free. Text and transcription share 10,000 Neurons each day. "
                  "The allowance resets at 00:00 UTC. Use your account ID and a Workers AI API token."),
        "https://developers.cloudflare.com/workers-ai/platform/pricing/",
    ),
    ai_profiles.Provider.SPEECHIFY: (
        i18n.mark("No card required on Free. The monthly balance covers about 333,000 characters with Simba 3.5."),
        "https://speechify.ai/pricing",
    ),
    ai_profiles.Provider.CARTESIA: (
        i18n.mark("Free for personal use with 20,000 credits per month, about 27 minutes of Sonic 3.6. "
                  "Commercial use requires a paid plan."),
        "https://www.cartesia.ai/pricing",
    ),
}


class _ProviderGuide(QtWidgets.QDialog):
    """Compare supported jobs and provider plans without leaving an in-progress profile."""

    def __init__(self, parent: QtWidgets.QWidget) -> None:
        """Show provider details and links, e.g. open the current Groq rate limits."""

        super().__init__(parent)
        title = i18n.tr("Compare cloud providers")
        self.setWindowTitle(title)
        self.resize(625, 520)
        browser = QtWidgets.QTextBrowser()
        browser.setObjectName("providerGuide")
        browser.setAccessibleName(title)
        browser.setOpenExternalLinks(True)
        browser.document().setDocumentMargin(10)
        intro = i18n.tr("Select a provider name for current plan details. Each profile needs a key from its provider.")
        note = i18n.tr("Use text-to-speech profiles in Practice → Configure voices.")
        rows = [f"<p>{html.escape(intro)}</p>"]
        for provider, spec in ai_profiles.SPECS.items():
            description, url = _GUIDE[provider]
            roles = ((i18n.tr("Translation, review, and practice"), spec.text_model),
                     (i18n.tr("Transcription"), spec.speech_model),
                     (i18n.tr("Text to speech"), spec.tts_model))
            models = "<br>".join(html.escape(f"{role} ({model})") for role, model in roles if model)
            rows.append(f'<p><b><a href="{html.escape(url)}" style="color:#8fc7ff">{html.escape(spec.label)}</a></b><br>'
                        f'{models}<br>{html.escape(i18n.tr(description))}</p>')
        rows.append(f"<p>{html.escape(note)}</p>")
        library_theme.rich_text(browser, "".join(rows))
        buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        layout = QtWidgets.QVBoxLayout(self)
        layout.addWidget(browser)
        layout.addWidget(buttons)


# Each language pair has its own form but all publish to the same credential store.
_SAVE_LOCK = threading.Lock()


class ProfilesPage(QtWidgets.QWidget):
    """Stage app-wide AI settings, for example assigning a profile to transcription."""

    saved = QtCore.Signal()
    text_changed = QtCore.Signal()

    def __init__(self, db, parent: QtWidgets.QWidget | None = None, *, pipeline_busy=None) -> None:
        """Build a form whose pending account edits survive navigating to other tabs."""

        super().__init__(parent)
        self._db = db
        self._pipeline_busy = pipeline_busy
        active = self._active_section()
        self._list = QtWidgets.QListWidget()
        self._list.setMinimumHeight(140)
        self._list.itemDoubleClicked.connect(lambda _item: self._edit_profile())
        actions = QtWidgets.QHBoxLayout()
        add = QtWidgets.QPushButton(i18n.tr("Add profile…"))
        add.clicked.connect(lambda: self._edit_profile(add=True))
        actions.addWidget(add)
        self._profile_actions = []
        for label, fn in (
            (i18n.tr("Edit profile…"), self._edit_profile),
            (i18n.tr("Remove profile"), self._remove_profile),
        ):
            button = QtWidgets.QPushButton(label)
            button.clicked.connect(fn)
            actions.addWidget(button)
            self._profile_actions.append(button)
        actions.addStretch()
        buttons = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.StandardButton.Save | QtWidgets.QDialogButtonBox.StandardButton.Cancel,
        )
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self._reload)
        saved = QtWidgets.QGroupBox(i18n.tr("Saved provider profiles"))
        saved.setProperty("providerSection", True)
        saved_layout = QtWidgets.QVBoxLayout(saved)
        saved_layout.addWidget(self._list)
        saved_layout.addLayout(actions)
        content = QtWidgets.QWidget()
        sections = QtWidgets.QVBoxLayout(content)
        sections.setContentsMargins(0, 0, 0, 0)
        sections.addWidget(active)
        sections.addWidget(saved)
        scope = i18n.tr("Provider profiles and selections apply to all language pairs.")
        privacy = i18n.tr(
            "Hosted Whisper uploads extracted audio. Text providers receive subtitle and practice text. "
            "The system credential store protects saved API keys."
        )
        notice = QtWidgets.QLabel(f"{scope}\n{privacy}")
        notice.setWordWrap(True)
        notice.setObjectName("settingsNote")
        sections.addWidget(notice)
        sections.addStretch()
        scroll = QtWidgets.QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
        scroll.setWidget(content)
        layout = library_settings.page_layout(self)
        layout.addWidget(scroll, 1)
        self._editor = content
        self._buttons = buttons
        self._feedback = library_theme.save_label()
        footer = QtWidgets.QHBoxLayout()
        self._test = QtWidgets.QPushButton(i18n.tr("Test provider…"))
        self._test.clicked.connect(self._test_provider)
        footer.addWidget(self._test)
        footer.addWidget(self._feedback, 1)
        footer.addWidget(buttons)
        layout.addLayout(footer)
        self._saving = False
        self._first_show = True
        self._load(ai_profiles.load(self._db))
        self._speech.currentIndexChanged.connect(self._sync_models)
        self._text.currentIndexChanged.connect(self._primary_changed)
        self._fallbacks.changed.connect(self._draft_changed)
        for choice in (self._text, self._speech, self._model, self._device):
            choice.currentIndexChanged.connect(self._draft_changed)

    def _load(self, settings: ai_profiles.Settings, *, only_changes: bool = False) -> None:
        """Restore the shared selection and clear draft keys, e.g. after Cancel."""

        try:
            has_key = bool(ai_profiles.environment_key(cfg.DEFAULT_OPENAI_ENV_FILE))
        except (OSError, UnicodeError):
            # A broken optional .env must never block configuring another provider.
            has_key = False
        if only_changes and settings == self._saved and has_key == self._has_key:
            return
        self._has_key = has_key
        self._saved = settings
        self._profiles = {profile.id: profile for profile in settings.profiles}
        self._keys: dict[str, str] = {}
        self._model.setCurrentText(settings.local_model)
        self._device.setCurrentIndex(self._device.findData(settings.local_device))
        self._populate(settings.text_id, settings.speech_id, order=settings.fallback_ids)

    def showEvent(self, event: QtGui.QShowEvent) -> None:
        """Refresh an idle form if profiles were saved in another language pair."""

        super().showEvent(event)
        if self._first_show:
            self._first_show = False
            return
        if not self._saving and self.values()[0] == self._saved:
            self._reload(only_changes=True)

    def _reload(self, *, only_changes: bool = False) -> None:
        """Keep the editor accessible when a catalog read fails, e.g. on Cancel."""

        try:
            self._load(ai_profiles.load(self._db), only_changes=only_changes)
        except (OSError, RuntimeError, sqlite3.Error, ValueError, TypeError) as exc:
            self._notice(f"{i18n.tr('Could not open AI providers.')} {exc}", "error")

    def _notice(self, message: str, state: str = "info") -> None:
        """Keep feedback next to Save even when the editor is scrolled to the bottom."""

        self._saving = state == "saving"
        self._editor.setEnabled(not self._saving)
        self._buttons.setEnabled(not self._saving)
        self._test.setEnabled(not self._saving)
        library_theme.feedback(self._feedback, message, state)

    def _draft_changed(self) -> None:
        """Replace a previous confirmation as soon as the user edits another setting."""

        if not self._saving:
            dirty = self.values()[0] != self._saved
            self._notice(i18n.tr("Unsaved changes") if dirty else "")

    def _test_provider(self) -> None:
        """Test the current form, e.g. verify a replacement key before committing it."""

        settings, keys = self.values()
        choices = ai_probe.targets(settings, self._has_key)
        if not choices:
            self._notice(i18n.tr("Add a provider profile before running a test."), "error")
            return
        dialog = _TestDialog(choices, keys, self)
        dialog.exec()
        dialog.deleteLater()

    def _save(self) -> None:
        """Serialize vault writes off the GUI thread while keeping the draft intact."""

        if self._saving:
            return
        settings, keys = self.values()
        previous = self._saved
        if settings == previous:
            self._notice(i18n.tr("No changes to save."))
            return
        from lexifluent import library_whisper

        if not library_whisper.confirm_change(self, previous, settings):
            self._notice(i18n.tr("Save cancelled. Changes are still unsaved."))
            return

        db = self._db

        def persist(_report):
            """Recheck the shared revision after waiting for another window to finish."""

            with _SAVE_LOCK:
                if ai_profiles.load(db) != previous:
                    raise RuntimeError(i18n.tr(
                        "AI providers changed in another language pair. Choose Cancel to load the latest settings, "
                        "then make your changes again.",
                    ))
                ai_profiles.save(db, settings, keys)
            return settings

        self._notice(i18n.tr("Saving AI settings…"), "saving")
        task = library_workers.BackgroundTask(persist)
        task.signals.finished.connect(self._saved_ok)
        task.signals.failed.connect(self._save_failed)
        QtCore.QThreadPool.globalInstance().start(task)

    @QtCore.Slot(object)
    def _saved_ok(self, settings: ai_profiles.Settings) -> None:
        """Publish the new choices only once the vault and catalog writes both succeeded."""

        previous = self._saved
        self._keys.clear()
        self._saved = settings
        ai_profiles.use_library_settings(settings)
        self._notice(i18n.tr("AI settings saved."), "success")
        self.saved.emit()
        if settings.chain != previous.chain:
            self.text_changed.emit()

    @QtCore.Slot(str, str)
    def _save_failed(self, message: str, _trace: str) -> None:
        """Keep the failed draft editable and the reason visible after dismissing the dialog."""

        title = i18n.tr("Could not save AI profiles")
        self._notice(f"{title}. {message}", "error")
        QtWidgets.QMessageBox.warning(self, title, message)

    def _active_section(self) -> QtWidgets.QGroupBox:
        """Build the role selectors and the settings for the active transcription method."""

        self._text = QtWidgets.QComboBox()
        self._text.setSizeAdjustPolicy(QtWidgets.QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self._fallbacks = library_ai_models.Fallbacks()
        self._speech = QtWidgets.QComboBox()
        self._model = QtWidgets.QComboBox()
        self._model.addItems(cfg.MODEL_CHOICES)
        self._device = QtWidgets.QComboBox()
        if cfg.whisper_device() == "cuda":
            self._device.addItem("NVIDIA CUDA", "cuda")
        self._device.addItem("CPU", "cpu")
        self._speech_model = QtWidgets.QLabel()
        self._text_model = QtWidgets.QLabel()
        self._setup = QtWidgets.QLabel(i18n.tr(
            "Add a profile below or choose an existing one for {role}, then save.",
            role=i18n.tr("Translation, review, and practice"),
        ))
        self._setup.setWordWrap(True)
        active = QtWidgets.QGroupBox(i18n.tr("Active providers"))
        active.setProperty("providerSection", True)
        self._form = QtWidgets.QFormLayout(active)
        self._form.setRowWrapPolicy(QtWidgets.QFormLayout.RowWrapPolicy.WrapLongRows)
        self._form.addRow(i18n.tr("Transcription"), self._speech)
        self._form.addRow(i18n.tr("Transcription model"), self._speech_model)
        self._form.addRow(i18n.tr("Local Whisper model"), self._model)
        self._form.addRow(i18n.tr("Local Whisper device"), self._device)
        manage = QtWidgets.QPushButton(i18n.tr("Manage Whisper models"))
        manage.clicked.connect(self._manage_models)
        self._form.addRow("", manage)
        self._form.addRow(i18n.tr("Translation, review, and practice"), self._text)
        self._form.addRow(i18n.tr("Text model"), self._text_model)
        self._form.addRow(i18n.tr("Text fallbacks"), self._fallbacks)
        self._form.addRow(self._setup)
        return active

    def _manage_models(self) -> None:
        """Manage the shared cache even when a hosted provider is selected."""

        from lexifluent import library_whisper

        library_whisper.ModelDialog(self._db, self._pipeline_busy, self).exec()

    def _sync_models(self) -> None:
        """Show the active model for each role and reveal local controls for Local Whisper."""

        speech = self._profiles.get(self._speech.currentData())
        text = self._profiles.get(self._text.currentData())
        self._speech_model.setText(speech.spec.speech_model if speech else "")
        self._text_model.setText(ai_models.model_label(text) if text else cfg.DEFAULT_OPENAI_TRANSLATION_MODEL)
        needs_setup = text is None and not self._has_key
        self._form.setRowVisible(self._setup, needs_setup)
        self._form.setRowVisible(self._text_model, not needs_setup)
        self._form.setRowVisible(self._fallbacks, text is not None and self._text.count() > 2)
        self._form.setRowVisible(self._speech_model, speech is not None)
        self._form.setRowVisible(self._model, speech is None)
        self._form.setRowVisible(self._device, speech is None)

    def _primary_changed(self) -> None:
        """A newly selected primary must never retry itself as a fallback."""
        key = self._text.currentData()
        self._fallbacks.populate(self._profiles, key, self._fallbacks.ids() if key else ())
        self._sync_models()

    def _populate(self, text_id: str, speech_id: str, selected: str = "", *, order=None) -> None:
        """Rebuild choices after editing while preserving valid active selections."""

        if order is None:
            order = self._fallbacks.ids()
        blocker = QtCore.QSignalBlocker(self._text)
        self._text.clear()
        fallback = i18n.tr("OpenAI from environment") if self._has_key else i18n.tr(ai_profiles.NO_TEXT_PROVIDER)
        self._text.addItem(fallback, "")
        self._speech.clear()
        self._speech.addItem(i18n.tr("Local Whisper"), "")
        self._list.clear()
        self._list.setVisible(bool(self._profiles))
        for button in self._profile_actions:
            button.setVisible(bool(self._profiles))
        for profile in self._profiles.values():
            label = f"{profile.name} · {profile.spec.label}"
            if profile.spec.text_model:
                text_label = f"{label} · {ai_models.model_label(profile)}"
                self._text.addItem(text_label if profile.provider in ai_models.SOURCES else label, profile.id)
            if profile.spec.speech_model:
                self._speech.addItem(label, profile.id)
            self._list.addItem(text_label if profile.spec.text_model else label)
            if profile.id == selected:
                self._list.setCurrentRow(self._list.count() - 1)
        if self._list.count() and self._list.currentRow() < 0:
            self._list.setCurrentRow(0)
        # Promote a configured backup if the primary was removed instead of using a paid environment key.
        if text_id and self._text.findData(text_id) < 0:
            text_id = next((key for key in order if self._text.findData(key) > 0), "")
        self._text.setCurrentIndex(max(0, self._text.findData(text_id)))
        blocker.unblock()
        self._fallbacks.populate(self._profiles, text_id, order if text_id else ())
        self._speech.setCurrentIndex(max(0, self._speech.findData(speech_id)))
        self._sync_models()
        self._draft_changed()

    def _selected(self) -> ai_profiles.Profile | None:
        """Resolve the account behind the selected profile list row."""

        row = self._list.currentRow()
        return tuple(self._profiles.values())[row] if row >= 0 else None

    def _edit_profile(self, *, add: bool = False) -> None:
        """Collect one replacement key without showing a previously saved secret."""

        previous = None if add else self._selected()
        if previous is None and not add:
            return
        dialog = _ProfileDialog(previous, self)
        while dialog.exec() == QtWidgets.QDialog.DialogCode.Accepted:
            try:
                profile, key = dialog.values()
                if any(other.id != profile.id and other.name.casefold() == profile.name.casefold()
                       for other in self._profiles.values()):
                    raise ValueError(i18n.tr("A profile with this name already exists."))
            except ValueError as exc:
                QtWidgets.QMessageBox.warning(self, i18n.tr("Invalid AI profile"), str(exc))
                continue
            self._profiles[profile.id] = profile
            if key:
                self._keys[profile.credential] = key
            self._populate(self._text.currentData(), self._speech.currentData(), profile.id)
            break

    def _remove_profile(self) -> None:
        """Stage a removal and return any affected role to its built-in choice."""

        if profile := self._selected():
            del self._profiles[profile.id]
            self._populate(self._text.currentData(), self._speech.currentData())

    def values(self) -> tuple[ai_profiles.Settings, dict[str, str]]:
        """Return the chosen settings and the pending keys that are still referenced."""

        settings = ai_profiles.Settings(tuple(self._profiles.values()), self._text.currentData(),
                                        self._speech.currentData(), self._model.currentText(),
                                        self._device.currentData(), self._fallbacks.ids())
        keys = {p.credential: self._keys[p.credential] for p in settings.profiles if p.credential in self._keys}
        return settings, keys


class _TestDialog(QtWidgets.QDialog):
    """Run a single explicit check, e.g. transcription with an unsaved Groq profile."""

    def __init__(self, targets: list[ai_probe.Target], keys: dict[str, str], parent):
        """Explain the sample before the user authorizes a request."""

        super().__init__(parent)
        self.setWindowTitle(i18n.tr("Test provider"))
        self._keys = keys
        self._choice = QtWidgets.QComboBox()
        for target in targets:
            self._choice.addItem(target.label, target)
        self._description = QtWidgets.QLabel()
        self._result = QtWidgets.QLabel()
        layout = QtWidgets.QVBoxLayout(self)
        layout.addWidget(self._choice)
        for label in (self._description, self._result):
            label.setWordWrap(True)
            label.setTextFormat(QtCore.Qt.TextFormat.PlainText)
            label.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
            layout.addWidget(label)
        buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        self._run = buttons.addButton(i18n.tr("Run test"), QtWidgets.QDialogButtonBox.ButtonRole.ActionRole)
        self._run.clicked.connect(self._start)
        layout.addWidget(buttons)
        self._choice.currentIndexChanged.connect(self._reset)
        self._reset()
        self.resize(max(480, self.sizeHint().width()), self.fontMetrics().height() * 12)

    def _reset(self) -> None:
        """Discard the last result when switching accounts or roles."""

        self._description.setText(self._choice.currentData().description)
        self._result.clear()

    def _start(self) -> None:
        """Run off the GUI thread with a snapshot of the form's draft credentials."""

        target, keys = self._choice.currentData(), self._keys
        self._choice.setEnabled(False)
        self._run.setEnabled(False)
        library_theme.feedback(self._result, i18n.tr("Testing provider…"), "saving")
        task = library_workers.BackgroundTask(lambda _: target.run(keys))
        task.signals.finished.connect(self._finished)
        task.signals.failed.connect(self._failed)
        QtCore.QThreadPool.globalInstance().start(task)

    @QtCore.Slot(object)
    def _finished(self, message: str) -> None:
        """Show a successful check without marking the profile as saved."""

        self._show_result(i18n.tr("Test passed."), message, "success")

    @QtCore.Slot(str, str)
    def _failed(self, message: str, _trace: str) -> None:
        """Keep diagnostic traces out of the result, e.g. for rejected credentials."""

        self._show_result(i18n.tr("Test failed."), message, "error")

    def _show_result(self, title: str, message: str, state: str) -> None:
        """Keep the result visible and allow another check in the same dialog."""

        library_theme.feedback(self._result, f"{title} {message}", state)
        self._choice.setEnabled(True)
        self._run.setEnabled(True)


class _ProfileDialog(QtWidgets.QDialog):
    """Enter an account once, then reuse it for the provider's available models."""

    def __init__(self, profile: ai_profiles.Profile | None, parent: QtWidgets.QWidget) -> None:
        """Show the provider's model and only the credential fields it needs."""

        super().__init__(parent)
        self.setWindowTitle(i18n.tr("Provider profile"))
        self._previous = profile
        self._picker = library_ai_models.Picker(profile)
        self._name = QtWidgets.QLineEdit(profile.name if profile else "")
        self._provider = QtWidgets.QComboBox()
        for provider, spec in ai_profiles.SPECS.items():
            self._provider.addItem(spec.label, provider)
        if profile:
            self._provider.setCurrentIndex(self._provider.findData(profile.provider))
        self._speech_model = QtWidgets.QLabel()
        self._text_model = QtWidgets.QLabel()
        self._tts_model = QtWidgets.QLabel()
        self._account = QtWidgets.QLineEdit(profile.account_id if profile else "")
        self._key = QtWidgets.QLineEdit()
        self._key.setEchoMode(QtWidgets.QLineEdit.EchoMode.Password)
        guide = QtWidgets.QPushButton(i18n.tr("Compare providers…"))
        guide.setAutoDefault(False)
        guide.setToolTip(i18n.tr("See free allowances, billing, and API key requirements."))
        guide.clicked.connect(_ProviderGuide(self).exec)
        provider_row = QtWidgets.QHBoxLayout()
        provider_row.addWidget(self._provider, 1)
        provider_row.addWidget(guide)
        provider_label = QtWidgets.QLabel(i18n.tr("Provider"))
        provider_label.setBuddy(self._provider)
        self._form = QtWidgets.QFormLayout(self)
        self._form.addRow(i18n.tr("Profile name"), self._name)
        self._form.addRow(provider_label, provider_row)
        self._form.addRow(i18n.tr("Transcription model"), self._speech_model)
        self._form.addRow(i18n.tr("Text model"), self._text_model)
        self._form.addRow(i18n.tr("Text model"), self._picker)
        self._form.addRow(i18n.tr("Text to speech"), self._tts_model)
        self._form.addRow(i18n.tr("Cloudflare account ID"), self._account)
        self._form.addRow(i18n.tr("API key"), self._key)
        self._signin = QtWidgets.QLabel(i18n.tr(_GUIDE[ai_profiles.Provider.CLAUDE][0]))
        self._signin.setWordWrap(True)
        self._form.addRow(self._signin)
        buttons = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.StandardButton.Ok | QtWidgets.QDialogButtonBox.StandardButton.Cancel,
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        self._form.addRow(buttons)
        self._provider.currentIndexChanged.connect(self._sync_provider)
        self._sync_provider()

    def _sync_provider(self) -> None:
        """Display model IDs and prompt for a fresh key when changing providers."""

        provider = ai_profiles.Provider(self._provider.currentData())
        spec = ai_profiles.SPECS[provider]
        self._picker.select(provider)
        self._form.setRowVisible(self._picker, provider in ai_models.SOURCES)
        for label, model in ((self._speech_model, spec.speech_model), (self._text_model, spec.text_model),
                             (self._tts_model, spec.tts_model)):
            label.setText(model)
            self._form.setRowVisible(label, bool(model) and not (label is self._text_model and provider in ai_models.SOURCES))
        self._form.setRowVisible(self._account, provider == ai_profiles.Provider.CLOUDFLARE)
        self._form.setRowVisible(self._key, spec.requires_key)
        self._form.setRowVisible(self._signin, provider == ai_profiles.Provider.CLAUDE)
        reuse = self._previous is not None and self._previous.provider == provider
        self._key.setPlaceholderText(i18n.tr("Leave blank to keep the saved key") if reuse else "")

    def values(self) -> tuple[ai_profiles.Profile, str]:
        """Validate one profile and return its new key separately from its metadata."""

        provider = ai_profiles.Provider(self._provider.currentData())
        key = self._key.text().strip() if ai_profiles.SPECS[provider].requires_key else ""
        profile = ai_profiles.Profile.edited(
            self._name.text(), provider, self._account.text(), key,
            previous=self._previous,
        )
        if provider in ai_models.SOURCES:
            model = self._picker.choice()
            profile = profile._replace(model=model.id, prompt_schema=model.prompt_schema, funding=model.funding)
        return profile, key
