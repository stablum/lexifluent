"""Use saved AI accounts to synthesize cloud speech for the selected learning locale."""

import base64
import html
import json
import re

from lexifluent import ai_http
from lexifluent import ai_profiles
from lexifluent import i18n
from lexifluent import listening_tts
from lexifluent import resource_usage
from lexifluent import yield_files


_CARTESIA_HEADERS = (("Cartesia-Version", "2026-08-14"),)


def check_access(profile: ai_profiles.Profile) -> None:
    """Verify voice catalog access without choosing a voice or generating billable speech."""

    headers = _CARTESIA_HEADERS if profile.provider == ai_profiles.Provider.CARTESIA else ()
    req = ai_http.Request(f"{profile.api_root()}/voices?limit=1", profile.spec.label, profile.api_key(),
                          b"", method="GET", extra_headers=headers, work=ai_http.Work(resource_usage.Kind.SPEECH))
    data = json.loads(req.send_bytes(timeout=20, retries=0))
    if isinstance(data, dict):
        data = data.get("voices", data.get("data"))
    if not isinstance(data, list):
        raise ValueError("Invalid voice catalog")


_LANGUAGES = {
    ai_profiles.Provider.SPEECHIFY: frozenset("""
        ar be bn bs my ca zh hr cs da nl en fi fr ka de el gu he hi hu id it ja kk ko ms mr ne
        no fa pl pt ro ru sr sk es sw sv tl ta te th tr uk ur vi
    """.split()),
    ai_profiles.Provider.CARTESIA: frozenset("""
        en de es fr ja pt zh hi ko it nl pl ru sv tr tl bg ro ar cs el fi hr ms sk da ta uk
        hu no vi bn th he ka id te gu kn ml mr pa or ur
    """.split()),
}


class Speech:
    """Cache a cloud voice by account, model and locale, e.g. Spanish from Cartesia."""

    batch_size = 1

    def __init__(self, config, language: str, *, slowdown: float) -> None:
        """Resolve the spoken locale without credentials so saved WAVs work offline."""

        self.slowdown = slowdown
        self._provider = ai_profiles.Provider(config.engine)
        self._spec = ai_profiles.SPECS[self._provider]
        locale = (config.locale.strip() or language).replace("_", "-")
        base, *tags = locale.lower().split("-")
        if base != language or not re.fullmatch(r"[a-zA-Z]{2,3}(?:-[a-zA-Z0-9]{2,8})*", locale):
            raise ValueError(i18n.tr('The voice locale must match the learning language.'))
        if base not in _LANGUAGES[self._provider]:
            raise ValueError(i18n.tr('{provider} does not support this learning language.', provider=self._spec.label))
        if not config.cloud_profile or not config.cloud_voice.strip():
            raise ValueError(i18n.tr('Choose an API profile and enter a voice ID.'))
        self._locale = "-".join((base, *(tag.upper() if len(tag) == 2 else tag.title() if len(tag) == 4 else tag for tag in tags)))
        self._config = config.model_copy(update={"locale": self._locale, "cloud_voice": config.cloud_voice.strip()})
        self.profile = f"{self._provider}:{self._spec.tts_model}:{self._config.identity()}"

    def account(self):
        """Resolve the saved account, e.g. report a deleted profile before requesting speech."""

        for account in ai_profiles.tts_profiles(self._provider):
            if account.id == self._config.cloud_profile:
                return account
        raise ValueError(i18n.tr('The selected cloud API profile is missing. Update the voice in Configure voices.'))

    def render_many(self, jobs, report) -> None:
        """Publish complete WAVs atomically, e.g. a failed slow clip leaves normal playback reusable."""

        token = self.account().api_key()
        with listening_tts.synthesis(self._provider):
            for text, paths in jobs:
                for speed, path in paths.items():
                    listening_tts._checkpoint()
                    report(i18n.tr('Preparing listening audio…'))
                    pace = self._config.pace if speed == "normal" else max(0.5, self._config.pace / self.slowdown)
                    audio = self._audio(token, text, pace)
                    listening_tts._checkpoint()
                    with yield_files.staged_path(path, prefix=".tts-") as stage:
                        stage.write_bytes(audio)
                        listening_tts.duration(stage)
                        stage.replace(path)

    def _audio(self, token: str, text: str, pace: float) -> bytes:
        """Return provider WAV bytes, e.g. decode Speechify's JSON audio envelope."""

        voice, model = self._config.cloud_voice, self._spec.tts_model
        work = ai_http.Work(resource_usage.Kind.SPEECH, model, characters=len(text))
        volume = self._config.volume
        if self._provider == ai_profiles.Provider.SPEECHIFY:
            rate, gain = (pace - 1) * 100, (volume - 1) * 100
            escaped = html.escape(text)
            script = f'<speak><prosody rate="{rate:+.4g}%" volume="{gain:+.4g}%">{escaped}</prosody></speak>'
            data = {"model": model, "input": script, "language": self._locale, "voice_id": voice, "audio_format": "wav"}
            body = json.dumps(data, ensure_ascii=False).encode("utf-8")
            req = ai_http.Request(self._spec.base_url + "/audio/speech", self._spec.label, token, body, work=work)
            response = req.send(timeout=45, retries=1)
            try:
                return base64.b64decode(response["audio_data"], validate=True)
            except (KeyError, TypeError, ValueError):
                raise ValueError("Speechify returned invalid WAV data.") from None
        data = {"model_id": model, "transcript": text, "voice": voice, "language": self._locale,
                "output_format": {"container": "wav", "encoding": "pcm_s16le", "sample_rate": 24000},
                "generation_config": {"speed": max(0.6, pace), "volume": max(0.5, volume)}}
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        req = ai_http.Request(self._spec.base_url + "/tts/bytes", self._spec.label, token, body,
                              extra_headers=_CARTESIA_HEADERS, work=work)
        return req.send_bytes(timeout=45, retries=1)
