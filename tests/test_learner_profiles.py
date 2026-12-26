"""Exercise learner identity across registry upgrades, catalog reuse and restarts."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from lexifluent import language_pairs
from lexifluent import library_db
from lexifluent import practice
from lexifluent import practice_service
from lexifluent import practice_tracks
from lexifluent import yield_files
from tests import practice_fixtures


class LearnerProfiles(unittest.TestCase):
    """Keep upgrade and failure tests isolated, e.g. never touch a live learner's history."""

    def setUp(self) -> None:
        """Start with an empty output root, e.g. before the first profile is named."""

        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.path = self.base / "library/language-pairs.json"
        self.backup = self.path.with_name("language-pairs.pre-profiles.json")
        self.legacy = '{"pairs": ["nl-en", "es-fr"], "active": "es-fr"}\n'

    def test_old_catalogs_survive_upgrade_rename_and_new_siblings(self) -> None:
        """Retain a Dutch grade, Spanish subscription and the active choice across upgrades."""

        original = library_db.LibraryDb.at_root(self.base)
        original.initialize()
        practice_fixtures.seed(original)
        service = practice_service.PracticeService(original, practice_fixtures.FakeGenerator())
        options = practice.RoundOptions(direction=practice.Direction.TO_REFERENCE, count=1)
        session = service.start(options, lambda _: None)
        row = original.practice.current(session)
        original.practice.answer(row["id"], row["correct_idx"], False, 1200)
        spanish_root = self.base / "language-pairs/es-fr"
        spanish = library_db.LibraryDb.at_root(spanish_root)
        spanish.initialize()
        spanish.add_channel("https://www.youtube.com/@example", "Original", False)
        yield_files.atomic_write(self.path, self.legacy)

        registry = language_pairs.Registry(self.base)
        self.assertEqual(registry.active.root(self.base), spanish_root)
        self.assertEqual(registry.label(registry.active), "Spanish · French")
        self.assertEqual(self.path.read_bytes(), self.legacy.encode())
        self.assertFalse(self.backup.exists())
        registry.select(registry.active, "  Léa / 保  ")
        self.assertEqual(self.backup.read_bytes(), self.legacy.encode())
        restored = language_pairs.Registry(self.base)
        self.assertEqual(restored.label(restored.active), "Spanish · French — Léa / 保")
        self.assertEqual(restored.active.root(self.base), spanish_root)
        self.assertEqual(restored.profiles[0].root(self.base), self.base)

        for profile in restored.profiles:
            sibling = restored.next_profile(profile.pair)
            root = sibling.root(self.base)
            self.assertEqual(language_pairs.output_base(root), self.base)
            db = library_db.LibraryDb.at_root(root)
            db.initialize()
            self.assertEqual(db.catalog.profile, sibling)
            self.assertEqual(db.pair, profile.pair)
            self.assertEqual(practice_tracks.for_pair(db.pair), practice_tracks.for_pair(profile.pair))
            self.assertEqual(db.reviews.candidates("to_reference"), [])
            self.assertEqual(db.channels(), [])
            db.set_setting("test_learner", "second")
            restored.select(sibling)
            reopened = language_pairs.Registry(self.base)
            self.assertEqual(reopened.active, sibling)
            self.assertEqual(reopened.label(sibling), f"{profile.pair.label()} (2)")
            first = library_db.LibraryDb.at_root(profile.root(self.base))
            self.assertEqual(first.setting("test_learner", ""), "")

        self.assertEqual(library_db.LibraryDb.at_root(self.base).practice.summary(session)["correct"], 1)
        self.assertEqual(library_db.LibraryDb.at_root(spanish_root).channels()[0].title, "Original")
        self.assertEqual(self.backup.read_bytes(), self.legacy.encode())

    def test_failed_upgrade_leaves_last_good_selection_and_bytes(self) -> None:
        """Simulate a full drive during backup and publication, then retry normally."""

        yield_files.atomic_write(self.path, self.legacy)
        registry = language_pairs.Registry(self.base)
        previous = registry.active
        sibling = registry.next_profile(previous.pair)
        for operation in ("atomic_copy", "atomic_write"):
            with self.subTest(operation=operation), mock.patch.object(yield_files, operation, side_effect=OSError):
                with self.assertRaises(OSError):
                    registry.select(sibling, "Nina")
                self.assertEqual(registry.active, previous)
                self.assertNotIn(sibling, registry.profiles)
                self.assertEqual(self.path.read_bytes(), self.legacy.encode())
        registry.select(sibling, "Nina")
        self.assertEqual(language_pairs.Registry(self.base).active, sibling)
        self.assertEqual(self.backup.read_bytes(), self.legacy.encode())

    def test_bad_registry_is_never_replaced_with_an_empty_one(self) -> None:
        """Reject missing active catalogs and invalid keys, e.g. a partially restored registry."""

        invalid = ["es-fr-2", "../es-fr", "es-fr-0", "nl-en-Ada", "nl-en-01"]
        cases = [{"version": 1, "profiles": {"es-fr": "Ada"}, "active": key} for key in invalid]
        cases.append({"version": 2, "profiles": {"es-fr": "Ada"}, "active": "es-fr"})
        cases.append({"pairs": ["es-fr", None], "active": "es-fr"})
        for case in cases:
            with self.subTest(case=case):
                data = json.dumps(case)
                yield_files.atomic_write(self.path, data)
                with self.assertRaises(ValueError):
                    language_pairs.Registry(self.base)
                self.assertEqual(self.path.read_text(), data)

    def test_labels_follow_each_pair_without_changing_identity(self) -> None:
        """Check blank names, namesakes, and returning to automatic numbering after a rename."""

        registry = language_pairs.Registry(self.base)
        first = registry.active
        other = language_pairs.Profile.parse("en-nl")
        registry.select(other)
        self.assertEqual(registry.label(first), "Dutch · English")
        second = registry.next_profile(first.pair)
        registry.select(second, " ")
        self.assertEqual(registry.label(first), "Dutch · English (1)")
        self.assertEqual(registry.label(second), "Dutch · English (2)")
        self.assertEqual(registry.label(other), "English · Dutch")
        registry.select(first, "Sam")
        self.assertEqual(registry.label(first), "Dutch · English — Sam")
        registry.select(second, "Sam")
        self.assertNotEqual(registry.label(first), registry.label(second))
        registry.select(second, "")
        self.assertEqual(registry.label(second), "Dutch · English (2)")
        self.assertEqual(registry.next_profile(first.pair).number, 3)
        self.assertEqual(language_pairs.Registry(self.base).profiles, (first, other, second))

    def test_extra_dutch_catalog_never_shares_sidecars_or_claims_existing_files(self) -> None:
        """Protect an external movie and a numbered directory missing from the registry."""

        registry = language_pairs.Registry(self.base)
        sibling = registry.next_profile(language_pairs.DEFAULT)
        root = sibling.root(self.base)
        root.mkdir(parents=True)
        self.assertEqual(registry.next_profile(language_pairs.DEFAULT).number, 3)
        movie = self.base / "outside/movie.mkv"
        self.assertEqual(language_pairs.subtitle_base(self.base, movie), movie)
        self.assertEqual(language_pairs.subtitle_base(root, movie).parent, root / "local-subtitles")
        local = root / "videos/movie.mkv"
        self.assertEqual(language_pairs.subtitle_base(root, local), local)
