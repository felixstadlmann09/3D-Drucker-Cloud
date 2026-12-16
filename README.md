# Drucker-Cloud

Eine lokal gehostete Webseite, über die man alle 3D-Drucker im Heimnetz sieht, steuert und mit Aufträgen versorgt:
Dateien, Warteschlange, Filament- und Harzbestand, Trockner, Ersatzteile, Wartung, Kalibrierung und Verlauf.
Alles läuft auf dem eigenen Server, es geht nichts ins Internet. Bambu-Lab-Drucker sind bewusst gesperrt.

## Installation (ein Befehl)

Voraussetzung: ein Linux-Server (oder Mini-PC, Raspberry Pi 4/5) mit Docker und Docker Compose v2.

```bash
git clone https://github.com/felixstadlmann09/3D-Drucker-Cloud.git
```
*Lädt das Projekt vom GitHub-Konto auf den Server.*

```bash
cd 3D-Drucker-Cloud && ./install.sh
```
*Wechselt in den Projektordner und startet das Installationsskript. Es legt `.env` und den Ordner `data/` an, baut das Docker-Image, startet den Dienst im Hintergrund und zeigt dir am Ende das Passwort. Es fragt nach nichts.*

Eine ausführliche Schritt-für-Schritt-Anleitung steht in [docs/INSTALLATION.md](docs/INSTALLATION.md).

Danach im Browser öffnen: `http://<Adresse-des-Servers>:8080` und mit dem angezeigten Passwort anmelden.

Das Skript kannst du jederzeit erneut ausführen, um zu aktualisieren (`git pull` vorher). Deine Daten in `data/` bleiben erhalten.

### Ohne das Skript, von Hand

```bash
docker compose up -d --build
```
*Baut das Image (`--build`) und startet alle Dienste aus `docker-compose.yml` im Hintergrund (`-d`).*

```bash
docker compose logs -f
```
*Zeigt das Protokoll live. Beim ersten Start steht dort das erzeugte Passwort (auch in `data/ERSTES_PASSWORT.txt`).*

```bash
docker compose down
```
*Stoppt und entfernt den Container. Die Daten in `data/` bleiben.*

### Passwort ändern

Trage in `.env` die Zeile `ADMIN_PASSWORD=dein-neues-passwort` ein und starte mit `docker compose up -d` neu.

## Erste Schritte

1. **Drucker hinzufügen** (Seitenleiste). Zum Ausprobieren ohne echten Drucker: Verbindung *Simulator*.
2. Klipper-Drucker (z. B. Creality K1 Max mit Root-Zugang): Verbindung *Klipper (Moonraker)*, Adresse des Druckers im Heimnetz.
3. **Dateien** hochladen, oder aus OrcaSlicer/PrusaSlicer/Cura direkt senden (Seite *Slicer* zeigt Adresse und API-Schlüssel).
4. **Material** erfassen, in Drucker oder Trockner legen, mit der Waage wiegen.

## Was funktioniert, was nicht (Stand jetzt)

| Bereich | Stand |
|---|---|
| Übersicht, Druckerseite, Dateien, Warteschlange, Material, Trockner, Ersatzteile, Wartung, Verlauf | fertig, getestet |
| Anmeldung (ein Passwort), API-Schlüssel für Slicer und Waage | fertig |
| Moonraker (Klipper) | fertig, gegen einen nachgebauten Moonraker getestet, **noch nicht an einem echten Drucker** |
| OctoPrint | nach API-Dokumentation gebaut, nicht an echtem Server getestet |
| PrusaLink | nach Dokumentation gebaut, nicht getestet |
| Direkt senden aus OrcaSlicer, PrusaSlicer, SuperSlicer, Cura (OctoPrint-Schnittstelle) | fertig, mit Testanfragen geprüft; die Programme selbst nicht |
| Resin-Drucker | Dateiweg (.ctb, .goo, .pwmx …). Zeit und Menge lassen sich aus Resin-Dateien nicht lesen und bleiben „unbekannt“ |
| Anycubic Kobra S1 | nur über eine Moonraker-Brücke (kobra-connect, Rinkhals), vorher am echten Drucker prüfen |
| Kamera | MJPEG-Strom wird durchgereicht (Moonraker erkennt die Kamera selbst) |
| Waage (ESP32) | Schnittstelle fertig (`POST /v1/scale/reading`), Firmware für den ESP32 fehlt noch |
| Cloud-Slicer (OrcaSlicer im Container) | **noch nicht gebaut** (Etappe 7) |
| 3D-Vorschau der Modelle | **noch nicht gebaut**; die Druckerseite zeigt die Kamera |
| Bambu Lab | gesperrt (Name, Adresse, Port, Verbindungsart, Antwort des Druckers) |

Ein gestarteter Druck läuft **nie automatisch** weiter: Die nächste Datei startet erst, wenn jemand „Druckbett ist leer“ bestätigt und den Start auslöst.

## Sicherheit

- Nur im Heimnetz betreiben. Von außen nur über ein VPN (WireGuard oder Tailscale). Die Drucker nie direkt ins Internet stellen.
- Moonraker und OctoPrint-Drucker haben im Werkszustand keine eigene Anmeldung. Die Cloud schützt nur sich selbst.
- Der Container läuft ohne Root-Rechte, mit schreibgeschütztem Dateisystem und ohne Sonderrechte.
- Die Schnittstelle läuft über HTTP. Willst du HTTPS im Heimnetz, setze einen Reverse-Proxy (Caddy, Traefik) davor und setze `COOKIE_SECURE=on`.

## Entwicklung

```bash
python -m venv .venv && . .venv/bin/activate && pip install -r backend/requirements-dev.txt
```
*Legt eine Python-Umgebung an und installiert die Pakete samt Test-Werkzeug.*

```bash
cd backend && python -m pytest -q
```
*Führt alle Tests aus.*

```bash
cd backend && DATA_DIR=../data FRONTEND_DIR=../frontend uvicorn app.main:app --reload --port 8080
```
*Startet den Server ohne Docker zum Entwickeln; `--reload` lädt bei Änderungen neu.*

Aufbau: `backend/app/` (FastAPI, SQLite, ein Adapter pro Drucker-System unter `adapters/`), `frontend/` (reines HTML/CSS/JS, kein Build-Schritt), `demo/` (ursprüngliche Demo), `docs/` (Auftrag, Prüfbericht).
