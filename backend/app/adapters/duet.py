"""Duet / RepRapFirmware 3 (Duet 2 und 3, Standalone-Modus) über die HTTP-Schnittstelle rr_model, rr_gcode, rr_upload.
Nach der öffentlichen Dokumentation von RepRapFirmware gebaut, gegen nachgebauten Duet getestet, NICHT an echter Hardware geprüft.
Passwort (falls am Duet gesetzt) im Feld API-Schlüssel, sonst leer lassen."""
import httpx

from .base import Adapter, AdapterError, Status, base_url

_MAP = {"idle": "idle", "processing": "printing", "simulating": "printing", "pausing": "paused", "paused": "paused",
        "resuming": "printing", "cancelling": "printing", "busy": "printing", "changingTool": "printing",
        "halted": "error", "off": "offline"}


class Duet(Adapter):
    label = "Duet (RepRapFirmware)"

    async def _req(self, method, path, **kw):
        try:
            async with httpx.AsyncClient(timeout=kw.pop("timeout", 8)) as c:
                pw = self.p.get("api_key")
                if pw:  # Sitzung öffnen, nur wenn ein Passwort eingetragen ist
                    await c.get(base_url(self.p["addr"], 80) + "/rr_connect", params={"password": pw})
                r = await c.request(method, base_url(self.p["addr"], 80) + path, **kw)
        except (httpx.HTTPError, OSError) as e:
            raise AdapterError(f"Drucker nicht erreichbar ({type(e).__name__}).") from e
        if r.status_code >= 400:
            raise AdapterError(f"Drucker lehnt ab ({r.status_code}): {r.text[:120]}")
        return r

    async def _gcode(self, code):
        await self._req("GET", "/rr_gcode", params={"gcode": code})

    async def identify(self):
        try:
            return (await self._req("GET", "/rr_model", params={"key": "boards"})).text
        except AdapterError:
            return ""

    async def status(self):
        d = (await self._req("GET", "/rr_model", params={"flags": "d99vn"})).json().get("result", {})
        st = d.get("state", {}).get("status", "")
        job, heat = d.get("job", {}), d.get("heat", {}).get("heaters", [])
        f = job.get("file", {}) or {}
        size, pos = f.get("size") or 0, job.get("filePosition") or 0
        state = _MAP.get(st, "unknown")
        prog = (pos / size) if size and state in ("printing", "paused") else 0.0
        left = (job.get("timesLeft") or {}).get("file")
        bed_i = (d.get("heat", {}).get("bedHeaters") or [0])[0]
        bed = heat[bed_i] if 0 <= bed_i < len(heat) else {}
        noz = heat[1] if len(heat) > 1 else {}
        return Status(state=state, file=(f.get("fileName") or "").rsplit("/", 1)[-1], progress=min(1.0, prog),
                      elapsed=float(job.get("duration") or 0), remaining=left if state == "printing" else None,
                      nozzle=noz.get("current", 0), nozzle_target=noz.get("active", 0),
                      bed=bed.get("current", 0), bed_target=bed.get("active", 0),
                      speed=round(d.get("move", {}).get("speedFactor", 1) * 100),
                      layer=job.get("layer") or 0, layers=f.get("numLayers") or 0)

    async def datei_hochladen(self, filename, path):
        with open(path, "rb") as fh:
            await self._req("POST", "/rr_upload", params={"name": "0:/gcodes/" + filename}, content=fh.read(), timeout=600)

    async def start(self, filename, path):
        await self.datei_hochladen(filename, path)
        await self._gcode(f'M32 "0:/gcodes/{filename}"')

    async def pause(self): await self._gcode("M25")
    async def fortsetzen(self): await self._gcode("M24")
    async def abbrechen(self): await self._gcode("M0")

    async def temperatur_setzen(self, nozzle=None, bed=None):
        if nozzle is not None: await self._gcode(f"M104 S{int(nozzle)}")
        if bed is not None: await self._gcode(f"M140 S{int(bed)}")

    async def geschwindigkeit_setzen(self, prozent): await self._gcode(f"M220 S{int(prozent)}")
    async def luefter_setzen(self, prozent): await self._gcode(f"M106 S{round(int(prozent) * 2.55)}")
