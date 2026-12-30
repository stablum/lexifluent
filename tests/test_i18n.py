"""Check real multilingual widgets, locale formatting and catalog safety.

Example: `python -m unittest tests.test_i18n` uses temporary catalogs and no remote services.
"""

import os
import sys
import tempfile
import unittest
from datetime import date, datetime
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6 import QtCore, QtTest, QtWidgets

from tests import practice_fixtures
from tools import update_translations
from lexifluent import comprehension
from lexifluent import i18n
from lexifluent import language_pairs
from lexifluent import library_db
from lexifluent import library_exercise_settings
from lexifluent import library_gui
from lexifluent import library_locale
from lexifluent import library_practice
from lexifluent import library_practice_activity
from lexifluent import library_service
from lexifluent import library_voice_controls
from lexifluent import library_settings
from lexifluent import library_theme
from lexifluent import practice_activity
from lexifluent import practice_service
from lexifluent import practice_tracks


class CatalogTests(unittest.TestCase):
    """Exercise shipped catalogs rather than mock lookups; e.g. every translated placeholder can actually render."""

    def tearDown(self) -> None:
        """Restore the default for unrelated tests; e.g. English UI expectations remain independent of order."""

        i18n.configure("en")

    def test_every_shipped_message_renders_and_compiled_catalogs_match(self) -> None:
        """Cover all plural forms and date/number formats; e.g. no translated action can raise a missing-field error."""

        source = update_translations.template()
        with mock.patch("sys.argv", ["update_translations.py", "--check"]):
            self.assertEqual(update_translations.main(), 0)
        for code in i18n.LANGUAGES:
            i18n.configure(code)
            for message in source:
                if not message.id:
                    continue
                texts = message.id if isinstance(message.id, tuple) else (message.id,)
                values = {}
                for name, spec, _conversion in update_translations.fields(texts[0]):
                    values[name] = datetime(2026, 11, 17, 14, 30).astimezone() if spec.startswith("%") else 12
                with self.subTest(language=code, source=message.id):
                    if isinstance(message.id, tuple):
                        values.pop("count", None)
                        for count in (0, 1, 2, 1000):
                            self.assertTrue(i18n.nt(*texts, count, ctx=message.context, **values))
                    else:
                        self.assertTrue(i18n.tr(message.id, ctx=message.context, **values))

    def test_fallback_regions_and_literal_interpolation(self) -> None:
        """Preserve user text during interpolation; e.g. a title containing braces is never interpreted again."""

        i18n.configure("fr-FR")
        self.assertEqual(i18n.tr("Practice"), "Entraînement")
        self.assertEqual(i18n.tr("Clear"), "Effacer")
        self.assertEqual(i18n.tr("Clear", ctx="voice style"), "Clair")
        self.assertEqual(i18n.tr("Playing {title}", title="{do not format}"), "Lecture de {do not format}")
        self.assertEqual(i18n.tr("An uncatalogued message"), "An uncatalogued message")
        i18n.configure("xx")
        self.assertEqual(i18n.language(), "en")
        self.assertEqual(i18n.tr("Practice"), "Practice")
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(i18n, "LOCALE_DIR", Path(folder)):
            i18n.configure("it")
            self.assertEqual(i18n.tr("Practice"), "Practice")

    def test_quoted_path_matches_the_captions(self) -> None:
        """Name the tab and button as they are shown, e.g. Esercizi → Configura voci in Italian."""

        for code in i18n.LANGUAGES:
            i18n.configure(code)
            button = i18n.tr("Configure voices…").rstrip("… \u00a0")
            with self.subTest(language=code):
                self.assertIn(f"{i18n.tr('Practice')} → {button}",
                              i18n.tr("Use text-to-speech profiles in Practice → Configure voices."))

    def test_plural_rules_and_localized_values(self) -> None:
        """Check differences that English-only tests miss; e.g. French zero is singular and Italian groups with a dot."""

        singular, plural = "{count:,} video", "{count:,} videos"
        i18n.configure("fr")
        self.assertEqual(i18n.nt(singular, plural, 0), "0 vidéo")
        self.assertEqual(i18n.nt(singular, plural, 2), "2 vidéos")
        self.assertEqual(i18n.number(1234.5, ",.1f"), "1\u202f234,5")
        self.assertEqual(i18n.number(.375, ".1%"), "37,5\u00a0%")
        self.assertIn("novembre", i18n.date_text(datetime(2026, 11, 17), "%d %B %Y"))
        i18n.configure("it")
        self.assertEqual(i18n.number(1234.5, ",.1f"), "1.234,5")
        i18n.configure("nl")
        self.assertEqual(i18n.nt(singular, plural, 0), "0 video's")
        for code, one, many in (("de-DE", "1 Video", "1.000 Videos"),
                                ("es-ES", "1 vídeo", "1.000 vídeos")):
            with self.subTest(language=code):
                i18n.configure(code)
                self.assertEqual(i18n.nt(singular, plural, 1), one)
                self.assertEqual(i18n.nt(singular, plural, 1000), many)


