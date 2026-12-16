"""Gemeinsame Schnittstelle aller Drucker-Adapter."""
from dataclasses import dataclass, field


class AdapterError(Exception):
    """Der Drucker hat nicht geantwortet oder die Aktion abgelehnt (Text ist für Menschen gedacht)."""


@dataclass
class Status:
    # state: idle | printing | paused | heating | done | cancelled | error | offline | unknown
    state: str = "offline"
    file: str = ""
    progress: float = 0.0          # 0..1
    elapsed: float = 0.0           # Sekunden
    remaining: float | None = None  # Sekunden
    nozzle: float = 0.0
    nozzle_target: float = 0.0
    bed: float = 0.0               # bei Resin: Resin-Temperatur
    bed_target: float = 0.0
    speed: int = 100
    fan: int = 0
    layer: int = 0
    layers: int = 0
    message: str = ""
    controllable: bool = True

    def as_dict(self) -> dict:
        return self.__dict__.copy()


class Adapter:
    """Ein Modul pro System. Alle Methoden sind async."""
    live = True

    def __init__(self, printer: dict):
        self.p = printer

    async def identify(self) -> str:
        """Liefert Text zur Selbstauskunft des Druckers (für die Bambu-Prüfung). Darf scheitern."""
        return ""

    async def status(self) -> Status: raise NotImplementedError
    async def start(self, filename: str, path: str) -> None: raise NotImplementedError
    async def pause(self) -> None: raise NotImplementedError
    async def fortsetzen(self) -> None: raise NotImplementedError
    async def abbrechen(self) -> None: raise NotImplementedError
    async def temperatur_setzen(self, nozzle: float | None = None, bed: float | None = None) -> None: raise NotImplementedError
    async def geschwindigkeit_setzen(self, prozent: int) -> None: raise AdapterError("Nicht unterstützt.")
    async def luefter_setzen(self, prozent: int) -> None: raise AdapterError("Nicht unterstützt.")
    async def datei_hochladen(self, filename: str, path: str) -> None: raise NotImplementedError
    async def kamera_url(self) -> str: return self.p.get("cam") or ""


def base_url(addr: str, default_port: int | None = None) -> str:
    a = (addr or "").strip().rstrip("/")
    if not a:
        raise AdapterError("Keine Adresse eingetragen.")
    if "://" not in a:
        a = "http://" + a
    if default_port:
        from urllib.parse import urlparse
        u = urlparse(a)
        if u.port is None:
            a = f"{u.scheme}://{u.hostname}:{default_port}{u.path}".rstrip("/")
    return a
