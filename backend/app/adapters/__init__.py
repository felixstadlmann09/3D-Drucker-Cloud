"""Register: Verbindungsart -> Adapter-Klasse. Eigene Adapter lassen sich als Plugin nachinstallieren (siehe docs/ADAPTER.md)."""
import importlib.util
import logging
import re
from pathlib import Path

from .base import Adapter, AdapterError, Status
from .duet import Duet
from .manual import Manual
from .moonraker import Moonraker
from .octoprint import OctoPrint
from .prusalink import PrusaLink
from .sdcp import SDCP
from .sim import Sim

log = logging.getLogger("drucker-cloud")

# Bambu Lab fehlt hier mit Absicht (gesperrt, siehe guard.py).
LINKS = {
    "Moonraker": Moonraker, "OctoPrint": OctoPrint, "PrusaLink": PrusaLink,
    "SDCP": SDCP, "Duet": Duet, "Simulator": Sim, "Datei": Manual,
    # Systeme ohne eigene Schnittstelle laufen über den Dateiweg. Anycubic/Creality-Brücken
    # (kobra-connect, Rinkhals) sprechen Moonraker: dann "Moonraker" wählen.
    "Anycubic": Manual, "Creality": Manual, "Elegoo": Manual,
}
LABELS = {"Moonraker": "Klipper (Moonraker)", "OctoPrint": "OctoPrint", "PrusaLink": "PrusaLink",
          "Datei": "Nur Dateiweg (ohne Live-Daten)", "Anycubic": "Anycubic (alle Modelle, Dateiweg)", "Creality": "Creality (Dateiweg)",
          "Elegoo": "Elegoo (Dateiweg)", "SDCP": SDCP.label, "Duet": Duet.label, "Simulator": "Simulator (zum Ausprobieren)"}
BUILTIN = set(LINKS)
PLUGINS: dict[str, str] = {}  # Name -> Datei, aus der das Plugin kommt
_BAMBU = re.compile(r"bambu|bblp", re.I)


def load_plugins(folder: Path) -> list[str]:
    """Lädt alle *.py aus dem Plugin-Ordner. Jedes Plugin definiert ADAPTERS = {"Name": Klasse} (Klasse hat optional .label).
    ACHTUNG: Plugins sind Python-Code mit vollem Zugriff. Nur eigene oder geprüfte Plugins ablegen."""
    loaded: list[str] = []
    if not folder.is_dir():
        return loaded
    for f in sorted(folder.glob("*.py")):
        try:
            spec = importlib.util.spec_from_file_location(f"drucker_plugin_{f.stem}", f)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            for name, cls in getattr(mod, "ADAPTERS", {}).items():
                if name in BUILTIN:
                    raise ValueError(f"'{name}' ist ein eingebauter Name und darf nicht überschrieben werden")
                if _BAMBU.search(name) or _BAMBU.search(getattr(cls, "label", "")) or _BAMBU.search(f.read_text(errors="ignore")[:20000]):
                    raise ValueError("Bambu-Lab-Adapter sind in dieser Cloud nicht erlaubt")
                if not (isinstance(cls, type) and issubclass(cls, Adapter)):
                    raise ValueError(f"'{name}' ist keine Adapter-Klasse")
                LINKS[name] = cls
                LABELS[name] = getattr(cls, "label", name)
                PLUGINS[name] = f.name
                loaded.append(name)
        except Exception as e:  # ein kaputtes Plugin darf den Start nicht verhindern
            log.error("Plugin %s nicht geladen: %s", f.name, e)
    if loaded:
        log.info("Plugins geladen: %s", ", ".join(loaded))
    return loaded


def make(printer: dict) -> Adapter:
    cls = LINKS.get(printer["link"])
    if not cls:
        raise AdapterError(f"Unbekannte Verbindungsart: {printer['link']}")
    return cls(printer)
