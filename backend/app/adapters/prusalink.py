"""PrusaLink (API v1). Hinweis: ohne echten Prusa-Drucker nur nach der Dokumentation gebaut, nicht getestet."""
import httpx

from .base import Adapter, AdapterError, Status, base_url

_MAP = {"IDLE": "idle", "READY": "idle", "PRINTING": "printing", "PAUSED": "paused", "FINISHED": "done",
        "STOPPED": "cancelled", "ERROR": "error", "BUSY": "heating", "ATTENTION": "error"}


class PrusaLink(Adapter):
    def _url(self): return base_url(self.p["addr"])

    async def _req(self, method, path, **kw):
        try:
            async with httpx.AsyncClient(timeout=kw.pop("timeout", 6), headers={"X-Api-Key": self.p.get("api_key", "")}) as c:
                r = await c.request(method, self._url() + path, **kw)
        except (httpx.HTTPError, OSError) as e:
            raise AdapterError(f"Drucker nicht erreichbar ({type(e).__name__}).") from e
        if r.status_code >= 400:
            raise AdapterError(f"PrusaLink lehnt ab ({r.status_code}): {r.text[:120]}")
        return r.json() if r.content else {}

    async def identify(self):
        try: return str(await self._req("GET", "/api/version"))
        except AdapterError: return ""

    async def status(self):
        d = await self._req("GET", "/api/v1/status")
        pr, job = d.get("printer", {}), d.get("job") or {}
        self._job = job.get("id")
        return Status(state=_MAP.get(pr.get("state", ""), "unknown"), file=(job.get("file") or {}).get("name", "") if isinstance(job.get("file"), dict) else "",
                      progress=(job.get("progress") or 0) / 100, elapsed=job.get("time_printing") or 0, remaining=job.get("time_remaining"),
                      nozzle=pr.get("temp_nozzle") or 0, nozzle_target=pr.get("target_nozzle") or 0,
                      bed=pr.get("temp_bed") or 0, bed_target=pr.get("target_bed") or 0,
                      speed=pr.get("speed") or 100, fan=round((pr.get("fan_print") or 0) / 2.55) if (pr.get("fan_print") or 0) > 100 else (pr.get("fan_print") or 0))

    async def datei_hochladen(self, filename, path):
        with open(path, "rb") as fh:
            await self._req("PUT", f"/api/v1/files/local/{filename}", content=fh.read(), headers={"Overwrite": "?1", "Content-Type": "application/octet-stream"}, timeout=600)

    async def start(self, filename, path):
        with open(path, "rb") as fh:
            await self._req("PUT", f"/api/v1/files/local/{filename}", content=fh.read(), headers={"Print-After-Upload": "?1", "Overwrite": "?1", "Content-Type": "application/octet-stream"}, timeout=600)

    async def _job_id(self):
        d = await self._req("GET", "/api/v1/status")
        jid = (d.get("job") or {}).get("id")
        if not jid: raise AdapterError("Kein laufender Auftrag.")
        return jid

    async def pause(self): await self._req("PUT", f"/api/v1/job/{await self._job_id()}/pause")
    async def fortsetzen(self): await self._req("PUT", f"/api/v1/job/{await self._job_id()}/resume")
    async def abbrechen(self): await self._req("DELETE", f"/api/v1/job/{await self._job_id()}")
    async def temperatur_setzen(self, nozzle=None, bed=None): raise AdapterError("PrusaLink erlaubt kein direktes Setzen der Temperatur.")
