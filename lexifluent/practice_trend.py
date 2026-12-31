"""Estimate the level behind noisy daily scores, e.g. a perfect day with one answer barely lifts the trend.

A Kalman filter runs forward over every calendar day and a Rauch–Tung–Striebel (RTS) smoother runs back, so each day
uses the practice before and after it and days without practice are interpolated.
"""

from datetime import date, timedelta

import numpy as np

from lexifluent import practice_score

# State x = [level, slope]: the level moves by the slope each day. The slope fades by phi, so a long break
# settles down instead of extrapolating the last good or bad week.
_PHI = 0.9
_F = np.array([[1.0, 1.0], [0.0, _PHI]])  # F: transition over one day
# Daily change of the slope on the 0–1 score scale. It is fixed because a fit to a short history gives a flat line;
# a higher value follows the points more closely, but also draws hills into long gaps.
_SLOPE_SD = 0.012
_Q = _SLOPE_SD**2 * np.array([[1 / 3, 1 / 2], [1 / 2, 1]])  # Q: process noise of an integrated random walk
_P0 = np.diag([0.25, _SLOPE_SD**2 / (1 - _PHI**2)])  # P0: open start level, stationary slope variance
# Typical variances, measured on two months of practice: between the types of one day, and between a type's answers.
_MODE_VAR = 0.05
_ANSWER_VAR = 0.2


def _noise(modes: list[practice_score.ModeScore]) -> float:
    """Trust a day by its evidence, e.g. one answer is far noisier than 90 answers across 13 types."""

    # R = Var(mean of the mode means) = sum(mode_var + answer_var / n_m) / M²
    return sum(_MODE_VAR + _ANSWER_VAR / mode.answers for mode in modes) / len(modes)**2


def smooth(history: list[practice_score.DayScore]) -> list[tuple[date, float]]:
    """Return the estimated 0–1 level of each day from first to last practice, e.g. through a week off."""

    if len(history) < 2:
        return []
    start = history[0].day
    seen = {(day.day - start).days: (day.score, _noise(day.modes)) for day in history}
    y, r = np.array(list(seen.values())).T
    x, P = np.array([np.average(y, weights=1 / r), 0.0]), _P0
    priors, posts = [], []  # (x, P) of each day before and after its own score
    for t in range(max(seen) + 1):
        priors.append((x, P))
        if t in seen:
            y_t, r_t = seen[t]
            K = P[:, 0] / (P[0, 0] + r_t)  # K: Kalman gain; only the level is observed, H = [1, 0]
            x, P = x + K * (y_t - x[0]), P - np.outer(K, P[0])
        posts.append((x, P))
        x, P = _F @ x, _F @ P @ _F.T + _Q

    x = posts[-1][0]
    levels = [x[0]]
    for (x_post, P_post), (x_prior, P_prior) in zip(posts[-2::-1], priors[:0:-1]):
        C = P_post @ _F.T @ np.linalg.inv(P_prior)  # C: RTS smoother gain
        x = x_post + C @ (x - x_prior)
        levels.append(x[0])
    clipped = np.clip(levels[::-1], 0, 1).tolist()
    return [(start + timedelta(days=t), level) for t, level in enumerate(clipped)]
