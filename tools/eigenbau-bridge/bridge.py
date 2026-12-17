#!/usr/bin/env python3
"""Brücke für Eigenbau-Drucker (z. B. aus Lego Technic): macht aus einem Raspberry Pi einen Drucker, den die Drucker-Cloud steuern kann.
Nur Python-Standardbibliothek, keine Installation nötig.   Start:  python3 bridge.py [--port 8090] [--key GEHEIMES-WORT] [--machine sim|buildhat]

Die Brücke nimmt G-Code entgegen und gibt jede Bewegung an eine "Maschine" weiter. Mitgeliefert:
  sim       tut nur so (zum Ausprobieren, ohne Hardware)
  buildhat  Vorlage für Lego Technic Motoren am Raspberry Pi Build HAT (siehe buildhat_machine.py, NICHT an echter Hardware getestet)
Eigene Maschine: Klasse mit den Methoden home(), move(x, y, z, e, feed), set_temps(nozzle, bed), temps() schreiben."""
import argparse
import hmac
import json
import math
import re
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


class SimMachine:
    """Tut nur so. speedup=60 heißt: eine Minute Druck dauert eine Sekunde."""
    def __init__(self, speedup: float = 1.0):
        self.speedup, self.nozzle, self.bed, self.nt, self.bt, self.pos = speedup, 22.0, 22.0, 0.0, 0.0, [0.0, 0.0, 0.0]

    def home(self): self.pos = [0.0, 0.0, 0.0]

    def move(self, x, y, z, e, feed):
        d = math.dist(self.pos, [x, y, z])
        self.pos = [x, y, z]
        time.sleep(min(d / max(feed / 60.0, 1.0) / self.speedup, 2.0))

    def set_temps(self, nozzle=None, bed=None):
        if nozzle is not None: self.nt = nozzle
        if bed is not None: self.bt = bed

    def temps(self):
        self.nozzle += (self.nt - self.nozzle) * 0.3 if self.nt else (22 - self.nozzle) * 0.05
        self.bed += (self.bt - self.bed) * 0.3 if self.bt else (22 - self.bed) * 0.05
        return round(self.nozzle, 1), round(self.nt, 1), round(self.bed, 1), round(self.bt, 1)


_AX = re.compile(r"([XYZEF])(-?\d+\.?\d*)", re.I)
_S = re.compile(r"S(-?\d+\.?\d*)", re.I)


class Job(threading.Thread):
    """Arbeitet eine G-Code-Datei Zeile für Zeile ab. Pause und Abbruch greifen zwischen zwei Zeilen."""
    def __init__(self, machine, path: Path, name: str):
        super().__init__(daemon=True)
        self.m, self.name = machine, name
        self.lines = [l.strip() for l in path.read_text(errors="ignore").splitlines()]
        self.layers = sum(1 for l in self.lines if l.startswith((";LAYER_CHANGE", ";Z:")))
        self.i, self.layer, self.state, self.t0, self.paused_for, self.message = 0, 0, "printing", time.time(), 0.0, ""
        self.pause, self.stop = threading.Event(), threading.Event()

    def progress(self): return self.i / max(1, len(self.lines))

    def run(self):
        pos, feed, rel_e = [0.0, 0.0, 0.0], 3000.0, False
        try:
            for self.i, line in enumerate(self.lines, 1):
                while self.pause.is_set() and not self.stop.is_set():
                    self.state = "paused"; self.paused_for += 0.2; time.sleep(0.2)
                if self.stop.is_set():
                    self.state = "cancelled"; return
                self.state = "printing"
                if line.startswith((";LAYER_CHANGE", ";Z:")): self.layer += 1
                code = line.split(";")[0].strip().upper()
                if not code: continue
                g = code.split()[0]
                if g in ("G0", "G1"):
                    v = {k.upper(): float(n) for k, n in _AX.findall(code)}
                    feed = v.get("F", feed)
                    pos = [v.get("X", pos[0]), v.get("Y", pos[1]), v.get("Z", pos[2])]
                    self.m.move(*pos, v.get("E", 0.0), feed)
                elif g == "G28": self.m.home(); pos = [0.0, 0.0, 0.0]
                elif g in ("M104", "M109"):
                    m = _S.search(code); self.m.set_temps(nozzle=float(m.group(1)) if m else None)
                elif g in ("M140", "M190"):
                    m = _S.search(code); self.m.set_temps(bed=float(m.group(1)) if m else None)
            self.state = "done"
        except Exception as e:  # nie still sterben: die Cloud soll den Fehler sehen
            self.state, self.message = "error", f"{type(e).__name__}: {e}"


