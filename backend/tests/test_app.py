import asyncio
import time

from app import db, guard, service
from conftest import GCODE


def run(coro):
    return asyncio.get_event_loop_policy().new_event_loop().run_until_complete(coro)


def test_anmeldung_noetig(client):
    client.cookies.clear()
    assert client.get("/v1/printers").status_code == 401
    assert client.post("/v1/login", json={"password": "falsch"}).status_code == 401
    assert client.get("/v1/session").json()["logged_in"] is False
    assert client.post("/v1/login", json={"password": "testpasswort"}).status_code == 200
    assert client.get("/v1/printers").status_code == 200


def test_bambu_gesperrt(api):
    for body in ({"name": "Bambu Lab P1S", "link": "Moonraker", "addr": "x.local"},
                 {"name": "Drucker", "link": "Moonraker", "addr": "bambu.local"},
                 {"name": "Drucker", "link": "Moonraker", "addr": "192.168.0.5:8883"},
                 {"name": "Mein X1C", "link": "Datei"}):
        r = api.post("/v1/printers", json=body)
        assert r.status_code == 422 and r.json()["detail"] == guard.MESSAGE, body
    assert guard.check_static("Voron X1", "", "Moonraker") == ""  # keine falsche Sperre
    assert "bambu" in guard.MESSAGE.lower()
    assert guard.check_response("{'hostname': 'BambuLab'}") == guard.MESSAGE


def test_druck_komplett_im_simulator(api):
    r = api.post("/v1/printers", json={"name": "Creality K1 Max", "short": "K1 Max", "link": "Simulator"})
    assert r.status_code == 201
    pid = r.json()["id"]
    assert len(api.get("/v1/care").json()) >= 3

    # Material anlegen und einlegen
    m = api.post("/v1/materials", json={"material": "PETG", "brand": "Prusament", "color_name": "Orange", "color": "#F0743A", "total": 1000, "left": 412}).json()
    assert api.post(f"/v1/materials/{m['id']}/assign", json={"at_type": "printer", "at_id": pid}).status_code == 200

    # Datei hochladen: Zuordnung zum Drucker aus dem G-Code
    f = api.post("/v1/files", files={"file": ("Gehaeuse.gcode", GCODE)}).json()
    assert f["printer_id"] == pid and f["secs"] == 3723 and f["grams"] == 12.5 and f["layers"] == 220 and f["material"] == "PETG"
    chk = api.get(f"/v1/files/{f['id']}/check").json()
    assert chk["ok"] and "412" in chk["text"] and "Drucker eingelegt" in chk["text"]

    # Einreihen, Reihenfolge, Start
    q1 = api.post("/v1/queue", json={"file_id": f["id"], "printer_id": pid}).json()["id"]
    q2 = api.post("/v1/queue", json={"file_id": f["id"], "printer_id": pid}).json()["id"]
    api.post(f"/v1/queue/{q2}/move", json={"dir": -1})
    assert [i["id"] for i in api.get("/v1/queue").json()[0]["items"]] == [q2, q1]
    api.delete(f"/v1/queue/{q2}")
    assert api.post(f"/v1/printers/{pid}/start-next").status_code == 200

    # Pause, Fortsetzen
    run(service.poll_all())
    assert api.post(f"/v1/printers/{pid}/start", json={"file_id": f["id"]}).status_code == 409  # läuft schon
    assert api.post(f"/v1/printers/{pid}/pause").status_code == 200
    assert api.get("/v1/printers").json()[0]["live"]["state"] == "paused"
    api.post(f"/v1/printers/{pid}/resume")
    assert api.delete(f"/v1/printers/{pid}").status_code == 409  # druckt noch

    # bis zum Ende laufen lassen
    for _ in range(60):
        time.sleep(0.05)
        run(service.poll_all())
        if service.LIVE[pid]["state"] == "done": break
    run(service.poll_all())
    assert service.LIVE[pid]["state"] == "done"
    h = api.get("/v1/history").json()
    assert h[0]["ok"] == 1 and h[0]["file_name"] == "Gehaeuse.gcode"
    assert abs(db.one("SELECT left FROM materials WHERE id=?", (m["id"],))["left"] - (412 - 12.5)) < 0.01
    assert db.one("SELECT hours FROM printers WHERE id=?", (pid,))["hours"] > 0
    assert api.post(f"/v1/printers/{pid}/clear").status_code == 200
    assert api.get("/v1/printers").json()[0]["live"]["state"] == "idle"
    # nur einmal im Verlauf
    run(service.poll_all()); run(service.poll_all())
    assert len(api.get("/v1/history").json()) == 1


