"""Register: Verbindungsart -> Adapter-Klasse."""
from .base import Adapter, AdapterError, Status
from .manual import Manual
from .moonraker import Moonraker
from .octoprint import OctoPrint
from .prusalink import PrusaLink
from .sim import Sim

# Bambu Lab fehlt hier mit Absicht (gesperrt, siehe guard.py).
LINKS = {
    "Moonraker": Moonraker, "OctoPrint": OctoPrint, "PrusaLink": PrusaLink,
    "Simulator": Sim, "Datei": Manual,
    # Systeme ohne eigene Schnittstelle laufen über den Dateiweg. Anycubic/Creality-Brücken
    # (kobra-connect, Rinkhals) sprechen Moonraker: dann "Moonraker" wählen.
    "Anycubic": Manual, "Creality": Manual, "Elegoo": Manual,
}


def make(printer: dict) -> Adapter:
    cls = LINKS.get(printer["link"])
    if not cls:
        raise AdapterError(f"Unbekannte Verbindungsart: {printer['link']}")
    return cls(printer)
