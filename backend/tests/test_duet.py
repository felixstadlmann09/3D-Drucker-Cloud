"""Prüft den Duet-Adapter gegen einen nachgebauten Duet (rr_model, rr_gcode, rr_upload)."""
import asyncio
import socket
import threading
import time

import pytest
import uvicorn
from fastapi import FastAPI, Request

from conftest import GCODE as _G

GCODE = _G.replace(b"Creality K1 Max", b"Duet Voron") + b"; duet\n"

CALLS: list = []
STATE = {"status": "idle"}


def fake():
    a = FastAPI()

    @a.get("/rr_model")
    def model(key: str = "", flags: str = ""):
        if key == "boards":
            return {"key": "boards", "result": [{"name": "Duet 3 Mini 5+"}]}
        return {"result": {"state": {"status": STATE["status"]},
                           "job": {"file": {"fileName": "0:/gcodes/Teil.gcode", "size": 1000, "numLayers": 100}, "filePosition": 250,
                                   "layer": 25, "duration": 300, "timesLeft": {"file": 900}},
                           "heat": {"bedHeaters": [0], "heaters": [{"current": 59.5, "active": 60}, {"current": 209.8, "active": 210}]},
                           "move": {"speedFactor": 1.2}}}

    @a.get("/rr_gcode")
    def gc(gcode: str): CALLS.append(("gcode", gcode)); STATE["status"] = "processing" if gcode.startswith("M32") else STATE["status"]; return {"buff": 100}

    @a.post("/rr_upload")
    async def up(request: Request, name: str):
        CALLS.append(("upload", name, await request.body())); return {"err": 0}
    return a


@pytest.fixture(scope="module")
def duet():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
    srv = uvicorn.Server(uvicorn.Config(fake(), port=port, log_level="error"))
    threading.Thread(target=srv.run, daemon=True).start()
    for _ in range(50):
        try: socket.create_connection(("127.0.0.1", port), 0.1).close(); break
        except OSError: time.sleep(0.1)
    yield f"127.0.0.1:{port}"
    srv.should_exit = True


def test_duet_komplett(api, duet):
    from app import service
    r = api.post("/v1/printers", json={"name": "Duet Voron", "short": "Duet", "link": "Duet", "addr": duet})
    assert r.status_code == 201, r.text
    pid, live = r.json()["id"], r.json()["live"]
    assert live["state"] == "idle" and live["nozzle_target"] == 210 and live["bed"] == 59.5 and live["speed"] == 120 and live["layers"] == 100
    f = api.post("/v1/files", files={"file": ("Teil.gcode", GCODE)}).json()
    rs = api.post(f"/v1/printers/{pid}/start", json={"file_id": f["id"]}); assert rs.status_code == 200, rs.text
    assert ("upload", "0:/gcodes/Teil.gcode", GCODE) in CALLS and ("gcode", 'M32 "0:/gcodes/Teil.gcode"') in CALLS
    asyncio.new_event_loop().run_until_complete(service.poll_all())
    mine = [p for p in api.get("/v1/printers").json() if p["id"] == pid][0]["live"]
    assert mine["state"] == "printing" and mine["progress"] == 0.25 and mine["remaining"] == 900 and mine["file"] == "Teil.gcode"
    api.post(f"/v1/printers/{pid}/pause"); api.post(f"/v1/printers/{pid}/temps", json={"nozzle": 200, "bed": 60})
    assert ("gcode", "M25") in CALLS and ("gcode", "M104 S200") in CALLS and ("gcode", "M140 S60") in CALLS
