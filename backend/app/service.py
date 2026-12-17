"""Kern: Statusabfrage (Poller), Druckstart, Verbrauch, Verlauf, Wartungsstunden."""
import asyncio
import logging
import os
import re
import time
from collections import deque

from . import adapters, config, db, guard, notify
from .adapters import AdapterError
from .adapters import sim as simmod

log = logging.getLogger("drucker-cloud")
BUSY = ("printing", "heating", "paused")

LIVE: dict[int, dict] = {}      # letzter bekannter Status je Drucker
TEMPS: dict[int, deque] = {}    # Temperaturverlauf (Zeit, Düse, Bett)
RUN: dict[int, dict] = {}       # laufender Auftrag je Drucker
CLEARED: set[int] = set()       # Nutzer hat "Druckbett ist leer" bestätigt


def printer(pid: int) -> dict | None:
    return db.one("SELECT * FROM printers WHERE id=?", (pid,))


def adapter_for(p: dict, meta: dict | None = None):
    p = dict(p)
    if meta: p["_meta"] = meta
    return adapters.make(p)


def safe_name(name: str) -> str:
    n = os.path.basename(name.replace("\\", "/"))
    n = re.sub(r"[^\w.\- ()äöüÄÖÜß]+", "_", n).strip(" .")
    return n or "datei"


def view(pid: int) -> dict:
    """Status für die Oberfläche, inkl. 'Druckbett frei gegeben'."""
    st = dict(LIVE.get(pid) or {"state": "offline", "message": "Noch keine Daten."})
    if pid in CLEARED and st.get("state") in ("done", "cancelled", "error"):
        st["state"] = "idle"
    return st


async def probe(link: str, addr: str, api_key: str = "") -> str:
    """Fragt den Drucker, wer er ist, und liefert eine Sperrmeldung (Bambu) oder leeren Text."""
    if link not in ("Moonraker", "OctoPrint", "PrusaLink", "SDCP", "Duet") or not addr:
        return ""
    try:
        text = await adapters.make({"id": 0, "link": link, "addr": addr, "api_key": api_key, "cam": ""}).identify()
    except AdapterError:
        return ""
    return guard.check_response(text)


def active_spool(file: dict, pid: int | None) -> dict | None:
    """Passende Spule oder Flasche: erst die im Drucker, dann die mit passendem Material und der meisten Restmenge."""
    cand = [m for m in db.q("SELECT * FROM materials WHERE kind=?", (file["kind"],))
            if not file["material"] or m["material"].lower() == file["material"].lower()
            or file["kind"] == "resin"]
    cand.sort(key=lambda m: (-(m["at_type"] == "printer" and m["at_id"] == pid), -(m["color"].lower() == (file["color"] or "").lower()), -m["left"]))
    return cand[0] if cand else None


def stock_check(file: dict, pid: int | None) -> dict:
    m = active_spool(file, pid)
    unit = "ml" if file["kind"] == "resin" else "g"
    need = file["grams"] or 0
    if not m:
        return {"ok": False, "text": "Passendes Material ist nicht im Bestand erfasst.", "spool": None}
    ok = m["left"] >= need
    where = "Ist im Drucker eingelegt." if (m["at_type"] == "printer" and m["at_id"] == pid) else \
        f"Liegt noch {'im Trockner' if m['at_type'] == 'dryer' else 'im Lager'}."
    t = f"{m['material']} {m['color_name']}: {round(m['left'])} {unit} übrig, " + \
        (("reicht für diesen Druck." if ok else f"gebraucht werden {round(need)} {unit}.") if need else "Bedarf unbekannt.")
    return {"ok": ok, "text": t + " " + where, "spool": m["id"]}


async def start_job(pid: int, file_id: int, queue_id: int | None = None) -> dict:
    p = printer(pid)
    f = db.one("SELECT * FROM files WHERE id=?", (file_id,))
    if not p or not f: raise AdapterError("Drucker oder Datei nicht gefunden.")
    if f["printer_id"] and f["printer_id"] != pid:
        raise AdapterError("Diese Datei ist für einen anderen Drucker vorbereitet.")
    if f["kind"] != p["kind"]:
        raise AdapterError("Resin-Dateien gehören auf Resin-Drucker, G-Code auf Filament-Drucker.")
    if pid not in LIVE:
        await poll_printer(p)
    if view(pid).get("state") not in ("idle", "unknown"):
        raise AdapterError("Der Drucker ist gerade nicht bereit.")
    path = str(config.FILES_DIR / f["stored"])
    await adapter_for(p, f).start(f["name"], path)
    CLEARED.discard(pid)
    spool = active_spool(f, pid)
    qrow = db.one("SELECT * FROM queue WHERE id=?", (queue_id,)) if queue_id else None
    RUN[pid] = {"file_id": f["id"], "name": f["name"], "started": time.time(), "tick": time.time(), "progress": 0.0,
                "grams": f["grams"], "mat": spool["id"] if spool else None, "kind": f["kind"],
                "batch_id": qrow["batch_id"] if qrow else None}
    if qrow:
        db.run("DELETE FROM queue WHERE id=?", (queue_id,))
    else:
        db.run("DELETE FROM queue WHERE file_id=? AND printer_id=? AND batch_id IS NULL", (f["id"], pid))
    db.log_event(f"{p['short']} startet {f['name']}")
    return {"ok": True}


