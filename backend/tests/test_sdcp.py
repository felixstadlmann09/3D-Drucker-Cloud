"""Prüft den SDCP-Adapter (Elegoo) gegen einen nachgebauten Drucker: WebSocket /websocket und Upload /uploadFile/upload nach der Spezifikation."""
import asyncio
import hashlib
import json
import socket
import threading
import time

import pytest
import uvicorn
from fastapi import FastAPI, File, Form, UploadFile, WebSocket, WebSocketDisconnect

from conftest import GCODE

MID = "000000000001d354"
CALLS: list = []
UP: dict = {}
STATE = {"fdm": True, "print": 13, "ack128": 0}


def status():
    pi = {"Status": STATE["print"], "CurrentLayer": 50, "TotalLayer": 200, "Filename": "Teil.gcode", "ErrorNumber": 0}
    s = {"CurrentStatus": [1], "TempOfBox": 31, "TempTargetBox": 35, "PrintInfo": pi}
    if STATE["fdm"]:
        s.update(TempOfNozzle=219.6, TempTargetNozzle=220, TempOfHotbed=59.8, TempTargetHotbed=60, CurrentFanSpeed={"ModelFan": 80})
    return {"Status": s, "MainboardID": MID, "TimeStamp": 1, "Topic": f"sdcp/status/{MID}"}


def fake():
    a = FastAPI()

    @a.websocket("/websocket")
    async def ws(w: WebSocket):
        await w.accept()
        try:
            while True:
                m = json.loads(await w.receive_text())
                d = m["Data"]
                cmd, data = d["Cmd"], d["Data"]
                CALLS.append((cmd, data, d["MainboardID"]))
                ack = {"Ack": STATE["ack128"] if cmd == 128 else 0}
                if cmd == 258:
                    ack["FileList"] = [{"name": "/local/Teil.gcode", "type": 1}, {"name": "/local/ordner", "type": 0}]
                await w.send_text(json.dumps({"Id": "x", "Data": {"Cmd": cmd, "Data": ack, "RequestID": d["RequestID"], "MainboardID": MID, "TimeStamp": 1},
                                              "Topic": f"sdcp/response/{MID}"}))
                if cmd == 0:
                    await w.send_text(json.dumps(status()))
                if cmd == 1:
                    await w.send_text(json.dumps({"Attributes": {"Name": "Centauri", "BrandName": "ELEGOO"}, "MainboardID": MID, "Topic": f"sdcp/attributes/{MID}"}))
        except WebSocketDisconnect:
            pass

    @a.post("/uploadFile/upload")
    async def up(File_: UploadFile = File(..., alias="File"), md5: str = Form(..., alias="S-File-MD5"), Check: str = Form(...),
                 Offset: int = Form(...), Uuid: str = Form(...), TotalSize: int = Form(...)):
        UP.setdefault(Uuid, {"md5": md5, "total": TotalSize, "data": b"", "name": File_.filename})
        UP[Uuid]["data"] += await File_.read()
        return {"code": "000000", "messages": None, "data": {}, "success": True}
    return a


@pytest.fixture(scope="module")
def sdcp():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
    srv = uvicorn.Server(uvicorn.Config(fake(), port=port, log_level="error"))
    threading.Thread(target=srv.run, daemon=True).start()
    for _ in range(50):
        try: socket.create_connection(("127.0.0.1", port), 0.1).close(); break
        except OSError: time.sleep(0.1)
    yield f"127.0.0.1:{port}"
    srv.should_exit = True


def run(c): return asyncio.new_event_loop().run_until_complete(c)


def test_sdcp_komplett(api, sdcp):
    STATE.update(fdm=True, print=13, ack128=0)
    r = api.post("/v1/printers", json={"name": "Elegoo Centauri Carbon", "short": "CC", "link": "SDCP", "addr": sdcp})
    assert r.status_code == 201, r.text
    pid, live = r.json()["id"], r.json()["live"]
    assert live["state"] == "printing" and live["layer"] == 50 and live["layers"] == 200 and live["progress"] == 0.25
    assert round(live["nozzle"]) == 220 and live["nozzle_target"] == 220 and live["bed"] == 59.8 and live["fan"] == 80
    STATE["print"] = 0  # bereit, sonst lehnt die Cloud den Start ab
    from app import service; run(service.poll_all())
    f = api.post("/v1/files", files={"file": ("Teil.gcode", GCODE)}).json()
    assert api.post(f"/v1/printers/{pid}/start", json={"file_id": f["id"]}).status_code == 200
    up = list(UP.values())[-1]
    assert up["data"] == GCODE and up["md5"] == hashlib.md5(GCODE).hexdigest() and up["total"] == len(GCODE) and up["name"] == "Teil.gcode"
    assert any(c[0] == 128 and c[1] == {"Filename": "/local/Teil.gcode", "StartLayer": 0} for c in CALLS)
    api.post(f"/v1/printers/{pid}/pause"); api.post(f"/v1/printers/{pid}/resume"); api.post(f"/v1/printers/{pid}/cancel")
    assert {129, 131, 130} <= {c[0] for c in CALLS}
    t = api.post(f"/v1/printers/{pid}/temps", json={"nozzle": 200})
    assert t.status_code >= 400 and "SDCP" in t.text


def test_sdcp_resin_zustaende_und_fehler(api, sdcp):
    from app.adapters.sdcp import SDCP
    a = SDCP({"addr": sdcp})
    STATE.update(fdm=False, print=3)
    s = run(a.status()); assert s.state == "printing" and s.bed == 31 and s.bed_target == 35 and s.nozzle == 0
    STATE["print"] = 6; assert run(a.status()).state == "paused"
    STATE["print"] = 9; s = run(a.status()); assert s.state == "done" and s.progress == 1.0
    STATE["print"] = 99; assert run(a.status()).state == "unknown"
    STATE.update(print=3, ack128=2)
    import tempfile, os
    p = os.path.join(tempfile.mkdtemp(), "x.ctb"); open(p, "wb").write(b"abc")
    with pytest.raises(Exception, match="nicht auf dem Drucker"):
        run(a.start("Teil.gcode", p))
    assert "ELEGOO" in run(a.identify())
    STATE["ack128"] = 0


def test_sdcp_bambu_antwort_wird_erkannt(api, sdcp, monkeypatch):
    from app.adapters import sdcp as m
    async def fake_identify(self): return "BambuLab X1C"
    monkeypatch.setattr(m.SDCP, "identify", fake_identify)
    r = api.post("/v1/printers", json={"name": "Harmlos", "link": "SDCP", "addr": sdcp})
    assert r.status_code == 422 and "Bambu" in r.json()["detail"]


def test_sdcp_nicht_erreichbar(api):
    r = api.post("/v1/printers", json={"name": "Elegoo aus", "link": "SDCP", "addr": "127.0.0.1:1"})
    assert r.status_code == 201 and r.json()["live"]["state"] == "offline" and "nicht erreichbar" in r.json()["live"]["message"]
