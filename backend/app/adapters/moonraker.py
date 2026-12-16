"""Klipper über Moonraker (HTTP, Port 7125). Gilt für K1 Max mit Root-Zugang, Voron u. a."""
import httpx

from .base import Adapter, AdapterError, Status, base_url

_MAP = {"standby": "idle", "printing": "printing", "paused": "paused", "complete": "done",
        "cancelled": "cancelled", "error": "error"}


class Moonraker(Adapter):
    def __init__(self, printer):
        super().__init__(printer)
        self.url = None

    def _url(self):
        return base_url(self.p["addr"], 7125)

    def _headers(self):
        return {"X-Api-Key": self.p["api_key"]} if self.p.get("api_key") else {}

    async def _req(self, method, path, **kw):
        try:
            async with httpx.AsyncClient(timeout=kw.pop("timeout", 6), headers=self._headers()) as c:
                r = await c.request(method, self._url() + path, **kw)
        except (httpx.HTTPError, OSError) as e:
            raise AdapterError(f"Drucker nicht erreichbar ({type(e).__name__}).") from e
        if r.status_code >= 400:
            raise AdapterError(f"Drucker lehnt ab ({r.status_code}): {r.text[:120]}")
        return r.json() if r.content else {}

    async def identify(self):
        out = []
        for path in ("/server/info", "/printer/info"):
            try:
                out.append(str(await self._req("GET", path)))
            except AdapterError:
                pass
        return " ".join(out)

    async def status(self):
        d = await self._req("GET", "/printer/objects/query?extruder&heater_bed&print_stats&display_status&gcode_move&fan&virtual_sdcard")
        s = d.get("result", {}).get("status", {})
        ps, ex, hb = s.get("print_stats", {}), s.get("extruder", {}), s.get("heater_bed", {})
        state = _MAP.get(ps.get("state", ""), "unknown")
        prog = float(s.get("virtual_sdcard", {}).get("progress") or s.get("display_status", {}).get("progress") or 0)
        el = float(ps.get("print_duration") or 0)
        rem = (el / prog - el) if state in ("printing", "paused") and prog > 0.01 else None
        info = ps.get("info") or {}
        if state == "printing" and ex.get("target", 0) and ex.get("temperature", 0) < ex["target"] - 5 and prog < 0.001:
            state = "heating"
        return Status(state=state, file=ps.get("filename") or "", progress=prog, elapsed=el, remaining=rem,
                      nozzle=ex.get("temperature", 0), nozzle_target=ex.get("target", 0),
                      bed=hb.get("temperature", 0), bed_target=hb.get("target", 0),
                      speed=round(s.get("gcode_move", {}).get("speed_factor", 1) * 100),
                      fan=round(s.get("fan", {}).get("speed", 0) * 100),
                      layer=info.get("current_layer") or 0, layers=info.get("total_layer") or 0,
                      message=ps.get("message", ""))

    async def datei_hochladen(self, filename, path):
        with open(path, "rb") as fh:
            await self._req("POST", "/server/files/upload", files={"file": (filename, fh)},
                            data={"root": "gcodes", "print": "false"}, timeout=600)

    async def start(self, filename, path):
        await self.datei_hochladen(filename, path)
        await self._req("POST", "/printer/print/start", params={"filename": filename})

    async def pause(self): await self._req("POST", "/printer/print/pause")
    async def fortsetzen(self): await self._req("POST", "/printer/print/resume")
    async def abbrechen(self): await self._req("POST", "/printer/print/cancel")

    async def _gcode(self, script):
        await self._req("POST", "/printer/gcode/script", params={"script": script})

    async def temperatur_setzen(self, nozzle=None, bed=None):
        if nozzle is not None: await self._gcode(f"M104 S{int(nozzle)}")
        if bed is not None: await self._gcode(f"M140 S{int(bed)}")

    async def geschwindigkeit_setzen(self, prozent): await self._gcode(f"M220 S{int(prozent)}")
    async def luefter_setzen(self, prozent): await self._gcode(f"M106 S{round(int(prozent) * 2.55)}")

    async def kamera_url(self):
        if self.p.get("cam"):
            return self.p["cam"]
        try:
            d = await self._req("GET", "/server/webcams/list")
            for w in d.get("result", {}).get("webcams", []):
                u = w.get("stream_url") or ""
                if u:
                    return u if "://" in u else self._url() + (u if u.startswith("/") else "/" + u)
        except AdapterError:
            pass
        return ""
