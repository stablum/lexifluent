"""Measure which of two wordings a short clip supports, as a script beside `whisper_worker.py`.

Example: `python whisper_compare.py request.json` scores 'iemand geroyeerd' against 'iemand gerouilleer'.
A separate process keeps PyTorch and its GPU memory out of the pipeline.
"""

import json
import sys
from pathlib import Path


def main() -> None:
    """Write one gain per clip: log P(new | audio) - log P(old | audio), so above zero favors the new wording."""

    import torch
    import whisper
    from whisper import tokenizer

    path = Path(sys.argv[1])
    request = json.loads(path.read_text(encoding="utf-8"))
    model = whisper.load_model(request["model"], device=request["device"])
    tok = tokenizer.get_tokenizer(model.is_multilingual, num_languages=model.num_languages,
                                  language=request["language"], task="transcribe")
    prefix = list(tok.sot_sequence_including_notimestamps)

    def log_prob(audio: torch.Tensor, text: str) -> float:
        """Sum log P(token | audio, earlier tokens) over a given text instead of letting Whisper choose one."""

        tokens = torch.tensor([[*prefix, *tok.encode(f" {text}"), tok.eot]], device=model.device)
        scores = model.logits(tokens[:, :-1], audio).float().log_softmax(-1)[0, len(prefix) - 1:]
        return scores.gather(1, tokens[0, len(prefix):, None]).sum().item()

    gains = []
    with torch.no_grad():
        for item in request["clips"]:
            samples = whisper.pad_or_trim(whisper.load_audio(item["clip"]))
            mel = whisper.log_mel_spectrogram(samples, model.dims.n_mels).to(model.device)
            audio = model.encoder(mel[None])
            gains.append(log_prob(audio, item["new"]) - log_prob(audio, item["old"]))
    path.with_suffix(".gains.json").write_text(json.dumps(gains), encoding="utf-8")


if __name__ == "__main__":
    main()
