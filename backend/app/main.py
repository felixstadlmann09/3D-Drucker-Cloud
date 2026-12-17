"""Einstieg: baut die App zusammen. Start mit: uvicorn app.main:app"""
import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from urllib.parse import urlparse

from . import adapters, api, auth, backup, config, db, octocompat, service

log = logging.getLogger("drucker-cloud")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.connect()
    db.migrate_secrets()  # Altbestand verschlüsseln
    if not db.IS_PG:
        try:
            config.DB_PATH.chmod(0o600)
        except OSError:
            pass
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


CSP = ("default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; script-src 'self'; connect-src 'self'; "
       "object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'")
SEC_HEADERS = [(b"content-security-policy", CSP.encode()), (b"x-content-type-options", b"nosniff"), (b"x-frame-options", b"DENY"),
               (b"referrer-policy", b"no-referrer"), (b"permissions-policy", b"camera=(), microphone=(), geolocation=()"),
               (b"cross-origin-opener-policy", b"same-origin")]


class SecurityMiddleware:
    """Sicherheits-Kopfzeilen für jede Antwort und Herkunftsprüfung bei Änderungen (gegen Angriffe aus fremden Webseiten, CSRF)."""
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        h = {k.decode("latin-1"): v.decode("latin-1") for k, v in scope["headers"]}
        origin = h.get("origin")
        if origin and scope["method"] not in ("GET", "HEAD", "OPTIONS"):
            host = urlparse(origin).netloc
            if host not in (h.get("host", ""), h.get("x-forwarded-host", "")):
                body = b'{"detail":"Anfrage von fremder Herkunft abgelehnt."}'
                await send({"type": "http.response.start", "status": 403, "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())]})
                return await send({"type": "http.response.body", "body": body})

        async def send2(msg):
            if msg["type"] == "http.response.start":
                msg["headers"] = list(msg.get("headers", [])) + SEC_HEADERS
            await send(msg)
        await self.app(scope, receive, send2)


app = FastAPI(title="Drucker-Cloud", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(SecurityMiddleware)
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
