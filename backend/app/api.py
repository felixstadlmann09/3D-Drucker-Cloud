"""Eigene Schnittstelle der Oberfläche (Präfix /v1). Alles außer Anmeldung braucht eine Sitzung."""
import os
import json
import time
import uuid
from typing import Literal

import httpx
from fastapi import APIRouter, Depends, File, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, Field

from . import adapters, auth, backup, config, crypto, db, gcodemeta, guard, notify, preview, production, service, tls
from .adapters import AdapterError

public = APIRouter(prefix="/v1")
router = APIRouter(prefix="/v1", dependencies=[Depends(auth.require_user)])
key_router = APIRouter(prefix="/v1")  # Waage: Schlüssel oder Sitzung


def not_found(x, what="Eintrag"):
    if not x: raise HTTPException(404, f"{what} nicht gefunden.")
    return x


# ───────────── Anmeldung ─────────────
class Login(BaseModel):
    password: str
    name: str = Field("admin", max_length=60)


@public.get("/session")
def session(request: Request):
    u = auth.current_user(request)
    return {"auth_required": config.AUTH, "logged_in": bool(u), "user": u}


@public.post("/login")
def login(body: Login, request: Request, response: Response):
    token = auth.login(body.name, body.password, request.client.host if request.client else "?")
    response.set_cookie(auth.COOKIE, token, httponly=True, samesite="lax", secure=config.COOKIE_SECURE, max_age=auth.SESSION_SECONDS)
    return {"ok": True}


@router.get("/me")
def me(request: Request):
    return request.state.user


class PwChange(BaseModel):
    old: str
    new: str = Field(min_length=10, max_length=200)


@router.post("/me/password")
def me_password(d: PwChange, request: Request):
    u = request.state.user
    row = db.one("SELECT * FROM users WHERE id=?", (u["id"],))
    if not row or not auth.check_pw(d.old, row["pw"]):
        raise HTTPException(422, "Das alte Passwort stimmt nicht.")
    db.run("UPDATE users SET pw=? WHERE id=?", (auth.hash_pw(d.new), u["id"]))
    db.run("DELETE FROM sessions WHERE user_id=? AND token<>?", (u["id"], auth.tok_hash(request.cookies.get(auth.COOKIE, ""))))  # andere Geräte abmelden
    if u["role"] == "admin":
        (config.DATA_DIR / "ERSTES_PASSWORT.txt").unlink(missing_ok=True)  # das Startpasswort ist ersetzt, die Datei nicht mehr nötig
    return {"ok": True}


# ───────────── Benutzer (nur Admin) ─────────────
admin = APIRouter(prefix="/v1", dependencies=[Depends(auth.require_user), Depends(auth.require_admin)])


class UserIn(BaseModel):
    name: str = Field(min_length=1, max_length=60, pattern=r"^[^\s<>&\"']+$")
    password: str = Field(min_length=10, max_length=200)
    role: Literal["admin", "operator", "viewer"] = "viewer"


class UserEdit(BaseModel):
    role: Literal["admin", "operator", "viewer"] | None = None
    password: str | None = Field(None, min_length=10, max_length=200)


def _user_out(u: dict) -> dict:
    return {"id": u["id"], "name": u["name"], "role": u["role"], "role_text": auth.ROLE_TEXT[u["role"]], "created": u["created"]}


def _admins() -> int:
    return db.one("SELECT COUNT(*) AS n FROM users WHERE role='admin'")["n"]


@admin.get("/users")
def users():
    return [_user_out(u) for u in db.q("SELECT * FROM users ORDER BY id")]


@admin.post("/users", status_code=201)
def user_add(d: UserIn):
    if db.one("SELECT id FROM users WHERE lower(name)=lower(?)", (d.name,)):
        raise HTTPException(409, "Diesen Namen gibt es schon.")
    uid = db.run("INSERT INTO users(name,pw,role,created) VALUES(?,?,?,?)", (d.name, auth.hash_pw(d.password), d.role, time.time()))
    db.log_event(f"Konto „{d.name}“ angelegt ({d.role})")
    return _user_out(db.one("SELECT * FROM users WHERE id=?", (uid,)))


@admin.put("/users/{uid}")
def user_edit(uid: int, d: UserEdit):
    u = not_found(db.one("SELECT * FROM users WHERE id=?", (uid,)), "Konto")
    if d.role and d.role != "admin" and u["role"] == "admin" and _admins() <= 1:
        raise HTTPException(409, "Es muss mindestens ein Admin übrig bleiben.")
    if d.role:
        db.run("UPDATE users SET role=? WHERE id=?", (d.role, uid))
    if d.password:
        db.run("UPDATE users SET pw=? WHERE id=?", (auth.hash_pw(d.password), uid))
        db.run("DELETE FROM sessions WHERE user_id=?", (uid,))
    return _user_out(db.one("SELECT * FROM users WHERE id=?", (uid,)))


@admin.delete("/users/{uid}")
def user_del(uid: int, request: Request):
    u = not_found(db.one("SELECT * FROM users WHERE id=?", (uid,)), "Konto")
    if u["id"] == request.state.user["id"]:
        raise HTTPException(409, "Du kannst dich nicht selbst löschen.")
    if u["role"] == "admin" and _admins() <= 1:
        raise HTTPException(409, "Es muss mindestens ein Admin übrig bleiben.")
    db.run("DELETE FROM sessions WHERE user_id=?", (uid,))
    db.run("DELETE FROM users WHERE id=?", (uid,))
    db.log_event(f"Konto „{u['name']}“ gelöscht")
    return {"ok": True}


