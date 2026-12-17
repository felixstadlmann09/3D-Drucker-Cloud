"""Anmeldung: Benutzerkonten mit Rollen, Sitzung per Cookie. API-Schlüssel für Slicer und Waage."""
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


ROLES = ("admin", "operator", "viewer")
ROLE_TEXT = {"admin": "Admin (darf alles)", "operator": "Bediener (drucken und verwalten, keine Systemeinstellungen)", "viewer": "Nur ansehen"}
_DUMMY = hash_pw("dummy")


def init_credentials() -> str | None:
    """Legt beim ersten Start den Admin und den API-Schlüssel an. Gibt ein neues Klartext-Passwort zurück (nur dann).
    Alte Installationen (ein gemeinsames Passwort) bekommen dasselbe Passwort als Konto „admin“."""
    shown = None
    admin = db.one("SELECT * FROM users WHERE role='admin' ORDER BY id LIMIT 1")
    if config.ADMIN_PASSWORD:
        h = hash_pw(config.ADMIN_PASSWORD)
        if admin:
            db.run("UPDATE users SET pw=? WHERE id=?", (h, admin["id"]))
        else:
            db.run("INSERT INTO users(name,pw,role,created) VALUES('admin',?,'admin',?)", (h, time.time()))
    elif not admin:
        old = db.get_setting("password")
        if not old:
            shown = secrets.token_urlsafe(9)
            old = hash_pw(shown)
        db.run("INSERT INTO users(name,pw,role,created) VALUES('admin',?,'admin',?)", (old, time.time()))
    if not db.get_setting("api_key"):
        db.set_setting("api_key", secrets.token_urlsafe(24))
    return shown


def login(name: str, pw: str, ip: str) -> str:
    now = time.time()
    recent = [t for t in _fails.get(ip, []) if now - t < 300]
    if len(recent) >= 8:
        raise HTTPException(429, "Zu viele Versuche. Bitte in ein paar Minuten erneut probieren.")
    u = db.one("SELECT * FROM users WHERE name=?", ((name or "admin").strip(),))
    ok = check_pw(pw, u["pw"] if u else _DUMMY)  # auch bei unbekanntem Namen rechnen, damit die Antwortzeit nichts verrät
    if not (u and ok):
        recent.append(now)
        _fails[ip] = recent
        raise HTTPException(401, "Name oder Passwort stimmt nicht.")
    _fails.pop(ip, None)
    token = secrets.token_urlsafe(32)
    db.run("INSERT INTO sessions(token,created,user_id) VALUES(?,?,?)", (token, now, u["id"]))
    db.run("DELETE FROM sessions WHERE created<?", (now - SESSION_SECONDS,))
    return token


def logout(token: str):
    db.run("DELETE FROM sessions WHERE token=?", (token,))


def current_user(request: Request) -> dict | None:
    """Angemeldeter Benutzer {id,name,role} oder None. Ohne Anmeldepflicht (AUTH=0) ist jeder Admin."""
    if not config.AUTH:
        return {"id": 0, "name": "admin", "role": "admin"}
    token = request.cookies.get(COOKIE)
    if not token:
        return None
    r = db.one("SELECT s.created, u.id, u.name, u.role FROM sessions s JOIN users u ON u.id=s.user_id WHERE s.token=?", (token,))
    if not r or time.time() - r["created"] >= SESSION_SECONDS:
        return None
    return {"id": r["id"], "name": r["name"], "role": r["role"]}


def valid_session(token: str | None) -> bool:
    if not token:
        return False
    r = db.one("SELECT s.created FROM sessions s JOIN users u ON u.id=s.user_id WHERE s.token=?", (token,))
    return bool(r) and time.time() - r["created"] < SESSION_SECONDS


def valid_key(key: str | None) -> bool:
    return bool(key) and hmac.compare_digest(key, db.get_setting("api_key"))


def require_user(request: Request):
    """Jeder Zugriff braucht ein Konto. „Nur ansehen“ darf nichts verändern (außer das eigene Passwort)."""
    u = current_user(request)
    if not u:
        raise HTTPException(401, "Bitte anmelden.")
    if u["role"] == "viewer" and request.method not in ("GET", "HEAD") and not request.url.path.endswith("/me/password"):
        raise HTTPException(403, "Dein Konto darf nur ansehen.")
    request.state.user = u


def require_admin(request: Request):
    if not current_user(request) or current_user(request)["role"] != "admin":
        raise HTTPException(403, "Das darf nur ein Admin.")


def require_key(request: Request):
    """Für OctoPrint-kompatible Schnittstelle und Waage: Schlüssel im Header oder angemeldete Sitzung."""
    key = request.headers.get("X-Api-Key") or request.query_params.get("apikey")
    auth = request.headers.get("Authorization", "")
    if auth.lower().startswith("bearer "):
        key = key or auth[7:]
    if valid_key(key) or not config.AUTH:
        return
    u = current_user(request)
    if u:
        if u["role"] == "viewer" and request.method not in ("GET", "HEAD"):
            raise HTTPException(403, "Dein Konto darf nur ansehen.")
        return
    raise HTTPException(401, "API-Schlüssel fehlt oder ist falsch.")
