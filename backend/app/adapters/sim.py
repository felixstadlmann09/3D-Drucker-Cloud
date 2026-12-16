"""Simulator zum Ausprobieren ohne echten Drucker. Läuft schneller als echte Zeit (SIM_SPEEDUP)."""
import time

from .. import config
from .base import Adapter, AdapterError, Status

_STATE: dict[int, dict] = {}


class Sim(Adapter):
    def _s(self):
        return _STATE.setdefault(self.p["id"], {"state": "idle", "file": "", "secs": 0, "t": 0.0, "last": time.time(),
                                                "noz": 23.0, "bed": 23.0, "nt": 0, "bt": 0, "speed": 100, "fan": 0, "layers": 100})

    def _tick(self):
        s = self._s()
        now = time.time()
        dt = (now - s["last"]) * config.SIM_SPEEDUP
        s["last"] = now
        k = min(1.0, dt / 60)
        s["noz"] += ((s["nt"] or 23) - s["noz"]) * k
        s["bed"] += ((s["bt"] or 23) - s["bed"]) * k
        if s["state"] == "heating" and abs(s["noz"] - (s["nt"] or 23)) < 3 and abs(s["bed"] - (s["bt"] or 23)) < 2:
            s["state"] = "printing"
        if s["state"] == "printing":
            s["t"] += dt * s["speed"] / 100
            if s["t"] >= s["secs"]:
                s["t"], s["state"], s["nt"], s["bt"] = s["secs"], "done", 0, 0
        return s

    async def status(self):
        s = self._tick()
        prog = s["t"] / s["secs"] if s["secs"] else 0
        return Status(state=s["state"], file=s["file"], progress=prog, elapsed=s["t"],
                      remaining=(s["secs"] - s["t"]) * 100 / s["speed"] if s["state"] in ("printing", "paused", "heating") else None,
                      nozzle=round(s["noz"], 1), nozzle_target=s["nt"], bed=round(s["bed"], 1), bed_target=s["bt"],
                      speed=s["speed"], fan=s["fan"], layer=round(prog * s["layers"]), layers=s["layers"] if s["state"] != "idle" else 0)

    async def start(self, filename, path):
        s = self._s()
        if s["state"] in ("printing", "heating", "paused"):
            raise AdapterError("Der Simulator druckt schon.")
        meta = self.p.get("_meta") or {}
        s.update(state="heating", file=filename, secs=meta.get("secs") or 1800, t=0.0, last=time.time(),
                 nt=meta.get("nozzle") or 210, bt=meta.get("bed") or 60, layers=meta.get("layers") or 100, fan=100)

    async def pause(self):
        s = self._tick()
        if s["state"] in ("printing", "heating"): s["state"], s["was"] = "paused", s["state"]

    async def fortsetzen(self):
        s = self._tick()
        if s["state"] == "paused": s["state"] = s.get("was", "printing")

    async def abbrechen(self):
        s = self._tick()
        if s["state"] in ("printing", "heating", "paused"): s.update(state="cancelled", nt=0, bt=0)

    async def temperatur_setzen(self, nozzle=None, bed=None):
        s = self._s()
        if nozzle is not None: s["nt"] = int(nozzle)
        if bed is not None: s["bt"] = int(bed)

    async def geschwindigkeit_setzen(self, prozent): self._s()["speed"] = int(prozent)
    async def luefter_setzen(self, prozent): self._s()["fan"] = int(prozent)

    async def datei_hochladen(self, filename, path): pass

    def reset(self):
        """Nach 'Druckbett ist leer'."""
        s = self._s()
        s.update(state="idle", file="", t=0.0, secs=0)


def clear(printer_id: int):
    s = _STATE.get(printer_id)
    if s and s["state"] in ("done", "cancelled", "error"):
        s.update(state="idle", file="", t=0.0, secs=0)
