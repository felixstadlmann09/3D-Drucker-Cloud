"""OctoPrint über die REST-API (Header X-Api-Key)."""
import httpx

from .base import Adapter, AdapterError, Status, base_url

_MAP = {"Operational": "idle", "Printing": "printing", "Paused": "paused", "Pausing": "paused", "Cancelling": "printing",
        "Offline": "offline", "Error": "error", "Printing from SD": "printing"}


class OctoPrint(Adapter):
    def _url(self): return base_url(self.p["addr"])

    async def _req(self, method, path, **kw):
        try:
            async with httpx.AsyncClient(timeout=kw.pop("timeout", 6), headers={"X-Api-Key": self.p.get("api_key", "")}) as c:
                r = await c.request(method, self._url() + path, **kw)
        except (httpx.HTTPError, OSError) as e:
            raise AdapterError(f"Drucker nicht erreichbar ({type(e).__name__}).") from e
        if r.status_code >= 400:
            raise AdapterError(f"OctoPrint lehnt ab ({r.status_code}): {r.text[:120]}")
        return r.json() if r.content else {}

    async def identify(self):
        try: return str(await self._req("GET", "/api/version"))
        except AdapterError: return ""

    async def status(self):
        j = await self._req("GET", "/api/job")
        try: pr = await self._req("GET", "/api/printer")
        except AdapterError: pr = {}
        t = pr.get("temperature", {})
        state = _MAP.get(j.get("state", ""), "unknown")
        prog = j.get("progress", {})
        done = (prog.get("completion") or 0) / 100
        if state == "idle" and done >= 0.999: state = "done"
        return Status(state=state, file=(j.get("job", {}).get("file", {}) or {}).get("name") or "", progress=done,
                      elapsed=prog.get("printTime") or 0, remaining=prog.get("printTimeLeft"),
                      nozzle=t.get("tool0", {}).get("actual") or 0, nozzle_target=t.get("tool0", {}).get("target") or 0,
                      bed=t.get("bed", {}).get("actual") or 0, bed_target=t.get("bed", {}).get("target") or 0)

    async def datei_hochladen(self, filename, path):
        with open(path, "rb") as fh:
            await self._req("POST", "/api/files/local", files={"file": (filename, fh)}, data={"print": "false"}, timeout=600)

    async def start(self, filename, path):
        await self.datei_hochladen(filename, path)
        await self._req("POST", f"/api/files/local/{filename}", json={"command": "select", "print": True})

    async def pause(self): await self._req("POST", "/api/job", json={"command": "pause", "action": "pause"})
    async def fortsetzen(self): await self._req("POST", "/api/job", json={"command": "pause", "action": "resume"})
    async def abbrechen(self): await self._req("POST", "/api/job", json={"command": "cancel"})

    async def temperatur_setzen(self, nozzle=None, bed=None):
        if nozzle is not None: await self._req("POST", "/api/printer/tool", json={"command": "target", "targets": {"tool0": int(nozzle)}})
        if bed is not None: await self._req("POST", "/api/printer/bed", json={"command": "target", "target": int(bed)})

    async def geschwindigkeit_setzen(self, prozent):
        await self._req("POST", "/api/printer/command", json={"commands": [f"M220 S{int(prozent)}"]})

    async def luefter_setzen(self, prozent):
        await self._req("POST", "/api/printer/command", json={"commands": [f"M106 S{round(int(prozent) * 2.55)}"]})
