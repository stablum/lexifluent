"""Turn audio coverage, inference steps, and pipe silence into desktop Whisper updates."""

import math
import re
import time

from lexifluent import i18n
from lexifluent import pipeline_progress as progress


HEARTBEAT_SECONDS = 5.0
_COUNT = re.compile(r"Whisper (?P<unit>frames|iB|encoding|aligning) (?P<done>\d+)/(?P<total>\d+)")
_DECODE = re.compile(r"Whisper decoding (?P<step>\d+)")
_MIN_ETA_FRAMES = 500  # Five seconds of audio at Whisper's 10 ms frame hop.


class Monitor:
    """Track one Whisper pass, e.g. report decoding steps before the first window finishes."""

    def __init__(self, stage: progress.Stage) -> None:
        """Start the clock before the child launches so model loading can show a heartbeat."""
        self._stage = stage
        self._label = i18n.tr('Loading Whisper')
        self._activity = ""
        self._fraction = 0.0
        self._eta_minutes = None
        self._decode_started = None
        self._last_tick = time.monotonic()
        self._elapsed = self._last_activity = 0.0

    def _tick(self) -> None:
        """Accumulate observed time without charging long process suspensions to the ETA."""
        now = time.monotonic()
        gap = now - self._last_tick
        if gap <= 2 * HEARTBEAT_SECONDS:
            self._elapsed += gap
        self._last_tick = now

    def observe(self, line: str) -> str:
        """Keep trace output and publish recognized measurements, e.g. 'Whisper frames 2590/66817'."""
        self._tick()
        if match := _COUNT.fullmatch(line):
            done, total = int(match["done"]), int(match["total"])
            if not total or done > total:
                return line
            match match["unit"]:
                case "frames":
                    self._observe_frames(done, total)
                case "iB":
                    self._label = i18n.tr('Model download · {value:.0%}', value=done / total)
                case "encoding":
                    self._phase_label()
                    self._activity = i18n.tr('Encoding {layer}/{total}', layer=done, total=total)
                case "aligning":
                    self._activity = i18n.tr('Alignment layer {layer}/{total}', layer=done, total=total)
        elif match := _DECODE.fullmatch(line):
            self._phase_label()
            self._activity = i18n.tr('Decode step {step}', step=int(match["step"]))
        elif line == "Whisper aligning":
            self._activity = i18n.tr('Aligning words')
        else:
            return line
        self._last_activity = self._elapsed
        self._publish()
        return line

    def _observe_frames(self, done: int, total: int) -> None:
        """Reestimate at completed audio boundaries, e.g. after the first 25.9 seconds of audio."""
        if self._decode_started is None:
            self._decode_started = self._elapsed
        self._fraction = max(self._fraction, done / total)
        self._phase_label()
        if done:
            self._activity = ""
        elapsed = self._elapsed - self._decode_started
        # t_remaining = t_elapsed × (1 − f) / f, where f is the decoded audio fraction.
        if self._fraction == 1:
            self._eta_minutes = None
        elif done >= min(_MIN_ETA_FRAMES, total / 4) and elapsed >= 1:
            seconds = elapsed * (1 - self._fraction) / self._fraction
            self._eta_minutes = math.ceil(seconds / 60)

    def _phase_label(self) -> None:
        """Keep the audio percentage anchored across inference events, e.g. while a window is retried."""
        name = i18n.tr(progress.stage_label(self._stage))
        self._label = i18n.tr('{label} · {value:.0%}', label=name, value=self._fraction)

    def heartbeat(self) -> None:
        """Report how long the child has been quiet, e.g. during the first slow encoder layer."""
        self._tick()
        seconds = round(self._elapsed - self._last_activity)
        if seconds >= HEARTBEAT_SECONDS:
            quiet = i18n.tr('No update for {seconds}s', seconds=seconds)
            self._publish(quiet)

    def _publish(self, quiet: str = "") -> None:
        """Put the ETA first on the compact second line so it survives clipping."""
        parts = []
        if self._eta_minutes is not None:
            parts.append(i18n.tr('≈ {minutes} min left', minutes=self._eta_minutes))
        parts.extend(part for part in (self._activity, quiet) if part)
        progress.emit(self._stage, self._fraction, self._label, detail=" · ".join(parts))