def test_abbruch_wird_verbucht(api):
    pid = api.get("/v1/printers").json()[0]["id"]
    f = api.post("/v1/files", files={"file": ("Zwei.gcode", GCODE)}).json()
    api.post(f"/v1/printers/{pid}/start", json={"file_id": f["id"]})
    assert api.post(f"/v1/printers/{pid}/cancel").status_code == 200
    run(service.poll_all())
    assert api.get("/v1/history").json()[0]["ok"] == 0


def test_octoprint_schnittstelle(client):
    client.cookies.clear()
    assert client.get("/api/version").status_code == 401
    key = db.get_setting("api_key")
    h = {"X-Api-Key": key}
    v = client.get("/api/version", headers=h).json()
    assert "OctoPrint" in v["text"]
    r = client.post("/api/files/local", headers=h, files={"file": ("Testteil.gcode", GCODE)}, data={"print": "true"})
    assert r.status_code == 201 and r.json()["files"]["local"]["name"] == "Testteil.gcode"
    assert client.post("/api/files/local", headers={"X-Api-Key": "falsch"}, files={"file": ("a.gcode", GCODE)}).status_code == 401
    assert db.one("SELECT 1 AS x FROM files WHERE name='Testteil.gcode'")


def test_upload_regeln(api):
    assert api.post("/v1/files", files={"file": ("virus.exe", b"x")}).status_code == 422
    r = api.post("/v1/files", files={"file": ("../../etc/passwd.gcode", b"G28\n")})
    assert r.status_code == 201 and "/" not in r.json()["name"]
    pid = api.post("/v1/printers", json={"name": "Saturn Resin", "kind": "resin", "link": "Datei"}).json()["id"]
    rf = api.post("/v1/files", files={"file": ("Turm.ctb", b"\x00" * 64)}).json()
    assert rf["kind"] == "resin" and rf["secs"] is None
    # Resin-Datei nie auf Filament-Drucker
    fid = api.get("/v1/printers").json()[0]["id"]
    assert api.post("/v1/queue", json={"file_id": rf["id"], "printer_id": fid}).status_code == 422
    # Dateiweg: keine Live-Steuerung, ehrliche Meldung
    r = api.post(f"/v1/printers/{pid}/start", json={"file_id": rf["id"]})
    assert r.status_code == 409 or r.status_code == 502


def test_material_waage_wartung(api):
    r = api.post("/v1/materials", json={"kind": "resin", "material": "Standard-Resin", "color_name": "Grau", "color": "#A9B0B5", "total": 1000, "left": 720, "tare": 120}).json()
    assert api.post(f"/v1/materials/{r['id']}/assign", json={"at_type": "dryer", "at_id": 1}).status_code == 422  # Resin nie in den Trockner
    api.cookies.clear()  # der ESP32 hat keine Sitzung, nur den Schlüssel
    assert api.post("/v1/scale/reading", json={"grams": 1220}).status_code == 401
    assert api.post("/v1/scale/reading", json={"grams": 1220}, headers={"X-Api-Key": "falsch"}).status_code == 401
    assert api.post("/v1/scale/reading", json={"grams": 1220}, headers={"X-Api-Key": db.get_setting("api_key")}).status_code == 200
    api.post("/v1/login", json={"password": "testpasswort"})
    w = api.post(f"/v1/materials/{r['id']}/weigh", json={}).json()
    assert w["left"] == 1000 and w["weighed"]  # (1220-120)/1,1 = 1000 ml
    d = api.post("/v1/dryers", json={"name": "Trockenbox", "temp": 50}).json()
    pm = api.post("/v1/materials", json={"material": "PLA", "color_name": "Blau"}).json()
    assert api.post(f"/v1/materials/{pm['id']}/assign", json={"at_type": "dryer", "at_id": d["id"]}).status_code == 200
    api.delete(f"/v1/dryers/{d['id']}")
    assert db.one("SELECT at_type FROM materials WHERE id=?", (pm["id"],))["at_type"] == ""
    part = api.post("/v1/parts", json={"name": "Düse", "n": 2, "min_n": 1}).json()
    pid = api.get("/v1/printers").json()[0]["id"]
    c = api.post("/v1/care", json={"name": "Düse tauschen", "printer_id": pid, "every": 100, "part_id": part["id"]}).json()
    api.post(f"/v1/care/{c['id']}/done")
    assert db.one("SELECT n FROM parts WHERE id=?", (part["id"],))["n"] == 1
    assert "todos" in api.get("/v1/overview").json()


