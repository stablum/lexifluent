"""Check Whisper storage controls using temporary files, e.g. a shared large checkpoint."""

import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6 import QtWidgets

from lexifluent import library_workers
from lexifluent import ai_profiles, cfg, library_ai_settings, library_whisper, whisper_local


class ModelTests(unittest.TestCase):
    """Keep downloads and removals explicit, including across language pairs."""

    @classmethod
    def setUpClass(cls):
        """Create one Qt application for interactive controls, e.g. the selection table."""

        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    def setUp(self):
        """Isolate all file operations and provider preferences from the user's cache."""

        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(mock.patch.object(whisper_local, "whisper_cache_root", return_value=self.root))
        self.enterContext(mock.patch.dict(cfg.WHISPER_BYTES, {"medium": 4, "large-v3": 5, "turbo": 6}))
        self.db = mock.Mock()
        self.db.setting.return_value = "{}"
        self.question = self.enterContext(mock.patch.object(QtWidgets.QMessageBox, "question"))
        self.warning = self.enterContext(mock.patch.object(QtWidgets.QMessageBox, "warning"))
        self.buttons = QtWidgets.QMessageBox.StandardButton

    def test_inventory_and_removal(self):
        """Count aliases once, block active and busy removal, then remove only the confirmed file."""

        turbo = self.root / "large-v3-turbo.pt"
        medium = self.root / "medium.pt"
        large = self.root / "large-v3.pt"
        turbo.write_bytes(b"123456")
        medium.write_bytes(b"1234")
        large.write_bytes(b"1")
        self.assertEqual(whisper_local.model_path("large"), large)
        busy = mock.Mock(return_value=False)
        dialog = library_whisper.ModelDialog(self.db, busy)
        self.addCleanup(dialog.deleteLater)
        table = dialog._table
        rows = {table.topLevelItem(i).text(0): table.topLevelItem(i) for i in range(table.topLevelItemCount())}
        self.assertEqual(len(rows), len(cfg.WHISPER_BYTES))
        self.assertIn("11 B", dialog._total.text())
        self.assertEqual(rows["large-v3 / large"].text(3), "Incomplete")
        self.assertEqual(rows["tiny"].text(3), "Not downloaded")
        self.assertEqual(rows["medium"].text(3), "Downloaded")
        table.setCurrentItem(rows["turbo"])
        self.assertFalse(dialog._remove.isEnabled())
        table.setCurrentItem(rows["medium"])
        self.question.return_value = self.buttons.No
        dialog._remove.click()
        self.assertTrue(medium.exists())
        self.question.return_value = self.buttons.Yes
        busy.return_value = True
        dialog._remove.click()
        self.warning.assert_called_once()
        self.assertTrue(medium.exists())
        busy.return_value = False
        table.setCurrentItem(table.topLevelItem(list(rows).index("medium")))
        dialog._remove.click()
        self.assertFalse(medium.exists())
        self.assertIn("7 B", dialog._total.text())
        self.assertTrue(turbo.exists() and large.exists())

    def test_warning_precedes_selection_change(self):
        """Cancel an uncached choice, save it explicitly, and skip warnings for cached models."""

        page = library_ai_settings.ProfilesPage(self.db)
        self.addCleanup(page.deleteLater)
        page._speech._model.setCurrentText("medium")
        self.question.return_value = self.buttons.Cancel
        with mock.patch.object(ai_profiles, "save") as save, mock.patch.object(ai_profiles, "use_library_settings"):
            page._save()
            save.assert_not_called()
            self.assertIn('cancelled', page._feedback.text())
            self.assertIn("medium", self.question.call_args.args[2])
            self.assertIn("4 B", self.question.call_args.args[2])
            self.question.return_value = self.buttons.Save
            page._save()
            self.assertTrue(library_workers.Pool.UTILITY.pool().waitForDone(5000))
            self.app.processEvents()
            save.assert_called_once()
            self.assertFalse(whisper_local.model_path("medium").exists())
            self.db.setting.return_value = '{"local_model":"medium"}'
            self.question.reset_mock()
            whisper_local.model_path("turbo").write_bytes(b"123456")
            page._speech._model.setCurrentText("turbo")
            page._save()
            self.assertTrue(library_workers.Pool.UTILITY.pool().waitForDone(5000))
            self.app.processEvents()
            self.question.assert_not_called()
            self.assertEqual(save.call_count, 2)
