"""Check Linux login registration without touching the actual user's desktop."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from lexifluent import linux_desktop


class LoginTests(unittest.TestCase):
    """Exercise XDG startup files, e.g. with a relocated config directory."""

    def test_registration(self) -> None:
        """Round-trip paths and remove only the app entry, e.g. after changing libraries."""

        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(linux_desktop, "supported", return_value=True):
            base = Path(tmp)
            root = base / "my 50% library"
            path = base / "autostart/lexifluent.desktop"
            env = dict(XDG_CONFIG_HOME=tmp, UV_PROJECT_ENVIRONMENT=str(base / "managed env"))
            with mock.patch.dict(os.environ, env):
                self.assertFalse(linux_desktop.is_enabled(root))
                linux_desktop.set_enabled(True, root)
                self.assertTrue(linux_desktop.is_enabled(root))
                self.assertFalse(linux_desktop.is_enabled(base))
                entry = path.read_text()
                self.assertIn('launch.sh" "--out-dir"', entry)
                self.assertIn('my 50%% library" "--start-hidden"', entry)
                self.assertIn("managed env", entry)
                self.assertIn("logo.png", entry)  # Login can be enabled without installing shortcuts.
                self.assertIn("Terminal=false", entry)
                path.write_text(entry + "Hidden=true\n")
                self.assertFalse(linux_desktop.is_enabled(root))
                other = path.with_name("other.desktop")
                other.touch()
                linux_desktop.set_enabled(False, root)
                linux_desktop.set_enabled(False, root)
                self.assertFalse(path.exists())
                self.assertTrue(other.exists())