def test_drucker_loeschen_raeumt_auf(api):
    pid = api.post("/v1/printers", json={"name": "Weg damit", "link": "Simulator"}).json()["id"]
    assert api.delete(f"/v1/printers/{pid}").status_code == 200
    assert not db.q("SELECT 1 FROM care WHERE printer_id=?", (pid,))
    assert api.delete("/v1/printers/99999").status_code == 404


def test_status_sofort_nach_anlegen(api):
    r = api.post("/v1/printers", json={"name": "Frisch", "link": "Simulator"}).json()
    assert r["live"]["state"] == "idle"  # nicht "offline, noch keine Daten"


def test_sicherung(api):
    r = api.post("/v1/system/backup")
    assert r.status_code == 201 and r.json()["size"] > 0
    s = api.get("/v1/system").json()
    assert s["backups"] and s["last_backup"] and s["database"].startswith("PostgreSQL" if db.IS_PG else "SQLite")
    from app import config
    f = config.DATA_DIR / "backups" / s["backups"][0]["name"]
    if db.IS_PG:
        import gzip
        import json
        assert len(json.loads(gzip.open(f, "rt").read())["tables"]["printers"]) >= 1  # Kopie ist lesbar und enthält Daten
    else:
        import sqlite3
        c = sqlite3.connect(f)
        assert c.execute("SELECT COUNT(*) FROM printers").fetchone()[0] >= 1
        c.close()


def _wuerfel(layers=20, typed=True):
    out = ["; generated by OrcaSlicer", "G28", "M83"]
    for i in range(1, layers + 1):
        z = round(i * 0.2, 2)
        out += [f";Z:{z}", "G1 Z%s F1200" % z]
        if typed: out.append(";TYPE:Outer wall")
        out += ["G1 X10 Y10 F3000", "G1 X30 Y10 E1.0", "G1 X30 Y30 E1.0", "G1 X10 Y30 E1.0", "G1 X10 Y10 E1.0"]
        if typed: out += [";TYPE:Sparse infill", "G1 X15 Y15 E1.0", "G1 X25 Y25 E1.0"]
    return ("\n".join(out) + "\n").encode()


def test_3d_vorschau(api):
    f = api.post("/v1/files", files={"file": ("Wuerfel.gcode", _wuerfel())}).json()
    r = api.get(f"/v1/files/{f['id']}/preview")
    assert r.status_code == 200
    m = r.json()
    assert len(m["layers"]) == 20 and m["closed"] is True and m["cx"] == 20 and m["cy"] == 20
    assert m["h"] == 4.0 and abs(m["diag"] - 28.3) < 0.2
    assert len(m["layers"][0]["loops"]) == 1  # nur Außenwand, kein Infill
    # ohne Typ-Kommentare: alles gilt als Außenwand
    g = api.post("/v1/files", files={"file": ("Roh.gcode", _wuerfel(5, typed=False))}).json()
    assert api.get(f"/v1/files/{g['id']}/preview").json()["closed"] is False
    # Dateien ohne Druckwege und Resin
    h = api.post("/v1/files", files={"file": ("Leer.gcode", b"G28\n")}).json()
    assert api.get(f"/v1/files/{h['id']}/preview").status_code == 404
    rf = api.post("/v1/files", files={"file": ("Turm.ctb", b"\0" * 16)}).json()
    assert api.get(f"/v1/files/{rf['id']}/preview").status_code == 404
    # Löschen räumt den Zwischenspeicher auf
    from app import config
    cache = config.FILES_DIR / (db.one("SELECT stored FROM files WHERE id=?", (f["id"],))["stored"] + ".preview.json")
    assert cache.exists()
    assert api.delete(f"/v1/files/{f['id']}").status_code == 200
    assert not cache.exists()


def test_druckerantwort_hat_file_id(api):
    pid = api.post("/v1/printers", json={"name": "Vorschau", "link": "Simulator"}).json()["id"]
    f = api.post("/v1/files", files={"file": ("Lauf.gcode", _wuerfel())}).json()
    api.put(f"/v1/files/{f['id']}", json={"printer_id": pid})
    api.post(f"/v1/printers/{pid}/start", json={"file_id": f["id"]})
    p = [x for x in api.get("/v1/printers").json() if x["id"] == pid][0]
    assert p["file_id"] == f["id"]


