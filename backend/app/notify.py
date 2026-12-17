"""Benachrichtigungen: Discord, ntfy (Handy-Push), E-Mail und allgemeiner Webhook.
Die Zugangsdaten (Webhook-Adresse, SMTP-Passwort) liegen in der Datenbank auf deinem Server und gehen nur an den jeweiligen Dienst."""
import asyncio
import json
import logging
import smtplib
import ssl
import time
from email.message import EmailMessage
from urllib.parse import urlparse

import httpx

from . import db

log = logging.getLogger("drucker-cloud")
KINDS = {"discord": "Discord", "ntfy": "Handy-Push (ntfy)", "email": "E-Mail", "webhook": "Webhook (z. B. Home Assistant)"}
EVENTS = {"done": "on_done", "error": "on_error", "low": "on_low"}
# Felder je Art. Geheime Felder werden nie zurückgegeben.
FIELDS = {
    "discord": {"url": True},
    "ntfy": {"url": False, "token": True},
    "email": {"host": False, "port": False, "security": False, "user": False, "password": True, "sender": False, "to": False},
    "webhook": {"url": True},
}
TIMEOUT = 15


def _check_url(u: str):
    p = urlparse(u or "")
    if p.scheme not in ("http", "https") or not p.hostname:
        raise ValueError("Die Adresse muss mit http:// oder https:// beginnen.")


async def deliver(kind: str, cfg: dict, title: str, text: str):
    """Schickt eine Nachricht. Wirft ValueError mit deutschem Text, wenn etwas nicht klappt."""
    try:
        if kind == "discord":
            _check_url(cfg.get("url"))
            r = await _post(cfg["url"], json={"content": f"**{title}**\n{text}"[:1900]})
        elif kind == "ntfy":
            _check_url(cfg.get("url"))
            u = urlparse(cfg["url"])
            topic = u.path.strip("/")
            if not topic:
                raise ValueError("Die Adresse braucht ein Thema, z. B. https://ntfy.sh/mein-geheimes-thema")
            hdr = {"Authorization": "Bearer " + cfg["token"]} if cfg.get("token") else {}
            r = await _post(f"{u.scheme}://{u.netloc}", json={"topic": topic, "title": title, "message": text}, headers=hdr)
        elif kind == "webhook":
            _check_url(cfg.get("url"))
            r = await _post(cfg["url"], json={"title": title, "text": text, "time": time.time()})
        elif kind == "email":
            await asyncio.to_thread(_mail, cfg, title, text)
            return
        else:
            raise ValueError("Unbekannte Art.")
        if r.status_code >= 400:
            raise ValueError(f"Der Dienst hat die Nachricht abgelehnt (Fehler {r.status_code}).")
    except ValueError:
        raise
    except httpx.HTTPError as e:
        raise ValueError(f"Der Dienst ist nicht erreichbar ({type(e).__name__}).")
    except (OSError, smtplib.SMTPException) as e:
        raise ValueError(f"Senden fehlgeschlagen: {e}")


async def _post(url, **kw):
    async with httpx.AsyncClient(timeout=TIMEOUT, follow_redirects=False) as c:
        return await c.post(url, **kw)


def _mail(cfg: dict, title: str, text: str):
    for k in ("host", "sender", "to"):
        if not cfg.get(k):
            raise ValueError("E-Mail: Server, Absender und Empfänger müssen ausgefüllt sein.")
    msg = EmailMessage()
    msg["Subject"], msg["From"], msg["To"] = f"Drucker-Cloud: {title}", cfg["sender"], cfg["to"]
    msg.set_content(text)
    sec = cfg.get("security", "starttls")
    port = int(cfg.get("port") or (465 if sec == "ssl" else 587 if sec == "starttls" else 25))
    ctx = ssl.create_default_context()
    smtp = smtplib.SMTP_SSL(cfg["host"], port, timeout=TIMEOUT, context=ctx) if sec == "ssl" else smtplib.SMTP(cfg["host"], port, timeout=TIMEOUT)
    with smtp:
        if sec == "starttls":
            smtp.starttls(context=ctx)
        if cfg.get("user"):
            smtp.login(cfg["user"], cfg.get("password", ""))
        smtp.send_message(msg)


def channels(event: str | None = None) -> list[dict]:
    rows = db.q("SELECT * FROM notify WHERE enabled=1")
    if event:
        rows = [r for r in rows if r[EVENTS[event]]]
    return rows


async def _send_all(event: str, title: str, text: str):
    for ch in channels(event):
        try:
            await deliver(ch["kind"], json.loads(ch["cfg"] or "{}"), title, text)
        except Exception as e:  # ein kaputter Kanal darf nichts anderes stören
            log.warning("Benachrichtigung %s fehlgeschlagen: %s", ch["name"], e)


def emit(event: str, title: str, text: str = ""):
    """Aus beliebiger Stelle aufrufbar: schickt im Hintergrund an alle passenden Kanäle. event: done | error | low."""
    try:
        if not channels(event):
            return
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return
    t = loop.create_task(_send_all(event, title, text))
    _TASKS.add(t)
    t.add_done_callback(_TASKS.discard)


_TASKS: set = set()


def public(ch: dict) -> dict:
    cfg = json.loads(ch["cfg"] or "{}")
    spec = FIELDS.get(ch["kind"], {})
    return {"id": ch["id"], "kind": ch["kind"], "kind_name": KINDS.get(ch["kind"], ch["kind"]), "name": ch["name"],
            "on_done": bool(ch["on_done"]), "on_error": bool(ch["on_error"]), "on_low": bool(ch["on_low"]), "enabled": bool(ch["enabled"]),
            "cfg": {k: ("" if secret else cfg.get(k, "")) for k, secret in spec.items()},
            "secret_set": {k: bool(cfg.get(k)) for k, secret in spec.items() if secret}}