# ───────────── Benachrichtigungen (nur Admin) ─────────────
class NotifyIn(BaseModel):
    kind: Literal["discord", "ntfy", "email", "webhook"]
    name: str = Field(min_length=1, max_length=60)
    cfg: dict[str, str] = {}
    on_done: bool = True
    on_error: bool = True
    on_low: bool = True
    enabled: bool = True


def _cfg_merge(kind: str, new: dict, old: dict) -> dict:
    spec = notify.FIELDS[kind]
    out = {}
    for k, secret in spec.items():
        v = (new.get(k) or "").strip()
        out[k] = v if v or not secret else old.get(k, "")  # leeres Geheimfeld = behalten
    return out


@admin.get("/notify")
def notify_list():
    return {"channels": [notify.public(c) for c in db.q("SELECT * FROM notify ORDER BY id")], "kinds": notify.KINDS}


@admin.post("/notify", status_code=201)
def notify_add(d: NotifyIn):
    cid = db.run("INSERT INTO notify(kind,name,cfg,on_done,on_error,on_low,enabled) VALUES(?,?,?,?,?,?,?)",
                 (d.kind, d.name.strip(), crypto.enc(json.dumps(_cfg_merge(d.kind, d.cfg, {}))), int(d.on_done), int(d.on_error), int(d.on_low), int(d.enabled)))
    return notify.public(db.one("SELECT * FROM notify WHERE id=?", (cid,)))


@admin.put("/notify/{cid}")
def notify_edit(cid: int, d: NotifyIn):
    c = not_found(db.one("SELECT * FROM notify WHERE id=?", (cid,)), "Kanal")
    cfg = _cfg_merge(c["kind"], d.cfg, json.loads(c["cfg"] or "{}"))
    db.run("UPDATE notify SET name=?,cfg=?,on_done=?,on_error=?,on_low=?,enabled=? WHERE id=?",
           (d.name.strip(), crypto.enc(json.dumps(cfg)), int(d.on_done), int(d.on_error), int(d.on_low), int(d.enabled), cid))
    return notify.public(db.one("SELECT * FROM notify WHERE id=?", (cid,)))


@admin.delete("/notify/{cid}")
def notify_del(cid: int):
    not_found(db.one("SELECT * FROM notify WHERE id=?", (cid,)), "Kanal")
    db.run("DELETE FROM notify WHERE id=?", (cid,))
    return {"ok": True}


@admin.post("/notify/{cid}/test")
async def notify_test(cid: int):
    c = not_found(db.one("SELECT * FROM notify WHERE id=?", (cid,)), "Kanal")
    try:
        await notify.deliver(c["kind"], json.loads(c["cfg"] or "{}"), "Test von der Drucker-Cloud", "Wenn du das liest, funktioniert diese Benachrichtigung.")
    except ValueError as e:
        raise HTTPException(422, str(e))
    return {"ok": True}


@public.post("/logout")
def logout(request: Request, response: Response):
    auth.logout(request.cookies.get(auth.COOKIE, ""))
    response.delete_cookie(auth.COOKIE)
    return {"ok": True}


# ───────────── Drucker ─────────────
class PrinterIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    kind: Literal["fdm", "resin"] = "fdm"
    link: str = Field("Moonraker", max_length=40)
    auto_clear: bool = False
    addr: str = Field("", max_length=200)
    cam: str = Field("", max_length=300)
    api_key: str = Field("", max_length=200)
    short: str = Field("", max_length=40)
    bed_x: float = 220
    bed_y: float = 220
    bed_z: float = 250


def printer_out(p: dict) -> dict:
    st = service.view(p["id"])
    r = service.RUN.get(p["id"]) or {}
    fid = r.get("file_id") or ((db.one("SELECT id FROM files WHERE name=? ORDER BY id DESC", (st.get("file"),)) or {}).get("id") if st.get("file") else None)
    nxt = db.one("SELECT q.id, f.name FROM queue q JOIN files f ON f.id=q.file_id WHERE q.printer_id=? ORDER BY q.pos,q.id LIMIT 1", (p["id"],))
    return {**{k: p[k] for k in ("id", "name", "short", "kind", "link", "addr", "cam", "hours", "bed_x", "bed_y", "bed_z")},
            "auto_clear": bool(p.get("auto_clear")),
            "has_key": bool(p["api_key"]), "live": st, "file_id": fid, "started": r.get("started"), "next": nxt,
            "materials": [{"id": m["id"], "material": m["material"], "color_name": m["color_name"]}
                          for m in db.q("SELECT * FROM materials WHERE at_type='printer' AND at_id=?", (p["id"],))]}


@router.get("/printers")
def printers():
    return [printer_out(p) for p in db.q("SELECT * FROM printers ORDER BY id")]


@router.get("/links")
def links():
    """Verbindungsarten für das Formular, eingebaute und per Plugin nachinstallierte."""
    return [{"name": n, "label": adapters.LABELS.get(n, n), "plugin": adapters.PLUGINS.get(n)} for n in adapters.LINKS]


async def _guard(d: PrinterIn, api_key: str):
    if d.link not in adapters.LINKS:
        raise HTTPException(422, f"Unbekannte Verbindungsart: {d.link}")
    msg = guard.check_static(d.name, d.addr, d.link, d.cam) or await service.probe(d.link, d.addr, api_key)
    if msg: raise HTTPException(422, msg)