# ───────────── Produktion ─────────────
def _fertig(pid, n=80, bis=None):
    for _ in range(n):
        time.sleep(0.05)
        run(service.poll_all())
        if bis and bis():
            break


def _neuer_sim(api, name, auto=True):
    return api.post("/v1/printers", json={"name": name, "short": name, "link": "Simulator", "auto_clear": auto}).json()["id"]


def _material(api, left=1000):
    return api.post("/v1/materials", json={"material": "PETG", "brand": "X", "color_name": "Orange", "color": "#F0743A", "total": 1000, "left": left}).json()["id"]


def _alles_leeren(api):
    for b in api.get("/v1/batches").json():
        api.post(f"/v1/batches/{b['id']}/stop")
    for p in api.get("/v1/printers").json():
        if p["live"]["state"] in service.BUSY:
            api.post(f"/v1/printers/{p['id']}/cancel")
        run(service.poll_all())
        api.post(f"/v1/printers/{p['id']}/clear")
    for b in api.get("/v1/batches").json():
        api.delete(f"/v1/batches/{b['id']}")
    for p in api.get("/v1/printers").json():
        api.delete(f"/v1/printers/{p['id']}")
    for m in api.get("/v1/materials").json():
        api.delete(f"/v1/materials/{m['id']}")


def test_serie_laeuft_automatisch_bis_zum_ende(api):
    _alles_leeren(api)
    pid = _neuer_sim(api, "Farm1")
    _material(api)
    f = api.post("/v1/files", files={"file": ("Teil.gcode", GCODE)}).json()
    r = api.post("/v1/batches", json={"name": "Clips", "qty": 3, "file_ids": [f["id"]]})
    assert r.status_code == 201 and r.json()["status"] == "draft"
    bid = r.json()["id"]
    assert db.one("SELECT COUNT(*) AS n FROM queue")["n"] == 0  # vor dem Start ist nichts eingereiht
    st = api.post(f"/v1/batches/{bid}/start").json()
    assert st["queued"] + st["running"] == 3  # der freie Drucker hat schon das erste Teil gestartet
    _fertig(pid, 400, lambda: api.get("/v1/batches").json()[0]["status"] == "done")
    b = [x for x in api.get("/v1/batches").json() if x["id"] == bid][0]
    assert b["done"] == 3 and b["status"] == "done" and b["queued"] == 0
    assert len([h for h in api.get("/v1/history").json() if h["file_name"] == "Teil.gcode" and h["ok"]]) >= 3


def test_serie_ohne_auswurfautomatik_wartet(api):
    _alles_leeren(api)
    pid = _neuer_sim(api, "Manuell", auto=False)
    _material(api)
    f = api.post("/v1/files", files={"file": ("Teil.gcode", GCODE)}).json()
    bid = api.post("/v1/batches", json={"name": "S", "qty": 2, "file_ids": [f["id"]]}).json()["id"]
    api.post(f"/v1/batches/{bid}/start")
    _fertig(pid, 10)
    assert service.LIVE[pid]["state"] == "idle"  # startet nicht von selbst: Bett muss erst jemand freigeben
    assert api.post(f"/v1/printers/{pid}/start-next").status_code == 200
    _fertig(pid, 80)
    assert service.LIVE[pid]["state"] == "done"  # wartet jetzt auf "Druckbett ist leer"
    b = api.get("/v1/batches").json()[0]
    assert b["done"] == 1 and b["status"] == "running"


def test_fehlschlag_wird_nachgedruckt(api):
    _alles_leeren(api)
    pid = _neuer_sim(api, "Fehl", auto=False)
    _material(api)
    f = api.post("/v1/files", files={"file": ("Teil.gcode", GCODE)}).json()
    bid = api.post("/v1/batches", json={"name": "F", "qty": 1, "file_ids": [f["id"]]}).json()["id"]
    api.post(f"/v1/batches/{bid}/start")
    assert api.post(f"/v1/printers/{pid}/start-next").status_code == 200
    run(service.poll_all())
    assert service.LIVE[pid]["state"] in ("printing", "heating")
    api.post(f"/v1/printers/{pid}/cancel")
    run(service.poll_all())
    b = api.get("/v1/batches").json()[0]
    assert b["failed"] == 1 and b["done"] == 0 and b["queued"] == 1  # neues Exemplar steht schon wieder in der Warteschlange