class WidgetTests(unittest.TestCase):
    """Build actual Qt controls in every language; e.g. source identities still select the same exercise direction."""

    @classmethod
    def setUpClass(cls) -> None:
        """Share one Qt event loop; e.g. translated native button captions require QApplication."""

        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        cls.app.setQuitOnLastWindowClosed(False)

    def setUp(self) -> None:
        """Use isolated learner data; e.g. changing UI language cannot mutate the user's practice history."""

        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.db = library_db.LibraryDb(Path(folder.name) / "catalog.sqlite3")
        self.db.initialize()
        practice_fixtures.seed(self.db)
        self.addCleanup(library_locale.install, self.app, "en")

    def test_settings_and_practice_navigation_in_all_languages(self) -> None:
        """Check localized navigation and native captions; e.g. Spanish UI retains stable exercise IDs."""

        expected = {"en": ("Settings", "Reading comprehension", "Save"),
                    "nl": ("Instellingen", "Leesbegrip", "Opslaan"),
                    "fr": ("Paramètres", "Compréhension écrite", "Enregistrer"),
                    "it": ("Impostazioni", "Comprensione scritta", "Salva"),
                    "de": ("Einstellungen", "Leseverstehen", "Speichern"),
                    "es": ("Ajustes", "Comprensión lectora", "Guardar")}
        self.assertEqual(expected.keys(), i18n.LANGUAGES.keys())
        values = library_settings.SettingsValues(4, "", True, False, 50, "")
        engine = practice_service.PracticeService(self.db, practice_fixtures.FakeGenerator())
        for code, (heading, comprehension_label, save) in expected.items():
            with self.subTest(language=code):
                library_locale.install(self.app, code)
                settings = library_settings.SettingsPage(values._replace(ui_language=code))
                self.assertEqual(i18n.tr("Settings"), heading)
                selector = settings.findChild(QtWidgets.QComboBox, "uiLanguage")
                self.assertEqual(selector.currentData(), code)
                self.assertEqual(settings.values().ui_language, code)
                choices = {selector.itemData(idx): selector.itemText(idx) for idx in range(selector.count())}
                self.assertEqual(choices, i18n.LANGUAGES)
                buttons = settings.findChild(QtWidgets.QDialogButtonBox)
                caption = buttons.button(QtWidgets.QDialogButtonBox.StandardButton.Save).text().replace("&", "")
                self.assertEqual(caption, save)
                dialog = library_practice.PracticeView(SimpleNamespace(db=self.db), engine=engine)
                dialog.setAttribute(QtCore.Qt.WidgetAttribute.WA_DeleteOnClose)
                self.assertEqual(dialog._tabs.tabText(library_practice.Page.READ_COMPREHENSION).splitlines()[0], comprehension_label)
                self.assertEqual(comprehension.Direction.READ.value, "read")
                self.assertEqual(practice_tracks.Track.READ_COMPREHENSION.settings_key, "comprehension:read_options")
                genre = dialog._comprehension[comprehension.Direction.READ]._view.options.fields["genre"]
                self.assertEqual(genre.currentData(), "mixed")
                for progress in dialog._comprehension_progress.values():
                    progress.refresh()  # Stable English table identities must still find their localized views.
                dialog.close()
                settings.deleteLater()
                self.app.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete)

    @mock.patch("lexifluent.library_voice_controls.listening_voices.catalog", return_value={"voices": [], "controls": []})
    def test_translated_voice_presets_keep_their_action_identity(self, _catalog) -> None:
        """Click every style in a non-English UI; e.g. translated Clear still selects the original sound recipe."""

        library_locale.install(self.app, "fr")
        editor = library_voice_controls.VoiceEditor("es")
        for button in editor._quick.findChildren(QtWidgets.QPushButton):
            button.click()
        editor.deleteLater()

    def test_activity_and_dictation_labels_follow_the_course(self) -> None:
        """Use Spanish and French names and directions in the Italian interface."""

        library_locale.install(self.app, 'it')
        pair = language_pairs.LanguagePair.parse('es-fr')
        self.assertEqual(practice_tracks.Track.LISTENING.label_for(pair, compact=True), 'Dettato in spagnolo')
        self.assertIn('francese → spagnolo', practice_tracks.Track.SENTENCE_TO_LEARNING.label_for(pair))
        row = practice_activity.Day(day=date(2026, 12, 15), answers=3, words=2, to_reference=2, sentence_to_learning=1)
        tooltip = library_practice_activity._day_tooltip(row, pair)
        self.assertIn('spagnolo → francese: 2', tooltip)
        self.assertIn('francese → spagnolo: 1', tooltip)

    def test_font_size_is_shared_and_reversible(self) -> None:
        """Save a larger size, e.g. keep a pending edit in another language pair."""

        current = library_settings.SettingsValues(4, "", True, False, 50, "")
        page = library_settings.SettingsPage(current)
        self.addCleanup(page.deleteLater)
        self.addCleanup(library_theme.apply_size, library_theme.BASE_SIZE)
        library_theme.style_widget(page, library_theme.STYLE)
        field = page.findChild(QtWidgets.QSpinBox, "uiFontSize")
        field.ensurePolished()
        self.assertEqual(field.font().pointSize(), 10)
        field.setValue(20)
        self.assertEqual(field.font().pointSize(), 10)
        window = mock.Mock()
        window._service.db = self.db
        window._app_db = self.db
        window._service.apply_retention.return_value = 0
        library_gui.LibraryWindow._save_settings(window, page.values(), current)
        self.assertEqual(field.font().pointSize(), 20)
        self.assertEqual(library_theme.saved_size(library_db.LibraryDb(self.db.path)), 20)
        page.load(page.values())
        page.refresh_shared("en", False, 14)
        self.assertEqual(field.value(), 14)
        field.setValue(17)
        page.refresh_shared("en", False, 16)
        self.assertEqual(field.value(), 17)
        page.load(page.saved_values)
        self.assertEqual(field.value(), 16)
        field.setValue(5)
        library_gui.LibraryWindow._save_settings(window, page.values(), page.saved_values)
        self.assertEqual(field.font().pointSize(), 5)
        self.assertEqual(library_theme.saved_size(library_db.LibraryDb(self.db.path)), 5)
        library_theme.apply_size(10)
        self.assertEqual(field.font().pointSize(), 10)

    @mock.patch("lexifluent.library_settings.startup.is_enabled", return_value=False)
    def test_font_size_shortcuts_with_settings_focused(self, _startup) -> None:
        """Exercise actual View shortcuts while preserving unfinished Settings edits."""

        self.db.set_setting(library_theme.FONT_SIZE_KEY, 6)
        self.db.set_setting(library_theme.EXERCISE_SCALE_KEY, 80)
        library_theme.apply_size(6, exercise_scale=80)
        self.addCleanup(library_theme.apply_size, 10, exercise_scale=100)
        service = library_service.LibraryService(self.db.path.parent, {"python": Path(sys.executable)})
        window = library_gui.LibraryWindow(service, app_settings=(self.db, service.out_dir))
        self.addCleanup(self.app.sendPostedEvents, None, QtCore.QEvent.Type.DeferredDelete)
        self.addCleanup(window.deleteLater)
        self.addCleanup(window._prepare_to_quit)
        window._show_settings()
        window.show()
        window.activateWindow()
        page = window._settings
        font = page.findChild(QtWidgets.QSpinBox, "uiFontSize")
        speed = page.findChild(QtWidgets.QSpinBox, "mpvSpeedPercent")
        speed.setValue(95)
        font.setFocus()
        self.app.processEvents()

        ctrl = QtCore.Qt.KeyboardModifier.ControlModifier
        keys = QtCore.Qt.Key
        for key, size in ((keys.Key_Minus, 5), (keys.Key_Minus, 5), (keys.Key_Equal, 6), (keys.Key_Plus, 7)):
            QtTest.QTest.keyClick(font, key, ctrl)
            self.assertEqual((font.value(), font.font().pointSize()), (size, size))
        font.setValue(12)
        QtTest.QTest.keyClick(font, keys.Key_Plus, ctrl)
        self.assertEqual((font.value(), font.font().pointSize()), (12, 8))
        self.assertEqual((page.saved_values.ui_font_size, speed.value()), (8, 95))
        self.assertEqual(library_theme.saved_size(library_db.LibraryDb(self.db.path)), 8)
        self.assertEqual(library_theme.saved_exercise_scale(self.db), 80)
        self.assertEqual(self.app.property("exerciseScale"), 80)

    def test_exercise_scale_is_scoped_shared_and_reversible(self) -> None:
        """Shrink and double actual answer controls without changing navigation or discarding a typed draft."""

        self.addCleanup(library_theme.apply_size, 10, exercise_scale=100)
        settings = library_exercise_settings.ExerciseSettingsPage(self.db, self.db)
        engine = practice_service.PracticeService(self.db, practice_fixtures.FakeGenerator())
        practice = library_practice.PracticeView(SimpleNamespace(db=self.db), engine=engine)
        self.addCleanup(practice.deleteLater)
        self.addCleanup(settings.deleteLater)
        library_theme.style_widget(practice, library_theme.STYLE)
        library_theme.style_widget(settings, library_theme.STYLE)
        field = settings.findChild(QtWidgets.QSpinBox, "exerciseScale")
        quiz = practice._panels[library_practice.Page.WORD_TO_REFERENCE]
        choice = quiz.findChild(QtWidgets.QPushButton, "practiceChoice")
        editor = practice._panels[library_practice.Page.SENTENCE_TO_LEARNING]._view.card.editor
        passage = practice._panels[library_practice.Page.READ_COMPREHENSION]._view.source.browser
        nav = practice._nav.findChild(QtWidgets.QPushButton, "practicePageButton")
        for widget in (choice, editor, passage, nav, field):
            widget.ensurePolished()
        editor.setPlainText("Een conceptantwoord.")
        initial = choice.minimumHeight(), editor.minimumHeight()
        field.setValue(25)
        settings.save()
        self.assertEqual(library_theme.saved_exercise_scale(library_db.LibraryDb(self.db.path)), 25)
        self.assertEqual((choice.font().pointSize(), editor.font().pointSize(), passage.font().pointSize()), (8, 8, 8))
        self.assertLess(choice.minimumHeight(), initial[0])
        self.assertLess(editor.minimumHeight(), initial[1])
        self.assertEqual((nav.font().pointSize(), field.font().pointSize()), (10, 10))
        self.assertEqual(editor.toPlainText(), "Een conceptantwoord.")

        field.setValue(200)
        settings.save()
        self.assertEqual(library_theme.saved_exercise_scale(library_db.LibraryDb(self.db.path)), 200)
        self.assertEqual((choice.font().pointSize(), editor.font().pointSize(), passage.font().pointSize()), (24, 24, 24))
        self.assertGreater(choice.minimumHeight(), initial[0])
        self.assertEqual((nav.font().pointSize(), field.font().pointSize()), (10, 10))

        other = library_exercise_settings.ExerciseSettingsPage(self.db, self.db)
        self.addCleanup(other.deleteLater)
        self.assertEqual(other.findChild(QtWidgets.QSpinBox, "exerciseScale").value(), 200)
        library_theme.apply_size(10, exercise_scale=100)
        self.assertEqual((choice.minimumHeight(), editor.minimumHeight()), initial)
        self.assertEqual(choice.font().pointSize(), 12)

    @mock.patch("lexifluent.library_window_actions.QtWidgets.QMessageBox.information")
    @mock.patch("lexifluent.library_settings.startup.is_enabled", return_value=False)
    def test_saving_language_persists_without_restarting_work(self, _startup, notice) -> None:
        """Follow the real settings save path; e.g. Italian survives a fresh catalog connection and updates open controls."""

        service = library_service.LibraryService(self.db.path.parent, {"python": Path(sys.executable)})
        window = library_gui.LibraryWindow(service, app_settings=(self.db, service.out_dir))
        self.addCleanup(self.app.sendPostedEvents, None, QtCore.QEvent.Type.DeferredDelete)
        self.addCleanup(window.deleteLater)
        self.addCleanup(window._prepare_to_quit)
        window._show_settings()
        engine = practice_service.PracticeService(self.db, practice_fixtures.FakeGenerator())
        practice = library_practice.PracticeView(SimpleNamespace(db=self.db), engine=engine)
        self.addCleanup(practice.deleteLater)
        editor = practice._panels[library_practice.Page.SENTENCE_TO_LEARNING]._view.card.editor
        editor.setPlainText("Settings")
        page = window._settings
        field = page.findChild(QtWidgets.QComboBox, "uiLanguage")
        field.setCurrentIndex(field.findData("it"))
        save = page.findChild(QtWidgets.QDialogButtonBox).button(QtWidgets.QDialogButtonBox.StandardButton.Save)
        save.click()
        self.assertEqual(window._workspace_tabs.tabText(window._workspace_tabs.currentIndex()), "Impostazioni")
        self.app.processEvents()
        self.assertEqual(save.text().replace("&", ""), "Salva")
        self.assertIn(i18n.tr("Interface language"), [label.text() for label in page.findChildren(QtWidgets.QLabel)])
        reopened = library_db.LibraryDb(self.db.path)
        self.assertEqual(reopened.setting("ui_language", "en"), "it")
        self.assertEqual(i18n.language(), "it")
        self.assertEqual(editor.toPlainText(), "Settings")
        idx = library_practice.Page.READ_COMPREHENSION
        self.assertEqual(practice._tabs.tabText(idx).splitlines()[0], "Comprensione scritta")
        notice.assert_not_called()
        library_locale.switch(self.app, "en")
        self.app.processEvents()
        self.assertEqual(save.text().replace("&", ""), "Save")


if __name__ == "__main__":
    unittest.main()
