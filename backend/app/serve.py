"""Startpunkt des Containers:  python -m app.serve   (mit HTTPS)   oder   python -m app.serve --health  (Gesundheitsprüfung)."""
import os
import ssl
import sys
import urllib.request

from . import config

PORT = int(os.environ.get("PORT_INNER", "8080"))


def health() -> int:
    ctx = ssl._create_unverified_context()  # nur gegen den eigenen Container, nichts verlässt ihn
    url = f"{'https' if config.TLS else 'http'}://127.0.0.1:{PORT}/health"
    try:
        return 0 if urllib.request.urlopen(url, timeout=3, context=ctx if config.TLS else None).status == 200 else 1
    except Exception:
        return 1


def main():
    import uvicorn
    kw = {}
    if config.TLS:
        from . import tls
        cert, key = tls.ensure()
        kw = {"ssl_certfile": cert, "ssl_keyfile": key}
        config.COOKIE_SECURE = True  # Sitzungs-Cookie nur noch über HTTPS
    uvicorn.run("app.main:app", host="0.0.0.0", port=PORT, proxy_headers=True, **kw)


if __name__ == "__main__":
    sys.exit(health()) if "--health" in sys.argv else main()