def _finish(pid: int, p: dict, ok: bool):
    r = RUN.pop(pid, None)
    if not r: return
    used = (r["grams"] or 0) * (1.0 if ok else r["progress"]) or None
    secs = time.time() - r["started"]
    db.run("INSERT INTO history(file_name,printer_id,printer_name,started,ended,ok,secs,used) VALUES(?,?,?,?,?,?,?,?)",
           (r["name"], pid, p["short"], r["started"], time.time(), int(ok), secs, used))
    if used and r["mat"]:
        m = db.one("SELECT * FROM materials WHERE id=?", (r["mat"],))
        if m:
            left = max(0.0, m["left"] - used)
            db.run("UPDATE materials SET left=?, est=? WHERE id=?", (left, int(bool(m["weighed"])), m["id"]))
            if m["left"] > 150 >= left:
                db.log_event(f"{m['material']} {m['color_name']} geht zur Neige")
                notify.emit("low", f"{m['material']} {m['color_name']} geht zur Neige", f"Noch {round(left)} {'ml' if m['kind'] == 'resin' else 'g'}. Bald nachkaufen.")
    db.log_event(f"{p['short']} ist mit {r['name']} fertig" if ok else f"{r['name']} auf {p['short']} abgebrochen")
    if ok:
        notify.emit("done", f"{p['short']}: {r['name']} ist fertig", f"Der Druck dauerte {round(secs / 60)} Minuten.")
    else:
        notify.emit("error", f"{p['short']}: {r['name']} abgebrochen", f"Der Druck wurde nach {round(secs / 60)} Minuten nicht fertig.")
    if r.get("batch_id"):
        from . import production
        production.after_print(r["batch_id"], ok)


def _add_hours(pid: int, dt: float):
    h = dt / 3600
    db.run("UPDATE printers SET hours=hours+? WHERE id=?", (h, pid))
    db.run("UPDATE care SET since=since+? WHERE printer_id=?", (h, pid))


async def poll_printer(p: dict, auto: bool = True):
    pid = p["id"]
    try:
        st = (await adapter_for(p).status()).as_dict()
        st["error"] = ""
    except AdapterError as e:
        st = {"state": "offline", "message": str(e), "error": str(e), "controllable": True}
    except Exception as e:  # ein kaputter Adapter darf den Poller nie stoppen
        log.exception("Statusfehler bei %s", p["name"])
        st = {"state": "offline", "message": f"Interner Fehler: {type(e).__name__}", "error": str(e), "controllable": True}
    st["at"] = time.time()
    prev = LIVE.get(pid, {}).get("state")
    LIVE[pid] = st
    if st["state"] == "error" and prev not in (None, "error"):
        notify.emit("error", f"{p['short']}: Fehler", st.get("message") or "Der Drucker meldet einen Fehler.")
    elif st["state"] == "offline" and prev in BUSY:
        notify.emit("error", f"{p['short']}: nicht mehr erreichbar", "Der Drucker hat während des Drucks nicht mehr geantwortet.")
    now = time.time()
    state = st["state"]
    if state in ("printing", "heating", "paused"):
        CLEARED.discard(pid)
        r = RUN.get(pid)
        if not r:  # Druck wurde nicht über die Cloud gestartet (z. B. direkt am Drucker)
            f = db.one("SELECT * FROM files WHERE name=?", (st.get("file", ""),))
            r = RUN[pid] = {"file_id": f["id"] if f else None, "name": st.get("file") or "Unbekannte Datei",
                            "started": now - (st.get("elapsed") or 0), "tick": now, "progress": 0.0,
                            "grams": f["grams"] if f else None, "mat": None, "kind": p["kind"]}
            if f:
                sp = active_spool(f, pid)
                r["mat"] = sp["id"] if sp else None
        if state == "printing":
            _add_hours(pid, min(now - r["tick"], config.POLL_SECONDS * 4) * (config.SIM_SPEEDUP if p["link"] == "Simulator" else 1))
        r["tick"] = now
        r["progress"] = max(r["progress"], st.get("progress") or 0)
    elif pid in RUN:
        if state in ("done",): _finish(pid, p, True)
        elif state in ("cancelled", "error"): _finish(pid, p, False)
        elif state == "idle" and prev in BUSY: _finish(pid, p, RUN[pid]["progress"] >= 0.98)
    if state in BUSY or state not in ("offline",):
        h = TEMPS.setdefault(pid, deque(maxlen=400))
        if not h or now - h[-1][0] >= 9:
            h.append((now, st.get("nozzle", 0), st.get("bed", 0)))
    if auto and p.get("auto_clear"):
        from . import production
        if await production.auto_step(p):
            await poll_printer(printer(pid), auto=False)


async def poll_all():
    ps = db.q("SELECT * FROM printers")
    for pid in [k for k in LIVE if k not in {p["id"] for p in ps}]:
        LIVE.pop(pid, None); RUN.pop(pid, None); TEMPS.pop(pid, None)
    await asyncio.gather(*(poll_printer(p) for p in ps))


async def poller():
    while True:
        try:
            await poll_all()
        except Exception:
            log.exception("Poller-Fehler")
        await asyncio.sleep(config.POLL_SECONDS)


def clear_bed(pid: int):
    CLEARED.add(pid)
    simmod.clear(pid)
