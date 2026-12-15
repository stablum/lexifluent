"""Run the standard Whisper CLI with inference activity records for desktop jobs."""

import time


class InferenceProgress:
    """Observe PyTorch forwards without changing their inputs or results, e.g. on slow CPUs."""

    def __init__(self, model) -> None:
        """Attach for the lifetime of one loaded model in this subprocess."""
        self._layers = len(model.encoder.blocks)
        self._layer = 0
        self._step = 0
        self._next_report = 0.0
        self._aligning = False
        model.encoder.register_forward_pre_hook(self._encode)
        for layer in model.encoder.blocks:
            layer.register_forward_hook(self._encoded_layer)
        model.decoder.register_forward_hook(self._decode)
        model.register_forward_pre_hook(self._align)
        model.register_forward_hook(self._end_alignment)

    def _emit(self, activity: str, *, immediate: bool = False) -> None:
        """Throttle pipe output while preserving phase changes, e.g. before the first encoder layer."""
        now = time.monotonic()
        if immediate or now >= self._next_report:
            print(f"Whisper {activity}", flush=True)
            self._next_report = now + 2.0

    def _encode(self, _module, _inputs) -> None:
        """Start counting the new encoder pass, including retries of the same audio."""
        self._layer = self._step = 0
        if not self._aligning:
            self._emit(f"encoding 0/{self._layers}", immediate=True)

    def _encoded_layer(self, _module, _inputs, _result) -> None:
        """Count finished encoder layers, e.g. during the initial audio window."""
        self._layer += 1
        phase = "aligning" if self._aligning else "encoding"
        self._emit(f"{phase} {self._layer}/{self._layers}")

    def _decode(self, _module, _inputs, _result) -> None:
        """Count completed decoder forwards after encoding, e.g. one beam-search step."""
        if not self._aligning:
            self._step += 1
            self._emit(f"decoding {self._step}", immediate=self._step == 1)

    def _align(self, _module, _inputs) -> None:
        """Identify the full-model forward used for word alignment."""
        self._aligning = True
        self._emit("aligning", immediate=True)

    def _end_alignment(self, _module, _inputs, _result) -> None:
        """Report alignment's remaining timestamp work after the full-model forward."""
        self._emit("aligning", immediate=True)
        self._aligning = False


def main() -> None:
    """Attach the observer to the model loaded by Whisper's own CLI."""
    import whisper
    from whisper.transcribe import cli

    load_model = whisper.load_model

    def load_observed(*args, **kwargs):
        """Return the original Whisper model with read-only inference hooks."""
        model = load_model(*args, **kwargs)
        InferenceProgress(model)
        return model

    whisper.load_model = load_observed
    cli()


if __name__ == "__main__":
    main()