def test_zu_wenig_material_pausiert_serie(api):
    _alles_leeren(api)
    pid = _neuer_sim(api, "Knapp")
    _material(api, left=5)  # Teil braucht 12,5 g
    f = api.post("/v1/files", files={"file": ("Teil.gcode", GCODE)}).json()
    bid = api.post("/v1/batches", json={"name": "K", "qty": 2, "file_ids": [f["id"]]}).json()["id"]
    api.post(f"/v1/batches/{bid}/start")
    run(service.poll_all())
    b = api.get("/v1/batches").json()[0]
    assert b["status"] == "paused" and b["note"]
    assert service.LIVE[pid]["state"] == "idle"


def test_zwei_drucker_teilen_sich_die_serie(api):
    _alles_leeren(api)
    a = _neuer_sim(api, "A", auto=False)
    c = _neuer_sim(api, "B", auto=False)
    _material(api)
    f = api.post("/v1/files", files={"file": ("Teil.gcode", GCODE)}).json()
    bid = api.post("/v1/batches", json={"name": "Z", "qty": 4, "file_ids": [f["id"]]}).json()["id"]
    api.post(f"/v1/batches/{bid}/start")
    per = {p: db.one("SELECT COUNT(*) AS n FROM queue WHERE printer_id=?", (p,))["n"] for p in (a, c)}
    assert per == {a: 2, c: 2}
    assert api.delete(f"/v1/batches/{bid}").status_code == 200  # nichts läuft: löschen räumt die Warteschlange auf
    assert db.one("SELECT COUNT(*) AS n FROM queue")["n"] == 0


def test_serie_regeln(api):
    _alles_leeren(api)
    _neuer_sim(api, "R")
    f = api.post("/v1/files", files={"file": ("Teil.gcode", GCODE)}).json()
    assert api.post("/v1/batches", json={"name": "x", "qty": 0, "file_ids": [f["id"]]}).status_code == 422
    assert api.post("/v1/batches", json={"name": "x", "qty": 1, "file_ids": [99999]}).status_code == 404
    assert api.post("/v1/batches/12345/start").status_code == 404


def test_plugin_wird_geladen_und_bambu_bleibt_gesperrt(api, tmp_path):
    from app import adapters
    (tmp_path / "gut.py").write_text(
        "from app.adapters.base import Adapter, Status\n"
        "class Gut(Adapter):\n    label='Gut (Plugin)'\n    async def status(self): return Status(state='idle')\n"
        "ADAPTERS={'Gut':Gut}\n")
    (tmp_path / "schlecht.py").write_text(
        "from app.adapters.base import Adapter\nclass B(Adapter): pass\nADAPTERS={'Bambu X1':B}\n")
    (tmp_path / "ueberschreibt.py").write_text(
        "from app.adapters.base import Adapter\nclass M(Adapter): pass\nADAPTERS={'Moonraker':M}\n")
    assert adapters.load_plugins(tmp_path) == ["Gut"]
    assert "Bambu X1" not in adapters.LINKS and adapters.LINKS["Moonraker"].__name__ == "Moonraker"
    assert {"name": "Gut", "label": "Gut (Plugin)", "plugin": "gut.py"} in api.get("/v1/links").json()
    pid = api.post("/v1/printers", json={"name": "Plug", "link": "Gut", "addr": "127.0.0.1"}).json()["id"]
    assert api.get("/v1/printers").json()[-1]["live"]["state"] == "idle"
    assert api.post("/v1/printers", json={"name": "Z", "link": "Gibtsnicht"}).status_code == 422
    api.delete(f"/v1/printers/{pid}")
    adapters.LINKS.pop("Gut"); adapters.LABELS.pop("Gut"); adapters.PLUGINS.pop("Gut")


# ───────────── Konten und Rollen ─────────────
def _als(client, name, pw):
    client.cookies.clear()
    r = client.post("/v1/login", json={"name": name, "password": pw})
    assert r.status_code == 200, r.text


