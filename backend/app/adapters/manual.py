"""Dateiweg: Drucker ohne Live-Schnittstelle (z. B. Resin-Drucker, Anycubic im Werkszustand)."""
from .base import Adapter, AdapterError, Status


class Manual(Adapter):
    live = False

    async def status(self):
        return Status(state="unknown", controllable=False,
                      message="Keine Live-Anbindung. Datei herunterladen und am Drucker starten.")

    async def _no(self, *a, **k):
        raise AdapterError("Dieser Drucker hat keine Live-Steuerung. Lade die Datei herunter und starte sie am Drucker.")

    start = pause = fortsetzen = abbrechen = temperatur_setzen = datei_hochladen = _no
