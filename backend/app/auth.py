"""Anmeldung: ein gemeinsames Passwort, Sitzung per Cookie. API-Schlüssel für Slicer und Waage."""
import hashlib
import hmac
import secrets
import time

from fastapi import HTTPException, Request

from . import config, db

COOKIE = "dc_session"
SESSION_SECONDS = 30 * 24 * 3600
_fails: dict[str, list[float]] = {}


def hash_pw(pw: str, salt: bytes | None = None) -> str:
    salt = salt or secrets.token_bytes(16)
    h = hashlib.scrypt(pw.encode(), salt=salt, n=2**14, r=8, p=1, dklen=32)
    return salt.hex() + "$" + h.hex()


def check_pw(pw: str, stored: str) -> bool:
    try:
        salt, h = stored.split("$")
        new = hashlib.scrypt(pw.encode(), salt=bytes.fromhex(salt), n=2**14, r=8, p=1, dklen=32)
        return hmac.compare_digest(new.hex(), h)
    except Exception:
        return False


def init_credentials() -> str | None:
    """Legt beim ersten Start Passwort und API-Schlüssel an. Gibt ein neues Klartext-Passwort zurück (nur dann)."""
    shown = None
    if config.ADMIN_PASSWORD:
        db.set_setting("password", hash_pw(config.ADMIN_PASSWORD))
    elif not db.get_setting("password"):
        shown = secrets.token_urlsafe(9)
        db.set_setting("password", hash_pw(shown))
    if not db.get_setting("api_key"):
        db.set_setting("api_key", secrets.token_urlsafe(24))
    return shown


def login(pw: str, ip: str) -> str:
    now = time.time()
    recent = [t for t in _fails.get(ip, []) if now - t < 300]
    if len(recent) >= 8:
        raise HTTPException(429, "Zu viele Versuche. Bitte in ein paar Minuten erneut probieren.")
    if not check_pw(pw, db.get_setting("password")):
        recent.append(now)
        _fails[ip] = recent
        raise HTTPException(401, "Das Passwort stimmt nicht.")
    _fails.pop(ip, None)
    token = secrets.token_urlsafe(32)
    db.run("INSERT INTO sessions(token,created) VALUES(?,?)", (token, now))
    db.run("DELETE FROM sessions WHERE created<?", (now - SESSION_SECONDS,))
    return token


def logout(token: str):
    db.run("DELETE FROM sessions WHERE token=?", (token,))


def valid_session(token: str | None) -> bool:
    if not token:
        return False
    r = db.one("SELECT created FROM sessions WHERE token=?", (token,))
    return bool(r) and time.time() - r["created"] < SESSION_SECONDS


def valid_key(key: str | None) -> bool:
    return bool(key) and hmac.compare_digest(key, db.get_setting("api_key"))


def require_user(request: Request):
    if not config.AUTH or valid_session(request.cookies.get(COOKIE)):
        return
    raise HTTPException(401, "Bitte anmelden.")


def require_key(request: Request):
    """Für OctoPrint-kompatible Schnittstelle und Waage: Schlüssel im Header oder angemeldete Sitzung."""
    key = request.headers.get("X-Api-Key") or request.query_params.get("apikey")
    auth = request.headers.get("Authorization", "")
    if auth.lower().startswith("bearer "):
        key = key or auth[7:]
    if valid_key(key) or not config.AUTH or valid_session(request.cookies.get(COOKIE)):
        return
    raise HTTPException(401, "API-Schlüssel fehlt oder ist falsch.")
