# Eigene Drucker-Anbindung als Plugin

Die Drucker-Cloud spricht mit Druckern über **Adapter**. Eingebaut sind Klipper (Moonraker), OctoPrint, PrusaLink, der Dateiweg und der Simulator.
Wer ein anderes System anbinden will (z. B. Repetier-Server, Duet/RepRapFirmware), schreibt einen Adapter als **Plugin**, ohne die Cloud selbst zu ändern.

> **Sicherheit:** Ein Plugin ist Python-Code und läuft mit vollem Zugriff in der Cloud. Lege nur Plugins ab, die du selbst geschrieben oder geprüft hast.
> **Bambu Lab:** Adapter für Bambu-Lab-Drucker werden beim Laden abgelehnt. Das ist gewollt.

## Installieren

1. Ordner `data/plugins/` neben der Datenbank anlegen (im Docker-Setup liegt `data/` neben der `docker-compose.yml`).
2. Die Plugin-Datei (z. B. `beispiel_adapter.py`) dort hineinkopieren. Ein fertiges Muster liegt in `plugins-example/`.
3. Cloud neu starten.

```bash
mkdir -p data/plugins                                  # legt den Plugin-Ordner an
cp plugins-example/beispiel_adapter.py data/plugins/   # kopiert das Beispiel hinein
docker compose restart                                 # startet die Cloud neu, damit sie das Plugin lädt
docker compose logs | grep -i plugin                   # zeigt, ob das Plugin geladen wurde oder warum nicht
```

Danach erscheint die neue Verbindungsart beim Hinzufügen eines Druckers in der Auswahl „Verbindung“ (mit dem Zusatz „Plugin“).

## Aufbau

Eine Plugin-Datei definiert eine Klasse, die von `Adapter` erbt, und trägt sie in `ADAPTERS` ein:

```python
from app.adapters.base import Adapter, AdapterError, Status

class MeinSystem(Adapter):
    label = "Mein System"            # Text in der Auswahl

    async def status(self) -> Status:
        # self.p ist die Druckerzeile: self.p["addr"], self.p["api_key"], self.p["name"] ...
        return Status(state="idle", nozzle=24.0, bed=23.0)

    async def start(self, filename: str, path: str) -> None: ...
    async def pause(self) -> None: ...
    async def fortsetzen(self) -> None: ...
    async def abbrechen(self) -> None: ...
    async def datei_hochladen(self, filename: str, path: str) -> None: ...

ADAPTERS = {"MeinSystem": MeinSystem}
```

Pflicht ist `status()`. Alles andere ist optional und meldet ohne Umsetzung „Nicht unterstützt“.
Mögliche Zustände in `Status.state`: `idle`, `printing`, `heating`, `paused`, `done`, `cancelled`, `error`, `offline`, `unknown`.
Bei Fehlern `AdapterError("Text für Menschen")` auslösen. Für Netzwerkzugriffe ist `httpx` bereits installiert.

## Regeln

- Eingebaute Namen (`Moonraker`, `OctoPrint`, `PrusaLink`, `SDCP`, `Duet`, `Datei`, `Simulator`, `Anycubic`, `Creality`, `Elegoo`) lassen sich nicht überschreiben.
- Ein kaputtes Plugin verhindert den Start nicht: Es wird übersprungen und der Grund steht im Log.
- Die Bambu-Sperre gilt weiter, auch für Plugins.

## Noch nicht gebaut

Repetier-Server und Duet/RepRapFirmware gibt es noch nicht als fertigen Adapter. Ich kann deren Schnittstellen hier nicht gegen echte Geräte prüfen und rate sie nicht. Die Aufgaben stehen als Issues bereit, ein Adapter ist mit dem Plugin-System schnell geschrieben.
