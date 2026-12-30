"""Keep the translated landing pages in step with README.md.

Example: `python -m unittest tests.test_readme` reports a screenshot missing from README.fr.md.
"""

import re
import unittest
from pathlib import Path

from lexifluent import i18n

ROOT = Path(__file__).resolve().parents[1]
FENCE = re.compile(r"^```.*?^```$", re.M | re.S)
TARGET = re.compile(r'\]\(([^)]+)\)|(?:href|src)="([^"]+)"')


def _path(code: str) -> Path:
    """Name the landing page of an interface language, e.g. README.nl.md for Dutch."""

    return ROOT / ("README.md" if code == "en" else f"README.{code}.md")


def _anchors(text: str) -> set[str]:
    """Slug headings as GitHub does, e.g. `## Démarrage rapide` becomes `démarrage-rapide`."""

    headings = re.findall(r"^#+ (.+)$", FENCE.sub("", text), re.M)
    return {re.sub(r"[^\w\- ]", "", heading.lower()).replace(" ", "-") for heading in headings}


class ReadmeTests(unittest.TestCase):
    """Compare structure rather than wording, e.g. a new docs page must be listed in every language."""

    def setUp(self) -> None:
        """Read one page per interface language, so adding a language requires its README."""

        self.pages = {code: _path(code).read_text(encoding="utf-8") for code in i18n.LANGUAGES}

    def _targets(self, code: str) -> list[str]:
        """List link and image targets below the language bar, e.g. docs/install.md#chromebook."""

        body = self.pages[code].split("\n", 3)[3]
        return [link or attr for link, attr in TARGET.findall(body)]

    def test_translations_have_the_same_structure(self) -> None:
        """Catch a change made only in English, e.g. a renamed screenshot or a new install command."""

        def shape(code: str) -> tuple:
            text = self.pages[code]
            levels = re.findall(r"^#+(?= )", FENCE.sub("", text), re.M)
            shared = [target for target in self._targets(code) if not target.startswith("#")]
            return levels, FENCE.findall(text), sorted(shared)  # Word order may swap links in a sentence.

        for code in i18n.LANGUAGES:
            with self.subTest(language=code):
                self.assertEqual(shape(code), shape("en"))

    def test_language_bar_links_every_other_language(self) -> None:
        """Use the names of the interface selector, e.g. Deutsch in bold on the German page."""

        for code, text in self.pages.items():
            names = [f"**{name}**" if other == code else f"[{name}]({_path(other).name})"
                     for other, name in i18n.LANGUAGES.items()]
            with self.subTest(language=code):
                self.assertEqual(text.splitlines()[2], " · ".join(names))

    def test_local_links_resolve(self) -> None:
        """Follow files and headings, e.g. the localized Quick Start anchor on each page."""

        for code in i18n.LANGUAGES:
            for target in self._targets(code):
                if target.startswith("https://"):
                    continue
                name, _, anchor = target.partition("#")
                path = ROOT / name if name else _path(code)
                with self.subTest(language=code, target=target):
                    self.assertTrue(path.is_file())
                    if anchor:
                        self.assertIn(anchor, _anchors(path.read_text(encoding="utf-8")))


if __name__ == "__main__":
    unittest.main()