def test_konten_und_rollen(client, api):
    assert api.get("/v1/me").json()["role"] == "admin"
    assert api.post("/v1/users", json={"name": "gast", "password": "kurz"}).status_code == 422
    assert api.post("/v1/users", json={"name": "gast", "password": "gastpasswort", "role": "viewer"}).status_code == 201
    assert api.post("/v1/users", json={"name": "GAST", "password": "gastpasswort"}).status_code == 409  # Name schon vergeben
    assert api.post("/v1/users", json={"name": "bob", "password": "bobpasswort", "role": "operator"}).status_code == 201
    uid = {u["name"]: u["id"] for u in api.get("/v1/users").json()}

    # Nur ansehen: lesen ja, verändern nein, keinen API-Schlüssel sehen
    _als(client, "gast", "gastpasswort")
    assert client.get("/v1/printers").status_code == 200
    assert client.get("/v1/slicer").json()["api_key"] == ""
    assert client.post("/v1/materials", json={"material": "PLA", "color_name": "x"}).status_code == 403
    assert client.get("/v1/users").status_code == 403
    assert client.get("/v1/system").status_code == 403 and client.get("/v1/system/cert").status_code == 403  # System und Sicherungen nur für Admin
    assert client.post("/v1/scale/reading", json={"grams": 5}).status_code in (403, 422)  # nie 200 für Ansehen-Konto

    # Bediener: darf drucken und Material verwalten, aber keine Drucker/Konten/Benachrichtigungen
    _als(client, "bob", "bobpasswort")
    assert client.post("/v1/materials", json={"material": "PLA", "brand": "", "color_name": "Test", "color": "#888888", "left": 10, "total": 10}).status_code == 201
    assert client.post("/v1/printers", json={"name": "X", "link": "Simulator"}).status_code == 403
    assert client.get("/v1/notify").status_code == 403
    assert client.post("/v1/system/backup").status_code == 403
    assert client.get("/v1/slicer").json()["api_key"]

    # Admin-Schutz
    _als(client, "admin", "testpasswort")
    adm = uid.get("admin") or [u for u in client.get("/v1/users").json() if u["name"] == "admin"][0]["id"]
    assert client.delete(f"/v1/users/{adm}").status_code == 409  # sich selbst
    assert client.put(f"/v1/users/{adm}", json={"role": "viewer"}).status_code == 409  # letzter Admin
    # Passwort ändern meldet das Konto auf anderen Geräten ab
    _als(client, "bob", "bobpasswort")
    assert client.post("/v1/me/password", json={"old": "falsch", "new": "neuesbobpass"}).status_code == 422
    assert client.post("/v1/me/password", json={"old": "bobpasswort", "new": "neuesbobpass"}).status_code == 200
    _als(client, "gast", "gastpasswort")
    assert client.post("/v1/me/password", json={"old": "gastpasswort", "new": "gastneu123"}).status_code == 200  # auch Ansehen darf das
    _als(client, "admin", "testpasswort")
    assert client.delete(f"/v1/users/{uid['gast']}").status_code == 200
    assert client.delete(f"/v1/users/{uid['bob']}").status_code == 200
    client.post("/v1/login", json={"password": "testpasswort"})
    assert client.post("/v1/login", json={"name": "gast", "password": "gastneu123"}).status_code == 401  # gelöscht


def test_benachrichtigungen(api, monkeypatch):
    try:
        _benachrichtigungen(api, monkeypatch)
    finally:
        db.run("DELETE FROM notify")


def _benachrichtigungen(api, monkeypatch):
    from app import notify
    sent = []

    async def fake(kind, cfg, title, text):
        sent.append((kind, cfg, title))
    monkeypatch.setattr(notify, "deliver", fake)
    ch = api.post("/v1/notify", json={"kind": "discord", "name": "Server", "cfg": {"url": "https://discord.example/webhook/GEHEIM"}, "on_low": False})
    assert ch.status_code == 201
    out = ch.json()
    assert "GEHEIM" not in str(out) and out["secret_set"]["url"] is True  # Webhook-Adresse kommt nie zurück
    cid = out["id"]
    assert api.post(f"/v1/notify/{cid}/test").status_code == 200 and sent[-1][2].startswith("Test")
    # leeres Geheimfeld beim Bearbeiten behält den alten Wert
    api.put(f"/v1/notify/{cid}", json={"kind": "discord", "name": "Server 2", "cfg": {"url": ""}, "on_low": False})
    assert "GEHEIM" in db.one("SELECT cfg FROM notify WHERE id=?", (cid,))["cfg"]

    async def lauf():
        notify.emit("done", "Fertig", "x"); notify.emit("low", "Knapp", "x")
        await asyncio.sleep(0.05)
    sent.clear()
    run(lauf())
    assert [s[2] for s in sent] == ["Fertig"]  # "low" ist bei diesem Kanal aus

    # echter Ablauf: ein Druck erzeugt eine Nachricht
    pid = _neuer_sim(api, "Push", auto=False)
    _material(api)
    f = api.post("/v1/files", files={"file": ("Push.gcode", GCODE)}).json()
    db.run("UPDATE files SET printer_id=? WHERE id=?", (pid, f["id"]))
    sent.clear()

    async def druck():
        await service.start_job(pid, f["id"])
        for _ in range(100):
            await asyncio.sleep(0.05)
            await service.poll_all()
            if service.LIVE[pid]["state"] == "done":
                break
        await asyncio.sleep(0.1)
    run(druck())
    assert any("Push.gcode" in s[2] and "fertig" in s[2] for s in sent)
    api.delete(f"/v1/notify/{cid}")
    api.post(f"/v1/printers/{pid}/clear")


