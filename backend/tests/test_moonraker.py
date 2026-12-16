"""Prüft den Moonraker-Adapter gegen einen nachgebauten Moonraker (gleiche Pfade und Antwortformen wie die echte API)."""
import asyncio
import socket
import threading
import time

import pytest
import uvicorn
from fastapi import FastAPI, Request, UploadFile, File, Form

from app import db, service
from conftest import GCODE

CALLS: list = []
STATE = {"state": "standby", "progress": 0.0, "file": "", "info": "Klipper"}


def fake():
    a = FastAPI()

    @a.get("/printer/info")
    def info(): return {"result": {"state": "ready", "hostname": "k1max", "software_version": STATE["info"]}}

    @a.get("/server/info")
    def sinfo(): return {"result": {"klippy_state": "ready"}}

    @a.get("/printer/objects/query")
    def q():
        return {"result": {"status": {
            "print_stats": {"state": STATE["state"], "filename": STATE["file"], "print_duration": 600.0, "info": {"current_layer": 12, "total_layer": 220}},
            "extruder": {"temperature": 244.6, "target": 245.0}, "heater_bed": {"temperature": 75.1, "target": 75.0},
            "virtual_sdcard": {"progress": STATE["progress"]}, "gcode_move": {"speed_factor": 1.1}, "fan": {"speed": 0.4}}}}

    @a.post("/server/files/upload")
    async def up(file: UploadFile = File(...), root: str = Form(...), print: str = Form("false")):
        CALLS.append(("upload", file.filename, root)); return {"item": {"path": file.filename}}

    @a.post("/printer/print/start")
    def st(filename: str):
        CALLS.append(("start", filename)); STATE.update(state="printing", file=filename, progress=0.5); return {"result": "ok"}

    @a.post("/printer/print/pause")
    def pa(): CALLS.append(("pause",)); STATE["state"] = "paused"; return {"result": "ok"}

    @a.post("/printer/print/cancel")
    def ca(): CALLS.append(("cancel",)); STATE["state"] = "cancelled"; return {"result": "ok"}

    @a.post("/printer/gcode/script")
    def gs(script: str): CALLS.append(("gcode", script)); return {"result": "ok"}

    @a.get("/server/webcams/list")
    def wc(): return {"result": {"webcams": [{"stream_url": "/webcam/?action=stream"}]}}
    return a


@pytest.fixture(scope="module")
def moon():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
    srv = uvicorn.Server(uvicorn.Config(fake(), port=port, log_level="error"))
    t = threading.Thread(target=srv.run, daemon=True); t.start()
    for _ in range(50):
        try: socket.create_connection(("127.0.0.1", port), 0.1).close(); break
        except OSError: time.sleep(0.1)
    yield f"127.0.0.1:{port}"
    srv.should_exit = True


def run(c): return asyncio.new_event_loop().run_until_complete(c)


def test_moonraker_komplett(api, moon):
    r = api.post("/v1/printers", json={"name": "Creality K1 Max", "short": "K1 Max", "link": "Moonraker", "addr": moon})
    assert r.status_code == 201, r.text
    pid = r.json()["id"]
    live = r.json()["live"]
    assert live["state"] == "idle" and round(live["nozzle"]) == 245 and live["speed"] == 110 and live["fan"] == 40
    f = api.post("/v1/files", files={"file": ("Teil.gcode", GCODE)}).json()
    assert api.post(f"/v1/printers/{pid}/start", json={"file_id": f["id"]}).status_code == 200
    assert ("upload", "Teil.gcode", "gcodes") in CALLS and ("start", "Teil.gcode") in CALLS
    st = api.get("/v1/printers").json()
    mine = [p for p in st if p["id"] == pid][0]["live"]
    assert mine["state"] == "printing" and mine["progress"] == 0.5 and mine["remaining"] == pytest.approx(600, abs=1) and mine["layer"] == 12
    api.post(f"/v1/printers/{pid}/temps", json={"nozzle": 200, "bed": 60})
    assert ("gcode", "M104 S200") in CALLS and ("gcode", "M140 S60") in CALLS
    api.post(f"/v1/printers/{pid}/speed", json={"value": 120}); assert ("gcode", "M220 S120") in CALLS
    api.post(f"/v1/printers/{pid}/pause"); assert ("pause",) in CALLS
    api.post(f"/v1/printers/{pid}/cancel")
    run(service.poll_all())
    assert api.get("/v1/history").json()[0]["ok"] == 0


def test_bambu_antwort_wird_erkannt(api, moon):
    STATE["info"] = "BambuLab X1C firmware"
    r = api.post("/v1/printers", json={"name": "Harmloser Name", "link": "Moonraker", "addr": moon})
    STATE["info"] = "Klipper"
    assert r.status_code == 422 and "Bambu" in r.json()["detail"]


def test_nicht_erreichbar_ist_ehrlich(api):
    r = api.post("/v1/printers", json={"name": "Aus", "link": "Moonraker", "addr": "127.0.0.1:1"})
    assert r.status_code == 201
    assert r.json()["live"]["state"] == "offline" and "nicht erreichbar" in r.json()["live"]["message"]
