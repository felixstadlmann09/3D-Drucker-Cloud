"""Sicherung der Datenbank im Hintergrund: täglich eine Kopie, die letzten 7 bleiben erhalten."""
import asyncio
import logging
import sqlite3
import time
from datetime import datetime

from . import config, db

log = logging.getLogger("drucker-cloud")
KEEP = 7
INTERVAL = 24 * 3600


def backup_dir():
    d = config.DATA_DIR / "backups"
    d.mkdir(parents=True, exist_ok=True)
    return d


def make_backup() -> dict:
    """Erstellt eine konsistente Kopie (SQLite-Backup-Schnittstelle, auch während des Betriebs sicher)."""
    name = datetime.now().strftime("drucker-cloud-%Y-%m-%d_%H%M%S.sqlite3")
    dest = backup_dir() / name
    out = sqlite3.connect(dest)
    try:
        with db._lock:
            db.connect().backup(out)
    finally:
        out.close()
    dest.chmod(0o600)  # nur der Dienst darf die Sicherung lesen
    old = sorted(backup_dir().glob("drucker-cloud-*.sqlite3"))
    for f in old[:-KEEP]:
        f.unlink(missing_ok=True)
    db.set_setting("last_backup", str(time.time()))
    return {"name": name, "size": dest.stat().st_size}


def list_backups() -> list[dict]:
    return [{"name": f.name, "size": f.stat().st_size, "at": f.stat().st_mtime}
            for f in sorted(backup_dir().glob("drucker-cloud-*.sqlite3"), reverse=True)]


async def loop():
    while True:
        try:
            last = float(db.get_setting("last_backup", "0") or 0)
            wait = max(60, last + INTERVAL - time.time())
            await asyncio.sleep(wait)
            make_backup()
            log.info("Datenbank gesichert")
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("Sicherung fehlgeschlagen")
            await asyncio.sleep(3600)
