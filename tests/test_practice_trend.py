"""Check the smoothed practice trend on small synthetic histories.

Example: `python -m unittest tests.test_practice_trend` needs neither a catalog nor a window.
"""

from datetime import date, timedelta
import itertools
import unittest

from lexifluent import practice_score
from lexifluent import practice_tracks
from lexifluent import practice_trend

_START = date(2026, 11, 2)


def _day(offset: int, score: float, answers: int = 20, modes: int = 4) -> practice_score.DayScore:
    """Build a day with equal practice types, e.g. 80 answers spread over four of them."""

    tracks = itertools.islice(practice_tracks.Track, modes)
    parts = [practice_score.ModeScore(track=track, score=score, answers=answers) for track in tracks]
    return practice_score.DayScore(day=_START + timedelta(days=offset), score=score, answers=answers * modes, modes=parts)


class TrendTests(unittest.TestCase):
    """Cover the promises made to the learner, e.g. a week off is bridged and one lucky answer changes little."""

    def _levels(self, *history: practice_score.DayScore) -> list[float]:
        """Return only the curve heights, e.g. to compare two histories day by day."""

        return [level for _, level in practice_trend.smooth(list(history))]

    def test_needs_two_practice_days(self) -> None:
        """A single day has no trend, e.g. after the first round."""

        self.assertEqual(practice_trend.smooth([]), [])
        self.assertEqual(practice_trend.smooth([_day(0, .7)]), [])

    def test_steady_scores_and_breaks_stay_level(self) -> None:
        """Every calendar day gets a value, e.g. ten days off between equal scores stay on the same line."""

        curve = practice_trend.smooth([_day(0, .6), _day(1, .6), _day(12, .6)])
        self.assertEqual([day for day, _ in curve], [_START + timedelta(days=t) for t in range(13)])
        for _, level in curve:
            self.assertAlmostEqual(level, .6)

    def test_break_is_bridged_between_its_sides(self) -> None:
        """Interpolate a gap without overshooting, e.g. from 40% before a holiday to 70% after it."""

        levels = self._levels(*(_day(t, .4) for t in range(8)), *(_day(t, .7) for t in range(20, 28)))
        gap = levels[7:21]
        self.assertEqual(gap, sorted(gap))
        self.assertGreater(gap[0], .35)
        self.assertLess(gap[-1], .75)

    def test_zigzag_is_smoothed_but_progress_is_kept(self) -> None:
        """Remove the daily noise and keep the slow rise, e.g. from 40% to 80% over 40 days."""

        scores = [.4 + .01 * t + (.1 if t % 2 else -.1) for t in range(41)]
        levels = self._levels(*(_day(t, score) for t, score in enumerate(scores)))
        steps = [abs(b - a) for a, b in itertools.pairwise(levels)]
        self.assertLess(max(steps), .03)  # The scores themselves jump by about .2 a day.
        self.assertAlmostEqual(levels[10], .5, delta=.04)
        self.assertAlmostEqual(levels[30], .7, delta=.04)

    def test_days_with_few_answers_count_less(self) -> None:
        """Weigh the evidence, e.g. 100% on one answer moves the curve far less than on 80 answers."""

        around = [_day(t, .5) for t in range(11) if t != 5]
        few = self._levels(*sorted([*around, _day(5, 1, answers=1, modes=1)], key=lambda day: day.day))
        many = self._levels(*sorted([*around, _day(5, 1)], key=lambda day: day.day))
        self.assertLess(few[5] - .5, .02)
        self.assertGreater(many[5] - .5, 3 * (few[5] - .5))

    def test_curve_stays_on_the_score_scale(self) -> None:
        """Never draw outside the chart, e.g. when a steep rise ends in perfect days."""

        levels = self._levels(*(_day(t, min(1, .1 * t), answers=200, modes=12) for t in range(14)))
        self.assertGreaterEqual(min(levels), 0)
        self.assertLessEqual(max(levels), 1)


if __name__ == "__main__":
    unittest.main()
