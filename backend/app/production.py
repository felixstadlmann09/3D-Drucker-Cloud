"""Produktion: Serien (Stückzahl einer Datei oder mehrerer Varianten) auf mehrere Drucker verteilen und abarbeiten.
Sicherheit: Ein Drucker startet den nächsten Auftrag nur von selbst, wenn bei ihm 'Auswurf-Automatik' eingetragen ist
(z. B. Bandroboter oder Plattenwechsler). Sonst muss jemand das Druckbett freigeben und den Start bestätigen."""
import asyncio
import time

from . import db, notify, service


def files_of(batch_id: int) -> list[dict]:
    return db.q("SELECT f.* FROM batch_files b JOIN files f ON f.id=b.file_id WHERE b.batch_id=?", (batch_id,))


def counts(b: dict) -> dict:
    queued = db.one("SELECT COUNT(*) AS n FROM queue WHERE batch_id=?", (b["id"],))["n"]
    running = sum(1 for r in service.RUN.values() if r.get("batch_id") == b["id"])
    left = max(0, b["qty"] - b["done"] - queued - running) if b["status"] != "draft" else b["qty"]
    return {"queued": queued, "running": running, "unplanned": left}


def _load(pid: int) -> float:
    """Wie lange der Drucker noch beschäftigt ist (laufender Druck plus Warteschlange)."""
    st = service.view(pid)
    t = (st.get("remaining") or 0) if st.get("state") in service.BUSY else 0
    for q in db.q("SELECT f.secs FROM queue q JOIN files f ON f.id=q.file_id WHERE q.printer_id=?", (pid,)):
        t += (q["secs"] or 3600) + 300
    return t


def enqueue(b: dict, n: int) -> int:
    """Reiht n Exemplare ein, immer auf den Drucker, der am frühesten fertig wäre. Gibt die Zahl der eingereihten zurück."""
    fs = files_of(b["id"])
    printers = {p["id"]: p for p in db.q("SELECT * FROM printers")}
    load: dict[int, float] = {}
    done = 0
    for _ in range(n):
        best = None
        for f in fs:
            # Die Drucker-Zuordnung der Datei ist nur ein Hinweis aus dem G-Code; eine Serie nutzt alle Drucker der Art.
            for pid in [i for i, p in printers.items() if p["kind"] == f["kind"]]:
                load.setdefault(pid, _load(pid))
                cost = load[pid] + (f["secs"] or 3600)
                if best is None or cost < best[0]:
                    best = (cost, pid, f)
        if best is None:
            break
        _, pid, f = best
        pos = db.one("SELECT COALESCE(MAX(pos),0)+1 AS n FROM queue WHERE printer_id=?", (pid,))["n"]
        db.run("INSERT INTO queue(file_id,printer_id,pos,created,batch_id) VALUES(?,?,?,?,?)", (f["id"], pid, pos, time.time(), b["id"]))
        load[pid] += (f["secs"] or 3600) + 300
        done += 1
    return done


def get(bid: int) -> dict | None:
    return db.one("SELECT * FROM batches WHERE id=?", (bid,))


def dispatch(bid: int) -> int:
    b = get(bid)
    if not b or b["status"] != "running":
        return 0
    c = counts(b)
    return enqueue(b, c["unplanned"]) if c["unplanned"] else 0


def after_print(batch_id: int, ok: bool):
    """Wird nach jedem Druck einer Serie aufgerufen: zählt, plant Fehlschläge neu ein, schließt die Serie ab."""
    b = get(batch_id)
    if not b:
        return
    db.run("UPDATE batches SET done=done+?, failed=failed+? WHERE id=?", (1 if ok else 0, 0 if ok else 1, batch_id))
    b = get(batch_id)
    if b["done"] >= b["qty"]:
        db.run("UPDATE batches SET status='done', note='' WHERE id=?", (batch_id,))
        db.log_event(f"Serie „{b['name']}“ ist fertig ({b['done']} Stück)")
        notify.emit("done", f"Serie „{b['name']}“ ist fertig", f"{b['done']} Stück gedruckt, {b['failed']} Fehlschläge.")
    elif b["status"] == "running":
        if not ok and not b["requeue"]:
            db.run("UPDATE batches SET qty=MAX(done,qty-1) WHERE id=?", (batch_id,))  # Fehlschlag zählt nicht mehr zur Soll-Menge
        dispatch(batch_id)
        c = counts(get(batch_id))
        if c["queued"] == 0 and c["running"] == 0 and get(batch_id)["done"] >= get(batch_id)["qty"]:
            db.run("UPDATE batches SET status='done' WHERE id=?", (batch_id,))


def pause_with_note(batch_id: int, note: str):
    db.run("UPDATE batches SET status='paused', note=? WHERE id=?", (note, batch_id))
    b = get(batch_id)
    db.log_event(f"Serie „{b['name']}“ pausiert: {note}")
    notify.emit("error", f"Serie „{b['name']}“ pausiert", note)


_LOCKS: dict[int, asyncio.Lock] = {}


async def auto_step(p: dict):
    """Pro Drucker immer nur ein Durchlauf gleichzeitig (Poller und Aufrufe aus der Oberfläche laufen parallel)."""
    lock = _LOCKS.setdefault(p["id"], asyncio.Lock())
    if lock.locked():
        return False
    async with lock:
        return await _auto_step(p)


async def _auto_step(p: dict):
    """Nur für Drucker mit Auswurf-Automatik: Platte gilt nach dem Druck als frei, der nächste Auftrag der Serie startet von selbst."""
    pid = p["id"]
    if not p.get("auto_clear"):
        return False
    st = service.view(pid).get("state")
    if st in ("done", "cancelled"):
        service.clear_bed(pid)
        st = "idle"
    if st != "idle" or pid in service.RUN:
        return False
    q = db.one("SELECT q.* FROM queue q WHERE q.printer_id=? ORDER BY q.pos,q.id LIMIT 1", (pid,))
    if not q or not q["batch_id"]:
        return False
    b = get(q["batch_id"])
    if not b or b["status"] != "running" or not b["auto"]:
        return False
    f = db.one("SELECT * FROM files WHERE id=?", (q["file_id"],))
    chk = service.stock_check(f, pid)
    if not chk["ok"]:
        pause_with_note(b["id"], chk["text"])
        return False
    try:
        await service.start_job(pid, f["id"], q["id"])
    except Exception as e:
        if pid in service.RUN:  # parallel schon gestartet: kein Grund zu pausieren
            return False
        pause_with_note(b["id"], f"{p['short']}: {e}")
        return False
    return True
