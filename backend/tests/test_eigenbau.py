"""Prüft den Eigenbau-Adapter (Lego-Selbstbau) gegen die mitgelieferte Brücke, komplett über die Drucker-Cloud."""
import asyncio
import socket
import sys
import threading
import time
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools" / "eigenbau-bridge"))
import bridge  # noqa: E402

from app import db, service  # noqa: E402
from test_app import _wuerfel, run  # noqa: E402


@pytest.fixture(scope="module")
def brücke(tmp_path_factory):
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
    b = bridge.Bridge(bridge.SimMachine(speedup=5000), tmp_path_factory.mktemp("eb"), key="geheimes-wort")
    srv = ThreadingHTTPServer(("127.0.0.1", port), bridge.make_handler(b))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield port, b
    srv.shutdown()


def _warten(pid, ziel, n=200):
    for _ in range(n):
        time.sleep(0.05)
        run(service.poll_all())
        if service.LIVE[pid]["state"] in ziel:
            return True
    return False


def test_eigenbau_druck_ueber_die_cloud(api, brücke):
    port, b = brücke
    assert any(l["name"] == "Eigenbau" for l in api.get("/v1/links").json())
    # falscher Schlüssel: verständliche Meldung statt Absturz
    r = api.post("/v1/printers", json={"name": "Lego-Drucker", "short": "Lego", "link": "Eigenbau", "addr": f"127.0.0.1:{port}", "api_key": "falsch"})
    pid = r.json()["id"]
    assert "Schlüssel" in api.get("/v1/printers").json()[-1]["live"]["error"]
    api.put(f"/v1/printers/{pid}", json={"name": "Lego-Drucker", "short": "Lego", "link": "Eigenbau", "addr": f"127.0.0.1:{port}", "api_key": "geheimes-wort"})
    assert service.LIVE[pid]["state"] == "idle"

    f = api.post("/v1/files", files={"file": ("Technic.gcode", _wuerfel(6))}).json()
    db.run("UPDATE files SET printer_id=? WHERE id=?", (pid, f["id"]))
    assert api.post(f"/v1/printers/{pid}/start", json={"file_id": f["id"]}).status_code == 200
    assert (b.folder / "Technic.gcode").is_file()  # Datei kam bei der Brücke an
    assert _warten(pid, ("printing", "heating", "paused", "done"))
    assert service.LIVE[pid]["layers"] == 6 or service.LIVE[pid]["state"] == "done"
    assert _warten(pid, ("done",)), service.LIVE[pid]
    assert api.get("/v1/history").json()[0]["file_name"] == "Technic.gcode" and api.get("/v1/history").json()[0]["ok"] == 1
    api.post(f"/v1/printers/{pid}/clear")

    # Pause und Abbruch
    b.m.speedup = 20  # langsamer, damit Zeit zum Eingreifen bleibt
    assert api.post(f"/v1/printers/{pid}/start", json={"file_id": f["id"]}).status_code == 200
    run(service.poll_all())
    assert api.post(f"/v1/printers/{pid}/pause").status_code == 200
    assert _warten(pid, ("paused",))
    assert api.post(f"/v1/printers/{pid}/resume").status_code == 200
    assert api.post(f"/v1/printers/{pid}/cancel").status_code == 200
    assert _warten(pid, ("cancelled",))
    assert api.get("/v1/history").json()[0]["ok"] == 0
    api.post(f"/v1/printers/{pid}/clear")
    api.delete(f"/v1/printers/{pid}")


def test_bruecke_lehnt_ab_ohne_schluessel_und_doppelstart(brücke):
    import httpx
    port, b = brücke
    assert httpx.get(f"http://127.0.0.1:{port}/v1/status").status_code == 401
    h = {"X-Api-Key": "geheimes-wort"}
    assert httpx.get(f"http://127.0.0.1:{port}/v1/info", headers=h).json()["version"] == 1
    assert httpx.post(f"http://127.0.0.1:{port}/v1/job", json={"command": "start", "file": "../../etc/passwd"}, headers=h).status_code == 404  # kein Ausbrechen aus dem Ordner
    assert httpx.post(f"http://127.0.0.1:{port}/v1/job", json={"command": "pause"}, headers=h).status_code in (409, 200)