def test_benachrichtigung_fehler_sind_verstaendlich(api):
    from app import notify
    for kind, cfg in (("discord", {"url": "kein-link"}), ("ntfy", {"url": "https://ntfy.example/"}), ("email", {"host": ""})):
        try:
            run(notify.deliver(kind, cfg, "t", "x"))
            assert False, kind
        except ValueError as e:
            assert str(e)


# ───────────── Verschlüsselung und Sicherheit ─────────────
def _roh(sql, args=()):
    """Liest direkt aus der Datenbankdatei, so wie es jemand mit einer gestohlenen Kopie täte."""
    import sqlite3

    from app import config
    if db.IS_PG:
        with db._lock:
            return [tuple(r.values()) for r in db.connect().execute(sql, args).fetchall()]
    c = sqlite3.connect(config.DB_PATH)
    try:
        return c.execute(sql, args).fetchall()
    finally:
        c.close()


def test_geheimnisse_liegen_verschluesselt_in_der_datei(api, client):
    pid = api.post("/v1/printers", json={"name": "Geheim", "link": "Simulator", "api_key": "DRUCKER-GEHEIMNIS-123"}).json()["id"]
    ch = api.post("/v1/notify", json={"kind": "discord", "name": "D", "cfg": {"url": "https://discord.example/api/webhooks/WEBHOOK-GEHEIMNIS"}}).json()["id"]
    roh = str(_roh("SELECT api_key FROM printers WHERE id=?", (pid,))) + str(_roh("SELECT cfg FROM notify WHERE id=?", (ch,))) + str(_roh("SELECT value FROM settings WHERE key='api_key'"))
    assert "GEHEIMNIS" not in roh and roh.count("enc1:") == 3
    if not db.IS_PG:
        assert "GEHEIMNIS" not in open(__import__("app.config", fromlist=["x"]).DB_PATH, "rb").read().decode("latin-1")  # auch nicht irgendwo in der Datei
    # die App selbst sieht den Klartext weiterhin
    assert db.one("SELECT api_key FROM printers WHERE id=?", (pid,))["api_key"] == "DRUCKER-GEHEIMNIS-123"
    key = api.get("/v1/slicer").json()["api_key"]
    assert key and not key.startswith("enc1:")
    assert client.get("/api/version", headers={"X-Api-Key": key}).status_code == 200  # Schlüsselprüfung klappt trotz Verschlüsselung
    # Backup enthält ebenfalls nur Verschlüsseltes
    b = api.post("/v1/system/backup").json()
    from app import config
    raw = (config.DATA_DIR / "backups" / b["name"]).read_bytes()
    if b["name"].endswith(".gz"):
        import gzip
        raw = gzip.decompress(raw)
    assert b"GEHEIMNIS" not in raw
    api.delete(f"/v1/notify/{ch}"); api.delete(f"/v1/printers/{pid}")


def test_altbestand_wird_beim_start_verschluesselt_und_alter_hash_erneuert(api, client):
    from app import auth, crypto
    db.run("INSERT INTO printers(name,short,kind,link,addr,cam,api_key,created) VALUES('Alt','Alt','fdm','Simulator','','','KLARTEXT-ALT',0)")
    legacy = (lambda salt: salt.hex() + "$" + __import__("hashlib").scrypt(b"altespasswort1", salt=salt, n=2**14, r=8, p=1, dklen=32).hex())(b"0123456789abcdef")
    uid = db.run("INSERT INTO users(name,pw,role,created) VALUES('altuser',?,'viewer',0)", (legacy,))
    db.migrate_secrets()
    assert "KLARTEXT" not in str(_roh("SELECT api_key FROM printers WHERE name='Alt'"))
    assert db.one("SELECT api_key FROM printers WHERE name='Alt'")["api_key"] == "KLARTEXT-ALT"
    client.cookies.clear()
    assert client.post("/v1/login", json={"name": "altuser", "password": "altespasswort1"}).status_code == 200  # altes Format funktioniert
    assert db.one("SELECT pw FROM users WHERE id=?", (uid,))["pw"].startswith("s2$")  # und wird erneuert
    client.cookies.clear()
    assert client.post("/v1/login", json={"name": "altuser", "password": "altespasswort1"}).status_code == 200
    db.run("DELETE FROM users WHERE id=?", (uid,)); db.run("DELETE FROM printers WHERE name='Alt'")
    # Manipulation wird erkannt, falscher Schlüssel liefert nichts statt Müll
    t = crypto.enc("geheim")
    assert crypto.dec(t) == "geheim" and t != crypto.enc("geheim")  # frischer Nonce pro Wert
    assert crypto.dec(t[:-4] + ("AAAA" if not t.endswith("AAAA") else "BBBB")) == ""


