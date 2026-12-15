"""Present pipeline status and recovery instructions, e.g. for missing Whisper."""

from lexifluent import ai_profiles
from lexifluent import i18n
from lexifluent import pipeline_progress as progress
from lexifluent import whisper_local


def error_text(error: str) -> str:
    """Give the same recovery instructions in details and tooltips, e.g. after a retry."""

    if ai_profiles.missing_text(error):
        return ai_profiles.setup_help()
    if whisper_local.missing(error):
        if whisper_local.INSTALL.endswith(".cmd"):
            action = i18n.tr('Close Lexifluent, double-click {command} in the project folder, then reopen the app.',
                             command=whisper_local.INSTALL)
        else:
            action = i18n.tr('Close Lexifluent, run {command} in the project folder, then reopen the app.',
                             command=whisper_local.INSTALL)
        title = i18n.tr('Whisper not installed')
        alternative = i18n.tr('Or select a hosted transcription service in {providers}.', providers=i18n.tr("AI providers"))
        return f"{title}. {action} {alternative}"
    return i18n.tr('Last error: {download_error}', download_error=error)


def status(update: progress.Update | None, error: str | None) -> progress.Update | None:
    """Prioritize a missing dependency over the retry clock, e.g. in a deferred row."""

    if update and update.stage in {progress.Stage.FAILED, progress.Stage.INTERRUPTED}:
        if ai_profiles.missing_text(error or update.label):
            return update._replace(label=i18n.tr(ai_profiles.NO_TEXT_PROVIDER))
        if whisper_local.missing(error or update.label):
            return update._replace(label=i18n.tr('Whisper not installed'))
    return update


def caption(update: progress.Update) -> str:
    """Include live activity in plain-text views, e.g. the status bar and the accessible table text."""
    label = i18n.tr(update.label)
    return f"{label} · {update.detail}" if update.detail else label


def tooltip(update: progress.Update, error: str | None, live: progress.Update | None) -> str:
    """Preserve the retry time alongside actionable help, e.g. when Whisper is absent."""

    if update.stage is progress.Stage.LIVE_UNKNOWN:
        return i18n.tr('Current availability could not be confirmed. Double-click to check again.')
    overall = progress.overall_fraction(update)
    text = i18n.tr('{label} · overall {overall:.0%}', label=caption(update), overall=overall)
    if update.stage is progress.Stage.INTERRUPTED and error:
        if live and live.label != update.label:
            text = live.label
        text += f"\n{error_text(error)}"
    elif error and update.stage is progress.Stage.FAILED:
        return error_text(error)
    return text
