"""OctoPrint-kompatible Schnittstelle: OrcaSlicer, PrusaSlicer, SuperSlicer und Cura können G-Code direkt senden.
Die Datei landet unter "Dateien". Mit print=true wird sie zusätzlich eingereiht, aber NICHT automatisch gestartet
(Sicherheit: erst muss jemand prüfen, dass das Druckbett leer ist)."""
import time

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile

from . import auth, db, service
from .api import file_out, store_upload

router = APIRouter(prefix="/api", dependencies=[Depends(auth.require_key)])


@router.get("/version")
def version():
    return {"api": "0.1", "server": "1.9.0", "text": "OctoPrint 1.9.0 (Drucker-Cloud)"}


@router.get("/printer")
def printer_state():
    return {"temperature": {}, "state": {"text": "Operational", "flags": {"operational": True, "ready": True, "printing": False}}}


@router.get("/job")
def job():
    return {"job": {"file": {"name": None}}, "progress": {"completion": None}, "state": "Operational"}


@router.get("/files")
def files():
    fs = db.q("SELECT name,size,created FROM files ORDER BY id DESC")
    return {"files": [{"name": f["name"], "display": f["name"], "origin": "local", "size": f["size"], "date": int(f["created"])} for f in fs], "free": 0}


@router.post("/files/local", status_code=201)
async def upload(file: UploadFile = File(...), print_: str = Form("false", alias="print"), select: str = Form("false")):
    f = await store_upload(file, "Slicer (OctoPrint-Schnittstelle)")
    if print_.lower() == "true" and f["printer_id"] and service.printer(f["printer_id"])["kind"] == f["kind"]:
        pos = (db.one("SELECT COALESCE(MAX(pos),0)+1 AS n FROM queue WHERE printer_id=?", (f["printer_id"],)) or {"n": 1})["n"]
        db.run("INSERT INTO queue(file_id,printer_id,pos,created) VALUES(?,?,?,?)", (f["id"], f["printer_id"], pos, time.time()))
    return {"files": {"local": {"name": f["name"], "origin": "local", "path": f["name"]}}, "done": True}