def test_sitzungen_nur_als_hash_gespeichert(api, client):
    token = client.cookies.get("dc_session")
    assert token and token not in str(_roh("SELECT token FROM sessions"))


def test_kopfzeilen_und_herkunftspruefung(api, client):
    r = client.get("/v1/me")
    assert "default-src 'self'" in r.headers["content-security-policy"] and r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "DENY"
    # Änderung, die von einer fremden Webseite käme, wird abgelehnt (Cookie würde sonst mitgeschickt)
    assert client.post("/v1/materials", json={"material": "X"}, headers={"Origin": "https://boese.example"}).status_code == 403
    assert client.post("/v1/me/password", json={"old": "x", "new": "yyyyyyyyyyyy"}, headers={"Origin": "http://testserver"}).status_code == 422  # eigene Herkunft erreicht die Anwendung


def test_login_bremse_pro_konto(client):
    client.cookies.clear()
    from app import auth
    auth._fails.clear()
    codes = [client.post("/v1/login", json={"name": "opfer", "password": "falsch"}, headers={"X-Forwarded-For": f"10.0.0.{i}"}).status_code for i in range(14)]
    assert 429 in codes
    auth._fails.clear()


def test_zertifikat_wird_erzeugt_und_erneuert(tmp_path, monkeypatch):
    from app import config, tls
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(config, "TLS_NAMES", ["drucker.heim", "192.168.5.7"])
    cert, key = tls.ensure()
    from cryptography import x509
    c = x509.load_pem_x509_certificate(open(cert, "rb").read())
    san = c.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
    assert "drucker.heim" in san.get_values_for_type(x509.DNSName) and "192.168.5.7" in {str(i) for i in san.get_values_for_type(x509.IPAddress)}
    assert oct((tmp_path / "tls" / "key.pem").stat().st_mode & 0o777) == "0o600"  # Schlüssel nur für den Dienst lesbar
    assert tls.ensure() == (cert, key) and open(cert, "rb").read() == c.public_bytes(__import__("cryptography").hazmat.primitives.serialization.Encoding.PEM)  # unverändert
    monkeypatch.setattr(config, "TLS_NAMES", ["anderer.name"])
    tls.ensure()  # neuer Name: Zertifikat wird erneuert
    assert "anderer.name" in x509.load_pem_x509_certificate(open(cert, "rb").read()).extensions.get_extension_for_class(x509.SubjectAlternativeName).value.get_values_for_type(x509.DNSName)
    assert len(tls.fingerprint().split(":")) == 32


def test_sicherung_zurueckspielen(api, tmp_path):
    from app import dbtool
    api.post("/v1/printers", json={"name": "Rundreise", "link": "Simulator", "api_key": "RT-GEHEIM"})
    vorher = {t: db.one(f"SELECT COUNT(*) AS n FROM {t}")["n"] for t in dbtool.TABLES}
    f = tmp_path / "s.json.gz"
    dbtool.export_to(f)
    api.post("/v1/printers", json={"name": "Danach", "link": "Simulator"})  # kommt nach der Sicherung dazu und muss beim Zurückspielen verschwinden
    dbtool.import_tables(__import__("json").loads(__import__("gzip").open(f, "rt").read())["tables"], replace=True)
    assert {t: db.one(f"SELECT COUNT(*) AS n FROM {t}")["n"] for t in dbtool.TABLES} == vorher
    assert db.one("SELECT api_key FROM printers WHERE name='Rundreise'")["api_key"] == "RT-GEHEIM"  # Geheimnisse bleiben les- und verschlüsselbar
    assert api.post("/v1/printers", json={"name": "NachRestore", "link": "Simulator"}).status_code == 201  # Zähler läuft sauber weiter