class Bridge:
    def __init__(self, machine, folder: Path, key: str = ""):
        self.m, self.folder, self.key, self.job = machine, folder, key, None
        folder.mkdir(parents=True, exist_ok=True)

    def status(self) -> dict:
        n, nt, b, bt = self.m.temps()
        j = self.job
        if not j:
            return {"state": "idle", "nozzle": n, "nozzle_target": nt, "bed": b, "bed_target": bt}
        el = time.time() - j.t0 - j.paused_for
        p = j.progress()
        state = "heating" if j.state == "printing" and nt and n < nt - 8 and p < 0.01 else j.state
        return {"state": state, "file": j.name, "progress": round(p, 4), "elapsed": round(el), "remaining": round(el / p * (1 - p)) if p > 0.01 else None,
                "nozzle": n, "nozzle_target": nt, "bed": b, "bed_target": bt, "layer": j.layer, "layers": j.layers, "message": j.message}

    def command(self, d: dict) -> tuple[int, dict]:
        c, j = d.get("command"), self.job
        busy = j is not None and j.is_alive()
        if c == "start":
            name = Path(str(d.get("file", ""))).name
            f = self.folder / name
            if not name or not f.is_file(): return 404, {"detail": "Datei nicht gefunden. Erst hochladen."}
            if busy: return 409, {"detail": "Es läuft schon ein Druck."}
            self.job = Job(self.m, f, name); self.job.start()
        elif c in ("pause", "resume", "cancel"):
            if not busy: return 409, {"detail": "Es läuft kein Druck."}
            if c == "pause": j.pause.set()
            elif c == "resume": j.pause.clear()
            else: j.stop.set(); j.pause.clear()
        else:
            return 422, {"detail": "Unbekannter Befehl."}
        return 200, {"ok": True}


def make_handler(b: Bridge):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a): pass

        def _send(self, code, obj):
            body = json.dumps(obj).encode()
            self.send_response(code); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)

        def _auth(self) -> bool:
            if b.key and not hmac.compare_digest(self.headers.get("X-Api-Key", ""), b.key):
                self._send(401, {"detail": "Schlüssel fehlt oder falsch."}); return False
            return True

        def do_GET(self):
            if not self._auth(): return
            if self.path == "/v1/status": self._send(200, b.status())
            elif self.path == "/v1/info": self._send(200, {"api": "drucker-cloud-eigenbau", "version": 1})
            else: self._send(404, {"detail": "Unbekannt."})

        def _body(self) -> bytes:
            return self.rfile.read(int(self.headers.get("Content-Length") or 0))

        def do_PUT(self):
            if not self._auth(): return
            m = re.fullmatch(r"/v1/files/([^/\\]+)", self.path)
            if not m: return self._send(404, {"detail": "Unbekannt."})
            data = self._body()
            if len(data) > 200 * 1024 * 1024: return self._send(413, {"detail": "Datei zu groß."})
            (b.folder / Path(m.group(1)).name).write_bytes(data)
            self._send(201, {"ok": True})

        def do_POST(self):
            if not self._auth(): return
            try: d = json.loads(self._body() or b"{}")
            except ValueError: return self._send(422, {"detail": "Ungültiges JSON."})
            if self.path == "/v1/job": self._send(*b.command(d))
            elif self.path == "/v1/temperature":
                b.m.set_temps(d.get("nozzle"), d.get("bed")); self._send(200, {"ok": True})
            else: self._send(404, {"detail": "Unbekannt."})
    return H


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8090)
    ap.add_argument("--key", default="", help="optionales Schlüsselwort; dasselbe trägst du in der Cloud beim Drucker ein")
    ap.add_argument("--machine", choices=["sim", "buildhat"], default="sim")
    ap.add_argument("--folder", default="eigenbau-dateien")
    ap.add_argument("--speedup", type=float, default=1.0, help="nur sim: schneller ablaufen lassen")
    a = ap.parse_args()
    if a.machine == "buildhat":
        from buildhat_machine import BuildHatMachine
        machine = BuildHatMachine()
    else:
        machine = SimMachine(a.speedup)
    srv = ThreadingHTTPServer(("0.0.0.0", a.port), make_handler(Bridge(machine, Path(a.folder), a.key)))
    print(f"Brücke läuft auf Port {a.port} (Maschine: {a.machine}). Beenden mit Strg+C.")
    srv.serve_forever()


if __name__ == "__main__":
    main()
