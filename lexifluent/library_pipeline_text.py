"""Present pipeline status in table rows, tooltips and the status bar, e.g. a retry time with its reason."""

from lexifluent import i18n
from lexifluent import library_problems as problems
from lexifluent import pipeline_progress as progress


_STOPPED = {progress.Stage.FAILED, progress.Stage.INTERRUPTED}


def status(update: progress.Update | None, problem: problems.Problem | None = None) -> progress.Update | None:
    """Name the problem instead of its raw error, or of a retry clock when waiting cannot help."""

    if update and update.stage in _STOPPED:
        problem = problem or problems.explain(update.label)
        if problem.stuck or update.stage is progress.Stage.FAILED:
            return update._replace(label=problem.title)
    return update


def caption(update: progress.Update) -> str:
    """Include live activity in plain-text views, e.g. the status bar and the accessible table text."""
    label = i18n.tr(update.label)
    return f"{label} · {update.detail}" if update.detail else label


def tooltip(update: progress.Update, problem: problems.Problem | None, live: progress.Update | None) -> str:
    """Preserve the retry time alongside the explanation, e.g. when Whisper is absent."""

    if update.stage is progress.Stage.LIVE_UNKNOWN:
        return i18n.tr('Current availability could not be confirmed. Double-click to check again.')
    if problem and update.stage is progress.Stage.FAILED:
        return problem.tooltip()
    overall = progress.overall_fraction(update)
    text = i18n.tr('{label} · overall {overall:.0%}', label=caption(update), overall=overall)
    if problem and update.stage is progress.Stage.INTERRUPTED:
        if live and live.label != update.label:
            text = live.label
        text += f"\n{problem.tooltip()}"
    return text
