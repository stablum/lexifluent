"""Edit account profiles and choose inference providers in the AI providers tab."""

import html
import sqlite3

from PySide6 import QtCore
from PySide6 import QtGui
from PySide6 import QtWidgets

from lexifluent import ai_profiles
from lexifluent import cfg
from lexifluent import i18n
from lexifluent import library_settings
from lexifluent import library_whisper


# Allowances checked against these provider pages on 2026-12-07.
_GUIDE = {
    ai_profiles.Provider.OPENAI: (
        i18n.mark("Uses OpenAI API billing. Eligible accounts that opt in to share API traffic can receive daily "
                  "tokens with a positive API balance."),
        "https://help.openai.com/en/articles/10306912-sharing-feedback-evaluation-and-fine-tuning-data-and-api-inputs-and-outputs-with-openai",
    ),
    ai_profiles.Provider.FREEMODEL: (
        i18n.mark("Free includes 1 million tokens every 30 days. Verify through Telegram to create an API key. "
                  "No card required."),
        "https://freemodel.in/docs/free-plan",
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
        browser.document().setDefaultStyleSheet("a { color: #8fc7ff; }")
        intro = i18n.tr("Select a provider name for current plan details. Each profile needs a key from its provider.")
        note = i18n.tr("Use text-to-speech profiles in Practice → Configure voices.")
        rows = [f"<p>{html.escape(intro)}</p>"]
        for provider, spec in ai_profiles.SPECS.items():
            description, url = _GUIDE[provider]
            roles = ((i18n.tr("Translation, review, and practice"), spec.text_model),
                     (i18n.tr("Transcription"), spec.speech_model),
                     (i18n.tr("Text to speech"), spec.tts_model))
            models = "<br>".join(html.escape(f"{role} ({model})") for role, model in roles if model)
            rows.append(f'<p><b><a href="{html.escape(url)}">{html.escape(spec.label)}</a></b><br>'
                        f'{models}<br>{html.escape(i18n.tr(description))}</p>')
        rows.append(f"<p>{html.escape(note)}</p>")
        browser.setHtml("".join(rows))
        buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        layout = QtWidgets.QVBoxLayout(self)
        layout.addWidget(browser)
        layout.addWidget(buttons)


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
        for label, fn in (
            (i18n.tr("Add profile…"), lambda: self._edit_profile(add=True)),
            (i18n.tr("Edit profile…"), self._edit_profile),
            (i18n.tr("Remove profile"), self._remove_profile),
        ):
            button = QtWidgets.QPushButton(label)
            button.clicked.connect(fn)
            actions.addWidget(button)
        actions.addStretch()
        buttons = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.StandardButton.Save | QtWidgets.QDialogButtonBox.StandardButton.Cancel,
        )
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(lambda: self._load(ai_profiles.load(self._db)))
        saved = QtWidgets.QGroupBox(i18n.tr("Saved provider profiles"))
        saved.setProperty("providerSection", True)
        saved_layout = QtWidgets.QVBoxLayout(saved)
        saved_layout.addWidget(self._list)
        saved_layout.addLayout(actions)
        content = QtWidgets.QWidget()
        sections = QtWidgets.QVBoxLayout(content)
        sections.setContentsMargins(0, 0, 0, 0)
        sections.addWidget(active)
        sections.addWidget(saved, 1)
        scope = i18n.tr("Provider profiles and selections apply to all language pairs.")
        privacy = i18n.tr(
            "Hosted Whisper uploads extracted audio. Text providers receive subtitle and practice text. "
            "The system credential store protects saved API keys."
        )
        notice = QtWidgets.QLabel(f"{scope}\n{privacy}")
        notice.setWordWrap(True)
        notice.setObjectName("settingsNote")
        sections.addWidget(notice)
        scroll = QtWidgets.QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
        scroll.setWidget(content)
        layout = library_settings.page_layout(self)
        layout.addWidget(scroll, 1)
        layout.addWidget(buttons)
        self._load(ai_profiles.load(self._db))
        self._speech.currentIndexChanged.connect(self._sync_models)
        self._text.currentIndexChanged.connect(self._sync_models)

    def _load(self, settings: ai_profiles.Settings) -> None:
        """Restore the shared selection and clear draft keys, e.g. after Cancel."""

        self._saved = settings
        self._profiles = {profile.id: profile for profile in settings.profiles}
        self._keys: dict[str, str] = {}
        self._model.setCurrentText(settings.local_model)
        self._device.setCurrentIndex(self._device.findData(settings.local_device))
        self._populate(settings.text_id, settings.speech_id)

    def showEvent(self, event: QtGui.QShowEvent) -> None:
        """Refresh an idle form if profiles were saved in another language pair."""

        super().showEvent(event)
        if self.values()[0] == self._saved:
            current = ai_profiles.load(self._db)
            if current != self._saved:
                self._load(current)

    def _save(self) -> None:
        """Publish the active settings and keep the draft available if saving fails."""

        settings, keys = self.values()
        current = ai_profiles.load(self._db)
        if settings == self._saved:
            if current != self._saved:
                self._load(current)
            return
        title = i18n.tr("Could not save AI profiles")
        if current != self._saved:
            QtWidgets.QMessageBox.warning(self, title, i18n.tr(
                "AI providers changed in another language pair. Choose Cancel to load the latest settings, "
                "then make your changes again.",
            ))
            return
        if not library_whisper.confirm_change(self, current, settings):
            return
        try:
            ai_profiles.save(self._db, settings, keys)
        except (OSError, RuntimeError, sqlite3.Error) as exc:
            QtWidgets.QMessageBox.warning(self, title, str(exc))
            return
        self._keys.clear()
        self._saved = settings
        ai_profiles.use_library_settings(settings)
        self.saved.emit()
        if settings.text != current.text:
            self.text_changed.emit()

    def _active_section(self) -> QtWidgets.QGroupBox:
        """Build the role selectors and the settings for the active transcription method."""

        self._text = QtWidgets.QComboBox()
        self._speech = QtWidgets.QComboBox()
        self._model = QtWidgets.QComboBox()
        self._model.addItems(cfg.MODEL_CHOICES)
        self._device = QtWidgets.QComboBox()
        if cfg.whisper_device() == "cuda":
            self._device.addItem("NVIDIA CUDA", "cuda")
        self._device.addItem("CPU", "cpu")
        self._speech_model = QtWidgets.QLabel()
        self._text_model = QtWidgets.QLabel()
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
        return active

    def _manage_models(self) -> None:
        """Manage the shared cache even when a hosted provider is selected."""

        library_whisper.ModelDialog(self._db, self._pipeline_busy, self).exec()

    def _sync_models(self) -> None:
        """Show the active model for each role and reveal local controls for Local Whisper."""

        speech = self._profiles.get(self._speech.currentData())
        text = self._profiles.get(self._text.currentData())
        self._speech_model.setText(speech.spec.speech_model if speech else "")
        self._text_model.setText(text.spec.text_model if text else cfg.DEFAULT_OPENAI_TRANSLATION_MODEL)
        self._form.setRowVisible(self._speech_model, speech is not None)
        self._form.setRowVisible(self._model, speech is None)
        self._form.setRowVisible(self._device, speech is None)

    def _populate(self, text_id: str, speech_id: str, selected: str = "") -> None:
        """Rebuild choices after editing while preserving valid active selections."""

        self._text.clear()
        self._text.addItem(i18n.tr("OpenAI from environment"), "")
        self._speech.clear()
        self._speech.addItem(i18n.tr("Local Whisper"), "")
        self._list.clear()
        for profile in self._profiles.values():
            label = f"{profile.name} · {profile.spec.label}"
            if profile.spec.text_model:
                self._text.addItem(label, profile.id)
            if profile.spec.speech_model:
                self._speech.addItem(label, profile.id)
            self._list.addItem(label)
            if profile.id == selected:
                self._list.setCurrentRow(self._list.count() - 1)
        if self._list.count() and self._list.currentRow() < 0:
            self._list.setCurrentRow(0)
        self._text.setCurrentIndex(max(0, self._text.findData(text_id)))
        self._speech.setCurrentIndex(max(0, self._speech.findData(speech_id)))
        self._sync_models()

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
                                        self._device.currentData())
        keys = {p.credential: self._keys[p.credential] for p in settings.profiles if p.credential in self._keys}
        return settings, keys


