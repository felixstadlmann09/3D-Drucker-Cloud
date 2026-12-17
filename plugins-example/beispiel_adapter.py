"""Beispiel-Plugin für die Drucker-Cloud: ein Adapter, der so tut, als wäre er ein Drucker.
Kopiere die Datei nach  data/plugins/  (neben die Datenbank) und starte die Cloud neu.
ACHTUNG: Ein Plugin ist Python-Code mit vollem Zugriff. Nur Code ablegen, den du selbst geprüft hast.
Anleitung: docs/ADAPTER.md"""
from app.adapters.base import Adapter, AdapterError, Status


class Beispiel(Adapter):
    label = "Beispiel-Drucker (Plugin)"   # so steht es in der Auswahl "Verbindung"

    async def status(self) -> Status:
        # Hier würdest du den echten Drucker über self.p["addr"] abfragen (httpx ist installiert).
        return Status(state="idle", message="Beispiel-Plugin bereit")

    async def start(self, filename: str, path: str) -> None:
        raise AdapterError("Das Beispiel druckt nicht wirklich.")


ADAPTERS = {"Beispiel": Beispiel}
