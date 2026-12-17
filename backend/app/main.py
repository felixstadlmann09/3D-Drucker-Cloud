"""Einstieg: baut die App zusammen. Start mit: uvicorn app.main:app"""
import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from . import adapters, api, auth, backup, config, db, octocompat, service

log = logging.getLogger("drucker-cloud")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.connect()
    pw = auth.init_credentials()
    if pw:
        note = config.DATA_DIR / "ERSTES_PASSWORT.txt"
        note.write_text(f"Anmeldung an der Drucker-Cloud: Name admin, Passwort {pw}\nBitte nach dem ersten Anmelden notieren und diese Datei löschen.\n")
        note.chmod(0o600)
        log.warning("=" * 60)
        log.warning("ERSTER START. Anmeldung: Name admin, Passwort %s", pw)
        log.warning("Es steht auch in %s", note)
        log.warning("=" * 60)
    adapters.load_plugins(config.DATA_DIR / "plugins")
    tasks = [asyncio.create_task(service.poller()), asyncio.create_task(backup.loop())]
    yield
    for t in tasks: t.cancel()
    db.close()


app = FastAPI(title="Drucker-Cloud", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.include_router(api.public)
app.include_router(api.router)
app.include_router(api.admin)
app.include_router(api.key_router)
app.include_router(octocompat.router)


@app.get("/health")
def health():
    return {"ok": True}


@app.exception_handler(Exception)
async def boom(request, exc):
    log.exception("Unerwarteter Fehler bei %s", request.url.path)
    return JSONResponse({"detail": "Interner Fehler. Details stehen im Protokoll des Servers."}, status_code=500)


if config.FRONTEND_DIR.exists():
    app.mount("/", StaticFiles(directory=config.FRONTEND_DIR, html=True), name="frontend")