class _ProfileDialog(QtWidgets.QDialog):
    """Enter an account once, then reuse it for the provider's available models."""

    def __init__(self, profile: ai_profiles.Profile | None, parent: QtWidgets.QWidget) -> None:
        """Show the provider's model and only the credential fields it needs."""

        super().__init__(parent)
        self.setWindowTitle(i18n.tr("Provider profile"))
        self._previous = profile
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
        self._form.addRow(i18n.tr("Text to speech"), self._tts_model)
        self._form.addRow(i18n.tr("Cloudflare account ID"), self._account)
        self._form.addRow(i18n.tr("API key"), self._key)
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
        for label, model in ((self._speech_model, spec.speech_model), (self._text_model, spec.text_model),
                             (self._tts_model, spec.tts_model)):
            label.setText(model)
            self._form.setRowVisible(label, bool(model))
        self._form.setRowVisible(self._account, provider == ai_profiles.Provider.CLOUDFLARE)
        reuse = self._previous is not None and self._previous.provider == provider
        self._key.setPlaceholderText(i18n.tr("Leave blank to keep the saved key") if reuse else "")

    def values(self) -> tuple[ai_profiles.Profile, str]:
        """Validate one profile and return its new key separately from its metadata."""

        key = self._key.text().strip()
        profile = ai_profiles.Profile.edited(
            self._name.text(), ai_profiles.Provider(self._provider.currentData()), self._account.text(), key,
            previous=self._previous,
        )
        return profile, key