@admin.post("/printers", status_code=201)
async def printer_add(d: PrinterIn):
    await _guard(d, d.api_key)
    if d.link not in ("Simulator", "Datei", "Anycubic", "Creality", "Elegoo") and not d.addr.strip():
        raise HTTPException(422, "Adresse im Heimnetz fehlt.")
    name = d.name.strip()
    pid = db.run("INSERT INTO printers(name,short,kind,link,addr,cam,api_key,bed_x,bed_y,bed_z,auto_clear,created) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                 (name, (d.short or name).strip(), d.kind, d.link, d.addr.strip(), d.cam.strip(), crypto.enc(d.api_key), d.bed_x, d.bed_y, d.bed_z, int(d.auto_clear), time.time()))
    items = ([("FEP-Folie prüfen oder tauschen", 80, "care"), ("Resinwanne reinigen", 40, "care"), ("Z-Achse schmieren", 200, "care"),
              ("Belichtungszeit kalibrieren (Testdruck)", 100, "cal"), ("Bauplatte nivellieren", 150, "cal")] if d.kind == "resin" else
             [("Verbindungen, Achsen und Zahnräder auf Spiel prüfen (Lego-Teile lockern sich)", 40, "care"), ("Zahnräder und Führungen reinigen", 100, "care"),
              ("Düse prüfen oder tauschen", 300, "care"), ("Maßtest: 20-mm-Würfel drucken und nachmessen", 100, "cal"), ("Druckbett kalibrieren (Z-Offset)", 150, "cal")]
             if d.link == "Eigenbau" else
             [("Druckplatte gründlich reinigen", 50, "care"), ("Düse prüfen oder tauschen", 300, "care"), ("Druckbett kalibrieren (Z-Offset)", 150, "cal")])
    for n, ev, kind in items:
        db.run("INSERT INTO care(name,printer_id,every,since,last,kind) VALUES(?,?,?,?,?,?)", (n, pid, ev, 0, time.time(), kind))
    db.log_event(f"{name} hinzugefügt")
    await service.poll_printer(service.printer(pid))  # sofort Status holen, nicht erst nach ein paar Sekunden
    return printer_out(service.printer(pid))


@admin.put("/printers/{pid}")
async def printer_edit(pid: int, d: PrinterIn):
    p = not_found(service.printer(pid), "Drucker")
    key = d.api_key or p["api_key"]
    await _guard(d, key)
    db.run("UPDATE printers SET name=?,short=?,link=?,addr=?,cam=?,api_key=?,bed_x=?,bed_y=?,bed_z=?,auto_clear=? WHERE id=?",
           (d.name.strip(), (d.short or d.name).strip(), d.link, d.addr.strip(), d.cam.strip(), crypto.enc(key), d.bed_x, d.bed_y, d.bed_z, int(d.auto_clear), pid))
    await service.poll_printer(service.printer(pid))
    return printer_out(service.printer(pid))


@admin.delete("/printers/{pid}")
def printer_del(pid: int):
    p = not_found(service.printer(pid), "Drucker")
    if service.view(pid).get("state") in service.BUSY:
        raise HTTPException(409, "Der Drucker arbeitet noch. Brich den Druck zuerst ab.")
    with db.tx() as c:
        c.execute("DELETE FROM queue WHERE printer_id=?", (pid,))
        for t in ("care",):
            c.execute(f"DELETE FROM {t} WHERE printer_id=?", (pid,))
        c.execute("UPDATE files SET printer_id=NULL WHERE printer_id=?", (pid,))
        c.execute("UPDATE materials SET at_type='', at_id=NULL WHERE at_type='printer' AND at_id=?", (pid,))
        c.execute("UPDATE parts SET printer_id=NULL WHERE printer_id=?", (pid,))
        c.execute("DELETE FROM printers WHERE id=?", (pid,))
    db.log_event(f"{p['short']} entfernt")
    return {"ok": True}


@router.get("/printers/{pid}/temps")
def printer_temps(pid: int):
    return [list(x) for x in service.TEMPS.get(pid, [])]


async def _act(pid: int, fn: str, *a, **k):
    p = not_found(service.printer(pid), "Drucker")
    try:
        await getattr(service.adapter_for(p), fn)(*a, **k)
    except AdapterError as e:
        raise HTTPException(502, str(e))
    await service.poll_printer(p)
    return printer_out(service.printer(pid))


@router.post("/printers/{pid}/pause")
async def pause(pid: int): return await _act(pid, "pause")


@router.post("/printers/{pid}/resume")
async def resume(pid: int): return await _act(pid, "fortsetzen")


@router.post("/printers/{pid}/cancel")
async def cancel(pid: int): return await _act(pid, "abbrechen")


@router.post("/printers/{pid}/clear")
def clear(pid: int):
    p = not_found(service.printer(pid), "Drucker")
    if service.view(pid).get("state") in service.BUSY:
        raise HTTPException(409, "Der Drucker druckt noch.")
    service.clear_bed(pid)
    db.log_event(f"{p['short']} ist bereit")
    return printer_out(p)


class Temps(BaseModel):
    nozzle: float | None = Field(None, ge=0, le=320)
    bed: float | None = Field(None, ge=0, le=130)


@router.post("/printers/{pid}/temps")
async def temps(pid: int, t: Temps): return await _act(pid, "temperatur_setzen", nozzle=t.nozzle, bed=t.bed)


class Pct(BaseModel):
    value: int = Field(ge=0, le=200)


@router.post("/printers/{pid}/speed")
async def speed(pid: int, v: Pct): return await _act(pid, "geschwindigkeit_setzen", max(10, v.value))


@router.post("/printers/{pid}/fan")
async def fan(pid: int, v: Pct): return await _act(pid, "luefter_setzen", min(100, v.value))


class Start(BaseModel):
    file_id: int


@router.post("/printers/{pid}/start")
async def start(pid: int, s: Start):
    try:
        await service.start_job(pid, s.file_id)
    except AdapterError as e:
        raise HTTPException(409, str(e))
    await service.poll_printer(service.printer(pid))
    return printer_out(service.printer(pid))


@router.get("/printers/{pid}/camera")
async def camera(pid: int):
    p = not_found(service.printer(pid), "Drucker")
    url = await service.adapter_for(p).kamera_url()
    if not url: raise HTTPException(404, "Keine Kamera eingetragen.")
    if "://" not in url: url = "http://" + url
    client = httpx.AsyncClient(timeout=httpx.Timeout(8, read=None))
    try:
        req = client.build_request("GET", url)
        r = await client.send(req, stream=True)
    except httpx.HTTPError:
        await client.aclose()
        raise HTTPException(502, "Kamera nicht erreichbar.")

    async def gen():
        try:
            async for chunk in r.aiter_raw():
                yield chunk
        finally:
            await r.aclose(); await client.aclose()
    return StreamingResponse(gen(), media_type=r.headers.get("content-type", "multipart/x-mixed-replace"))


# ───────────── Dateien ─────────────
def file_out(f: dict) -> dict:
    return {**f, "stored": None, "printer": (service.printer(f["printer_id"]) or {}).get("short") if f["printer_id"] else None}


async def store_upload(up: UploadFile, source: str, printer_id: int | None = None) -> dict:
    name = service.safe_name(up.filename or "datei")
    kind = gcodemeta.kind_of(name)
    if not kind: raise HTTPException(422, "Bitte eine G-Code- oder Resin-Datei wählen (.gcode, .ctb, .goo, .pwmx …).")
    stored = uuid.uuid4().hex
    path = config.FILES_DIR / stored
    limit, size = config.MAX_UPLOAD_MB * 1024 * 1024, 0
    try:
        with open(path, "wb") as out:
            while chunk := await up.read(1024 * 1024):
                size += len(chunk)
                if size > limit: raise HTTPException(413, f"Datei ist größer als {config.MAX_UPLOAD_MB} MB.")
                out.write(chunk)
        meta = gcodemeta.parse(str(path)) if kind == "fdm" else {"secs": None, "grams": None, "layers": None, "material": "", "color": "#A9B0B5", "printer_model": ""}
    except BaseException:
        path.unlink(missing_ok=True)
        raise
    ps = db.q("SELECT * FROM printers")
    pid = printer_id
    if pid is None:
        if kind == "fdm": pid = gcodemeta.match_printer(meta["printer_model"], ps)
        else:
            r = [p for p in ps if p["kind"] == "resin"]
            pid = r[0]["id"] if len(r) == 1 else None
    fid = db.run("INSERT INTO files(name,stored,printer_id,kind,material,color,secs,layers,grams,size,source,created) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                 (name, stored, pid, kind, meta["material"], meta["color"], meta["secs"], meta["layers"], meta["grams"], size, source, time.time()))
    db.log_event(f"{name} hochgeladen" if source == "upload" else f"{name} von {source} empfangen")
    return db.one("SELECT * FROM files WHERE id=?", (fid,))


@router.get("/files")
def files():
    return [file_out(f) for f in db.q("SELECT * FROM files ORDER BY id DESC")]


@router.post("/files", status_code=201)
async def file_upload(file: UploadFile = File(...)):
    return file_out(await store_upload(file, "upload"))


class FileEdit(BaseModel):
    printer_id: int | None = None


@router.put("/files/{fid}")
def file_edit(fid: int, d: FileEdit):
    f = not_found(db.one("SELECT * FROM files WHERE id=?", (fid,)), "Datei")
    if d.printer_id is not None:
        p = not_found(service.printer(d.printer_id), "Drucker")
        if p["kind"] != f["kind"]: raise HTTPException(422, "Art von Drucker und Datei passen nicht zusammen.")
    db.run("UPDATE files SET printer_id=? WHERE id=?", (d.printer_id, fid))
    return file_out(db.one("SELECT * FROM files WHERE id=?", (fid,)))


@router.delete("/files/{fid}")
def file_del(fid: int):
    f = not_found(db.one("SELECT * FROM files WHERE id=?", (fid,)), "Datei")
    with db.tx() as c:
        c.execute("DELETE FROM queue WHERE file_id=?", (fid,))
        c.execute("DELETE FROM batch_files WHERE file_id=?", (fid,))
        c.execute("DELETE FROM files WHERE id=?", (fid,))
    (config.FILES_DIR / f["stored"]).unlink(missing_ok=True)
    (config.FILES_DIR / (f["stored"] + ".preview.json")).unlink(missing_ok=True)
    return {"ok": True}


@router.get("/files/{fid}/download")
def file_download(fid: int):
    f = not_found(db.one("SELECT * FROM files WHERE id=?", (fid,)), "Datei")
    return FileResponse(config.FILES_DIR / f["stored"], filename=f["name"])


@router.get("/files/{fid}/preview")
def file_preview(fid: int):
    f = not_found(db.one("SELECT * FROM files WHERE id=?", (fid,)), "Datei")
    if f["kind"] != "fdm":
        raise HTTPException(404, "Für Resin-Dateien gibt es keine Vorschau.")
    res = preview.cached(str(config.FILES_DIR / f["stored"]))
    if not res:
        raise HTTPException(404, "In dieser Datei sind keine Druckwege lesbar.")
    return res


@router.get("/files/{fid}/check")
def file_check(fid: int, printer_id: int | None = None):
    f = not_found(db.one("SELECT * FROM files WHERE id=?", (fid,)), "Datei")
    return service.stock_check(f, printer_id or f["printer_id"])


# ───────────── Warteschlange ─────────────
class QueueIn(BaseModel):
    file_id: int
    printer_id: int


@router.get("/queue")
def queue():
    out = []
    for p in db.q("SELECT * FROM printers ORDER BY id"):
        st = service.view(p["id"])
        t = time.time() + (st.get("remaining") or 0)
        items = []
        for q in db.q("SELECT q.id AS qid, q.file_id, f.name, f.material, f.secs FROM queue q JOIN files f ON f.id=q.file_id WHERE q.printer_id=? ORDER BY q.pos,q.id", (p["id"],)):
            t += (q["secs"] or 0) + 300
            items.append({"id": q["qid"], "file_id": q["file_id"], "name": q["name"], "material": q["material"], "secs": q["secs"], "eta": t if q["secs"] else None})
        out.append({"printer_id": p["id"], "name": p["name"], "short": p["short"], "state": st.get("state"), "file": st.get("file"), "remaining": st.get("remaining"), "items": items})
    return out


@router.post("/queue", status_code=201)
def queue_add(d: QueueIn):
    f = not_found(db.one("SELECT * FROM files WHERE id=?", (d.file_id,)), "Datei")
    p = not_found(service.printer(d.printer_id), "Drucker")
    if f["printer_id"] and f["printer_id"] != p["id"]: raise HTTPException(422, "Datei ist für einen anderen Drucker vorbereitet.")
    if f["kind"] != p["kind"]: raise HTTPException(422, "Art von Drucker und Datei passen nicht zusammen.")
    pos = (db.one("SELECT COALESCE(MAX(pos),0)+1 AS n FROM queue WHERE printer_id=?", (p["id"],)) or {"n": 1})["n"]
    qid = db.run("INSERT INTO queue(file_id,printer_id,pos,created) VALUES(?,?,?,?)", (f["id"], p["id"], pos, time.time()))
    db.log_event(f"{f['name']} für {p['short']} eingereiht")
    return {"id": qid}


@router.delete("/queue/{qid}")
def queue_del(qid: int):
    db.run("DELETE FROM queue WHERE id=?", (qid,))
    return {"ok": True}


class Move(BaseModel):
    dir: Literal[-1, 1]


@router.post("/queue/{qid}/move")
def queue_move(qid: int, m: Move):
    me = not_found(db.one("SELECT * FROM queue WHERE id=?", (qid,)), "Auftrag")
    rows = db.q("SELECT * FROM queue WHERE printer_id=? ORDER BY pos,id", (me["printer_id"],))
    i = next(i for i, r in enumerate(rows) if r["id"] == qid)
    j = i + m.dir
    if 0 <= j < len(rows):
        rows[i], rows[j] = rows[j], rows[i]
        with db.tx() as c:
            for n, r in enumerate(rows): c.execute("UPDATE queue SET pos=? WHERE id=?", (n + 1, r["id"]))
    return {"ok": True}


@router.post("/printers/{pid}/start-next")
async def start_next(pid: int):
    q = db.one("SELECT * FROM queue WHERE printer_id=? ORDER BY pos,id LIMIT 1", (pid,))
    if not q: raise HTTPException(404, "Die Warteschlange ist leer.")
    try:
        await service.start_job(pid, q["file_id"], q["id"])
    except AdapterError as e:
        raise HTTPException(409, str(e))
    await service.poll_printer(service.printer(pid))
    return printer_out(service.printer(pid))


@router.get("/history")
def history():
    return db.q("SELECT * FROM history ORDER BY ended DESC LIMIT 300")


# ───────────── Produktion (Serien) ─────────────
class BatchIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    qty: int = Field(ge=1, le=10000)
    file_ids: list[int] = Field(min_length=1, max_length=20)
    requeue: bool = True
    auto: bool = True


def batch_out(b: dict) -> dict:
    fs = production.files_of(b["id"])
    c = production.counts(b)
    open_n = max(0, b["qty"] - b["done"])
    avg = (sum(f["secs"] or 3600 for f in fs) / len(fs)) if fs else 0
    grams = (sum(f["grams"] or 0 for f in fs) / len(fs)) if fs else 0
    return {**b, **c, "files": [{"id": f["id"], "name": f["name"], "kind": f["kind"]} for f in fs],
            "secs_left": int(open_n * avg), "material_left": round(open_n * grams, 1),
            "unit": "ml" if fs and fs[0]["kind"] == "resin" else "g"}


def _batch(bid: int) -> dict:
    return not_found(production.get(bid), "Serie")


@router.get("/batches")
def batches():
    return [batch_out(b) for b in db.q("SELECT * FROM batches ORDER BY id DESC")]


@router.post("/batches", status_code=201)
def batch_add(d: BatchIn):
    fs = [db.one("SELECT * FROM files WHERE id=?", (i,)) for i in dict.fromkeys(d.file_ids)]
    if any(f is None for f in fs):
        raise HTTPException(404, "Eine der Dateien gibt es nicht mehr.")
    if len({f["kind"] for f in fs}) > 1:
        raise HTTPException(422, "Eine Serie kann nicht FDM- und Resin-Dateien mischen.")
    if not db.q("SELECT id FROM printers WHERE kind=?", (fs[0]["kind"],)):
        raise HTTPException(422, "Für diese Dateiart gibt es keinen passenden Drucker.")
    bid = db.run("INSERT INTO batches(name,qty,requeue,auto,created) VALUES(?,?,?,?,?)",
                 (d.name.strip(), d.qty, int(d.requeue), int(d.auto), time.time()))
    for f in fs:
        db.run("INSERT INTO batch_files(batch_id,file_id) VALUES(?,?)", (bid, f["id"]))
    db.log_event(f"Serie „{d.name.strip()}“ angelegt ({d.qty} Stück)")
    return batch_out(production.get(bid))


@router.post("/batches/{bid}/{action}")
async def batch_action(bid: int, action: Literal["start", "pause", "resume", "stop", "redistribute"]):
    b = _batch(bid)
    if action in ("start", "resume"):
        if b["status"] == "done":
            raise HTTPException(409, "Die Serie ist schon fertig.")
        db.run("UPDATE batches SET status='running', note='' WHERE id=?", (bid,))
        production.dispatch(bid)
        for p in db.q("SELECT * FROM printers WHERE auto_clear=1"):
            await service.poll_printer(p)
    elif action == "pause":
        db.run("UPDATE batches SET status='paused' WHERE id=?", (bid,))
    elif action == "stop":
        db.run("DELETE FROM queue WHERE batch_id=?", (bid,))
        db.run("UPDATE batches SET status='stopped' WHERE id=?", (bid,))
    elif action == "redistribute":
        db.run("DELETE FROM queue WHERE batch_id=?", (bid,))
        if b["status"] == "running":
            production.dispatch(bid)
    return batch_out(production.get(bid))


@router.delete("/batches/{bid}")
def batch_del(bid: int):
    b = _batch(bid)
    if production.counts(b)["running"]:
        raise HTTPException(409, "Ein Druck dieser Serie läuft noch. Stoppe die Serie und brich den Druck ab.")
    with db.tx() as c:
        c.execute("DELETE FROM queue WHERE batch_id=?", (bid,))
        c.execute("DELETE FROM batch_files WHERE batch_id=?", (bid,))
        c.execute("DELETE FROM batches WHERE id=?", (bid,))
    return {"ok": True}


# ───────────── Material, Trockner, Waage ─────────────
class MatIn(BaseModel):
    kind: Literal["fdm", "resin"] = "fdm"
    material: str = Field(min_length=1, max_length=60)
    brand: str = Field("", max_length=60)
    color_name: str = Field("", max_length=40)
    color: str = Field("#888888", pattern=r"^#[0-9a-fA-F]{6}$")
    total: float = Field(1000, gt=0, le=100000)
    left: float = Field(1000, ge=0, le=100000)
    tare: float = Field(230, ge=0, le=5000)
    place: str = Field("", max_length=60)


@router.get("/materials")
def materials():
    return db.q("SELECT * FROM materials ORDER BY kind, material, id")


@router.post("/materials", status_code=201)
def mat_add(d: MatIn):
    left = min(d.left, d.total)
    i = db.run("INSERT INTO materials(kind,material,brand,color_name,color,total,left,tare,place) VALUES(?,?,?,?,?,?,?,?,?)",
               (d.kind, d.material.strip(), d.brand.strip(), d.color_name.strip(), d.color, d.total, left, d.tare, d.place.strip()))
    return db.one("SELECT * FROM materials WHERE id=?", (i,))


@router.put("/materials/{mid}")
def mat_edit(mid: int, d: MatIn):
    not_found(db.one("SELECT 1 AS x FROM materials WHERE id=?", (mid,)), "Material")
    db.run("UPDATE materials SET material=?,brand=?,color_name=?,color=?,total=?,left=?,tare=?,place=? WHERE id=?",
           (d.material.strip(), d.brand.strip(), d.color_name.strip(), d.color, d.total, min(d.left, d.total), d.tare, d.place.strip(), mid))
    return db.one("SELECT * FROM materials WHERE id=?", (mid,))


@router.delete("/materials/{mid}")
def mat_del(mid: int):
    db.run("DELETE FROM materials WHERE id=?", (mid,))
    return {"ok": True}


class Assign(BaseModel):
    at_type: Literal["", "printer", "dryer"] = ""
    at_id: int | None = None
    place: str = ""


@router.post("/materials/{mid}/assign")
def mat_assign(mid: int, a: Assign):
    m = not_found(db.one("SELECT * FROM materials WHERE id=?", (mid,)), "Material")
    busy = lambda i: service.view(i).get("state") in service.BUSY
    if a.at_type == "printer":
        p = not_found(service.printer(a.at_id or 0), "Drucker")
        if p["kind"] != m["kind"]: raise HTTPException(422, "Resin gehört in Resin-Drucker, Filament in Filament-Drucker.")
    elif a.at_type == "dryer":
        if m["kind"] == "resin": raise HTTPException(422, "Resin kommt nicht in den Trockner.")
        not_found(db.one("SELECT 1 AS x FROM dryers WHERE id=?", (a.at_id or 0,)), "Trockner")
    else:
        a.at_id = None
    same = (m["at_type"], m["at_id"]) == (a.at_type, a.at_id)
    if not same:
        if m["at_type"] == "printer" and busy(m["at_id"]): raise HTTPException(409, "Der Drucker arbeitet noch. Wechsle das Material erst danach.")
        if a.at_type == "printer" and busy(a.at_id) and db.one("SELECT 1 AS x FROM materials WHERE at_type='printer' AND at_id=? AND kind=? AND id!=?", (a.at_id, m["kind"], mid)):
            raise HTTPException(409, "Der Drucker arbeitet noch. Wechsle das Material erst danach.")
    with db.tx() as c:
        if a.at_type == "printer":  # pro Drucker nur eine Spule dieser Art
            c.execute("UPDATE materials SET at_type='',at_id=NULL WHERE at_type='printer' AND at_id=? AND kind=? AND id!=?", (a.at_id, m["kind"], mid))
        c.execute("UPDATE materials SET at_type=?,at_id=?,place=? WHERE id=?", (a.at_type, a.at_id, a.place or m["place"], mid))
    return db.one("SELECT * FROM materials WHERE id=?", (mid,))


class Weigh(BaseModel):
    gross: float | None = Field(None, ge=0, le=20000)
    tare: float | None = Field(None, ge=0, le=5000)


@router.post("/materials/{mid}/weigh")
def mat_weigh(mid: int, w: Weigh):
    """Restmenge = Messwert minus Leergewicht. Bei Resin: Gramm durch 1,1 = Milliliter."""
    m = not_found(db.one("SELECT * FROM materials WHERE id=?", (mid,)), "Material")
    gross = w.gross
    if gross is None:
        last = db.get_setting("scale_last")
        if not last: raise HTTPException(409, "Die Waage hat noch nichts gemeldet.")
        gross = float(last.split(",")[0])
    tare = m["tare"] if w.tare is None else w.tare
    net = max(0.0, gross - tare)
    left = net / 1.1 if m["kind"] == "resin" else net
    left = min(m["total"], round(left))
    db.run("UPDATE materials SET left=?,tare=?,weighed=?,est=0 WHERE id=?", (left, tare, time.time(), mid))
    db.log_event(f"{m['material']} {m['color_name']} gewogen: {left:g} {'ml' if m['kind'] == 'resin' else 'g'} übrig")
    return db.one("SELECT * FROM materials WHERE id=?", (mid,))


class Reading(BaseModel):
    grams: float = Field(ge=0, le=20000)


@key_router.post("/scale/reading", dependencies=[Depends(auth.require_key)])
def scale_reading(r: Reading):
    """Hier meldet der ESP32 (HX711) sein Gewicht. Header X-Api-Key nötig."""
    db.set_setting("scale_last", f"{r.grams},{time.time()}")
    return {"ok": True}


@router.get("/scale/last")
def scale_last():
    last = db.get_setting("scale_last")
    if not last: return {"grams": None, "at": None}
    g, t = last.split(",")
    return {"grams": float(g), "at": float(t)}


class DryerIn(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    temp: int = Field(0, ge=0, le=90)


@router.get("/dryers")
def dryers(): return db.q("SELECT * FROM dryers ORDER BY id")


@router.post("/dryers", status_code=201)
def dryer_add(d: DryerIn):
    return db.one("SELECT * FROM dryers WHERE id=?", (db.run("INSERT INTO dryers(name,temp) VALUES(?,?)", (d.name.strip(), d.temp)),))


@router.put("/dryers/{did}")
def dryer_edit(did: int, d: DryerIn):
    not_found(db.one("SELECT 1 AS x FROM dryers WHERE id=?", (did,)), "Trockner")
    db.run("UPDATE dryers SET name=?,temp=? WHERE id=?", (d.name.strip(), d.temp, did))
    return db.one("SELECT * FROM dryers WHERE id=?", (did,))


@router.delete("/dryers/{did}")
def dryer_del(did: int):
    with db.tx() as c:
        c.execute("UPDATE materials SET at_type='',at_id=NULL WHERE at_type='dryer' AND at_id=?", (did,))
        c.execute("DELETE FROM dryers WHERE id=?", (did,))
    return {"ok": True}


# ───────────── Ersatzteile, Wartung ─────────────
class PartIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    printer_id: int | None = None
    n: int = Field(0, ge=0, le=100000)
    min_n: int = Field(1, ge=0, le=100000)


@router.get("/parts")
def parts(): return db.q("SELECT * FROM parts ORDER BY name")


@router.post("/parts", status_code=201)
def part_add(d: PartIn):
    return db.one("SELECT * FROM parts WHERE id=?", (db.run("INSERT INTO parts(name,printer_id,n,min_n) VALUES(?,?,?,?)", (d.name.strip(), d.printer_id, d.n, d.min_n)),))


@router.put("/parts/{pid}")
def part_edit(pid: int, d: PartIn):
    not_found(db.one("SELECT 1 AS x FROM parts WHERE id=?", (pid,)), "Ersatzteil")
    db.run("UPDATE parts SET name=?,printer_id=?,n=?,min_n=? WHERE id=?", (d.name.strip(), d.printer_id, d.n, d.min_n, pid))
    return db.one("SELECT * FROM parts WHERE id=?", (pid,))


@router.delete("/parts/{pid}")
def part_del(pid: int):
    with db.tx() as c:
        c.execute("UPDATE care SET part_id=NULL WHERE part_id=?", (pid,))
        c.execute("DELETE FROM parts WHERE id=?", (pid,))
    return {"ok": True}


class CareIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    printer_id: int
    every: float = Field(gt=0, le=100000)
    kind: Literal["care", "cal"] = "care"
    part_id: int | None = None


@router.get("/care")
def care_list():
    return db.q("SELECT c.*, p.short AS printer FROM care c JOIN printers p ON p.id=c.printer_id ORDER BY (c.every-c.since)")


@router.post("/care", status_code=201)
def care_add(d: CareIn):
    not_found(service.printer(d.printer_id), "Drucker")
    i = db.run("INSERT INTO care(name,printer_id,every,since,last,kind,part_id) VALUES(?,?,?,?,?,?,?)", (d.name.strip(), d.printer_id, d.every, 0, time.time(), d.kind, d.part_id))
    return db.one("SELECT * FROM care WHERE id=?", (i,))


@router.delete("/care/{cid}")
def care_del(cid: int):
    db.run("DELETE FROM care WHERE id=?", (cid,))
    return {"ok": True}


@router.post("/care/{cid}/done")
def care_done(cid: int):
    c = not_found(db.one("SELECT * FROM care WHERE id=?", (cid,)), "Aufgabe")
    with db.tx() as t:
        t.execute("UPDATE care SET since=0,last=? WHERE id=?", (time.time(), cid))
        if c["part_id"]: t.execute("UPDATE parts SET n=MAX(0,n-1) WHERE id=?", (c["part_id"],))
    p = service.printer(c["printer_id"])
    db.log_event(f"{c['name']} bei {p['short'] if p else '?'} {'kalibriert' if c['kind'] == 'cal' else 'erledigt'}")
    return {"ok": True}


# ───────────── Übersicht, Slicer-Infos ─────────────
@router.get("/overview")
def overview():
    todos = []
    for c in db.q("SELECT c.*, p.short AS printer FROM care c JOIN printers p ON p.id=c.printer_id"):
        rest = c["every"] - c["since"]
        if rest < c["every"] * 0.1:
            todos.append({"text": c["name"], "sub": f"{c['printer']}, " + ("fällig" if rest <= 0 else f"in {max(1, round(rest))} Druckstunden"), "level": "red" if rest <= 0 else "amber", "go": "care"})
    for p in db.q("SELECT * FROM parts WHERE n=0"):
        todos.append({"text": f"{p['name']} nachkaufen", "sub": "Kein Ersatzteil mehr da", "level": "red", "go": "care"})
    for m in db.q("SELECT * FROM materials WHERE left<=150"):
        todos.append({"text": f"{m['material']} {m['color_name']} nachkaufen", "sub": f"Noch {round(m['left'])} {'ml' if m['kind'] == 'resin' else 'g'}", "level": "red" if not m["left"] else "amber", "go": "material"})
    return {"todos": todos[:6], "events": db.q("SELECT * FROM events ORDER BY id DESC LIMIT 8"),
            "due_care": sum(1 for c in db.q("SELECT every,since FROM care") if c["since"] >= c["every"]),
            "queue_len": (db.one("SELECT COUNT(*) AS n FROM queue") or {"n": 0})["n"]}


@router.get("/slicer")
def slicer_info(request: Request):
    return {"api_key": db.get_setting("api_key") if request.state.user["role"] != "viewer" else "", "cloud_slicer": bool(config.SLICER_URL),
            "base_url": str(request.base_url).rstrip("/")}


# ───────────── System ─────────────
@admin.get("/system")
def system():
    counts = {t: (db.one(f"SELECT COUNT(*) AS n FROM {t}") or {"n": 0})["n"] for t in ("printers", "files", "materials", "history", "queue")}
    used = sum(f.stat().st_size for f in config.FILES_DIR.glob("*") if f.is_file())
    return {"version": "0.7.0", **db.info(),
            "files_size": used, "counts": counts, "backups": backup.list_backups(),
            "last_backup": float(db.get_setting("last_backup", "0") or 0) or None, "security": security_info()}


def security_info() -> dict:
    raw = [r["pw"] for r in db.q("SELECT pw FROM users")]
    return {"passwords": "scrypt (N=32768), pro Passwort eigenes Salz", "passwords_ok": all(p.startswith("s2$") for p in raw),
            "secrets": "AES-256-GCM", "key_source": crypto.key_source(),
            "tls": config.TLS, "tls_text": "HTTPS (TLS 1.2 oder neuer), selbst erzeugtes Zertifikat" if config.TLS else "aus (nur hinter eigenem HTTPS-Proxy sinnvoll)",
            "cookie_secure": config.COOKIE_SECURE, "fingerprint": tls.fingerprint() if config.TLS else None}


@admin.get("/system/cert")
def system_cert():
    cert, _ = tls.paths()
    if not cert.exists():
        raise HTTPException(404, "HTTPS ist nicht eingeschaltet.")
    return FileResponse(cert, media_type="application/x-pem-file", filename="drucker-cloud.pem")


@admin.post("/system/backup", status_code=201)
def system_backup():
    return backup.make_backup()
