"""Verschlüsselung ruhender Geheimnisse (Drucker-Schlüssel, Webhook-Adressen, SMTP-Passwort, API-Schlüssel).
AES-256-GCM: verschlüsselt und prüft zugleich, ob jemand die Daten verändert hat. Pro Wert ein frischer Zufalls-Nonce.
Der Hauptschlüssel liegt NICHT in der Datenbank: entweder in der Umgebungsvariable SECRET_KEY oder in data/secret.key (nur für den Dienst lesbar)."""
import base64
import hashlib
import logging
import os
import secrets

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from . import config

log = logging.getLogger("drucker-cloud")
PREFIX = "enc1:"
_AAD = b"drucker-cloud/v1"
_key: bytes | None = None


def key_source() -> str:
    return "Umgebungsvariable SECRET_KEY" if config.SECRET_KEY else f"Datei {config.KEY_FILE.name} im Datenordner"


def _load() -> bytes:
    global _key
    if _key:
        return _key
    if config.SECRET_KEY:
        if len(config.SECRET_KEY) < 16:
            raise RuntimeError("SECRET_KEY ist zu kurz (mindestens 16 Zeichen, besser 32 zufällige).")
        _key = hashlib.sha256(b"drucker-cloud-key|" + config.SECRET_KEY.encode()).digest()
        return _key
    f = config.KEY_FILE
    if f.exists():
        _key = base64.b64decode(f.read_text().strip())
    else:
        config.DATA_DIR.mkdir(parents=True, exist_ok=True)
        raw = secrets.token_bytes(32)
        fd = os.open(f, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)  # nie für andere lesbar
        with os.fdopen(fd, "w") as fh:
            fh.write(base64.b64encode(raw).decode() + "\n")
        _key = raw
        log.warning("Neuer Hauptschlüssel angelegt: %s. Sichere ihn getrennt von den Datenbank-Sicherungen!", f)
    if len(_key) != 32:
        raise RuntimeError("Der Hauptschlüssel in secret.key ist beschädigt.")
    return _key


def enc(text: str) -> str:
    if not text or text.startswith(PREFIX):
        return text
    nonce = secrets.token_bytes(12)
    ct = AESGCM(_load()).encrypt(nonce, text.encode(), _AAD)
    return PREFIX + base64.urlsafe_b64encode(nonce + ct).decode()


def dec(text: str) -> str:
    """Entschlüsselt. Alte, noch unverschlüsselte Werte kommen unverändert zurück. Bei falschem Schlüssel: leerer Text."""
    if not isinstance(text, str) or not text.startswith(PREFIX):
        return text
    try:
        raw = base64.urlsafe_b64decode(text[len(PREFIX):])
        return AESGCM(_load()).decrypt(raw[:12], raw[12:], _AAD).decode()
    except Exception:
        log.error("Ein gespeichertes Geheimnis lässt sich nicht entschlüsseln (falscher oder verlorener Schlüssel). Bitte neu eintragen.")
        return ""


def is_encrypted(text: str) -> bool:
    return isinstance(text, str) and text.startswith(PREFIX)
