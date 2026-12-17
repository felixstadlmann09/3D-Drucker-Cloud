"""Eigenbau-Drucker (z. B. aus Lego Technic gebaut) über die einfache Drucker-Cloud-Schnittstelle (Version 1).
Die Schnittstelle ist in docs/LEGO.md beschrieben. Eine fertige Brücke für Raspberry Pi liegt in tools/eigenbau-bridge/.
  GET  /v1/status                   Zustand, Fortschritt, Temperaturen
  PUT  /v1/files/<Name>             G-Code hochladen (roher Inhalt im Body)
  POST /v1/job  {"command": "start", "file": "<Name>"}   |  "pause" | "resume" | "cancel"
Optional: Header X-Api-Key."""
import httpx

from .base import Adapter, AdapterError, Status, base_url

STATES = {"idle", "printing", "heating", "paused", "done", "cancelled", "error", "offline"}


class Eigenbau(Adapter):
    label = "Eigenbau / Lego-Selbstbau (einfache Schnittstelle)"

    def _url(self):
        return base_url(self.p["addr"], 8090)

    async def _req(self, method, path, **kw):
        hdr = {"X-Api-Key": self.p["api_key"]} if self.p.get("api_key") else {}
        try:
            async with httpx.AsyncClient(timeout=kw.pop("timeout", 6), headers=hdr) as c:
                r = await c.request(method, self._url() + path, **kw)
        except (httpx.HTTPError, OSError) as e:
            raise AdapterError(f"Drucker nicht erreichbar ({type(e).__name__}).") from e
        if r.status_code == 401:
            raise AdapterError("Der Drucker verlangt einen Schlüssel. Trage ihn beim Drucker ein.")
        if r.status_code >= 400:
            raise AdapterError(f"Der Drucker lehnt ab ({r.status_code}): {r.text[:120]}")
        return r.json() if r.content else {}

    async def identify(self):
        try:
            return str(await self._req("GET", "/v1/info"))
        except AdapterError:
            return ""

    async def status(self):
        j = await self._req("GET", "/v1/status")
        state = j.get("state", "unknown")
        if state not in STATES:
            state = "unknown"
        return Status(state=state, file=j.get("file") or "", progress=float(j.get("progress") or 0), elapsed=float(j.get("elapsed") or 0),
                      remaining=j.get("remaining"), nozzle=float(j.get("nozzle") or 0), nozzle_target=float(j.get("nozzle_target") or 0),
                      bed=float(j.get("bed") or 0), bed_target=float(j.get("bed_target") or 0), layer=int(j.get("layer") or 0),
                      layers=int(j.get("layers") or 0), message=j.get("message") or "")

    async def datei_hochladen(self, filename, path):
        with open(path, "rb") as fh:
            await self._req("PUT", "/v1/files/" + httpx.URL(filename).path.lstrip("/"), content=fh.read(), timeout=600)

    async def start(self, filename, path):
        await self.datei_hochladen(filename, path)
        await self._req("POST", "/v1/job", json={"command": "start", "file": filename})

    async def pause(self): await self._req("POST", "/v1/job", json={"command": "pause"})
    async def fortsetzen(self): await self._req("POST", "/v1/job", json={"command": "resume"})
    async def abbrechen(self): await self._req("POST", "/v1/job", json={"command": "cancel"})

    async def temperatur_setzen(self, nozzle=None, bed=None):
        await self._req("POST", "/v1/temperature", json={"nozzle": nozzle, "bed": bed})
