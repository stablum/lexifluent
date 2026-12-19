"""Use the desktop's native credential store for inference API keys."""

import lexifluent


_SERVICE = f"{lexifluent.APP_NAME} AI profiles"
# The vault uses the service name as part of the lookup, including on Windows.
_LEGACY_SERVICE = "yt-whisper-subs AI profiles"


def put(reference: str, secret: str) -> None:
    """Keep a new key in the system keyring before publishing its profile."""

    import keyring

    try:
        keyring.set_password(_SERVICE, reference, secret)
    except Exception:
        # Native backends can raise platform errors outside the keyring error hierarchy.
        raise RuntimeError("Could not save the API key. Unlock or configure your system credential store.") from None


def get(reference: str) -> str:
    """Read an active profile's key using Windows Credential Locker or Secret Service."""

    import keyring

    try:
        key = keyring.get_password(_SERVICE, reference)
        if key is None:
            key = keyring.get_password(_LEGACY_SERVICE, reference)
    except Exception:
        raise RuntimeError("Could not read the API key. Unlock your system credential store.") from None
    if not key:
        raise RuntimeError("The API key is missing from this machine's credential store.")
    return key


def discard(reference: str) -> None:
    """Remove a superseded key when the corresponding profile save has committed."""

    import keyring

    for service in (_SERVICE, _LEGACY_SERVICE):
        try:
            keyring.delete_password(service, reference)
        except Exception:
            # Missing or locked entries must not block cleanup under the other service name.
            continue
