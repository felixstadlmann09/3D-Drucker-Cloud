<div align="center">

# 🖨️ Drucker-Cloud

**Alle 3D-Drucker im Heimnetz an einem Ort: sehen, steuern, mit Aufträgen versorgen.**
Läuft komplett auf deinem eigenen Server. Nichts geht ins Internet.

[![Tests und Docker-Build](https://github.com/felixstadlmann09/3D-Drucker-Cloud/actions/workflows/ci.yml/badge.svg)](https://github.com/felixstadlmann09/3D-Drucker-Cloud/actions/workflows/ci.yml)
![Lizenz MIT](https://img.shields.io/badge/Lizenz-MIT-blue)
![Docker Compose](https://img.shields.io/badge/Docker-Compose-2496ED)
![Mit KI gemacht](https://img.shields.io/badge/Mit%20KI%20gemacht-Claude-orange)

</div>

![Übersicht](docs/screenshots/uebersicht.png)

## ✨ Was die Drucker-Cloud kann

- **Übersicht und Steuerung:** Status, Fortschritt, Temperaturen, Pause, Fortsetzen, Abbrechen, Geschwindigkeit, Lüfter.
- **3D-Ansicht und Kamera:** Jede Druckerkarte zeigt wahlweise das Objekt in 3D (es wächst Schicht für Schicht, die Düse läuft mit) oder die Kameraansicht mit Druckkopf im Bauraum. Auf der Druckerseite gibt es einen Schichtregler, Drehen per Maus und die echte Live-Kamera, sobald der Drucker eine liefert.
- **Dateien:** G-Code und Resin-Dateien hochladen, Zeit, Gewicht und Material werden aus dem G-Code gelesen. Eine Datei gehört zu dem Drucker, für den sie geslict wurde.
- **Warteschlange:** Aufträge pro Drucker, Reihenfolge ändern, voraussichtliche Startzeit. Ein Druck startet nie von selbst auf einem vollen Druckbett.
- **Produktion (Serien):** Stückzahl festlegen, auf „Start“ drücken, die Cloud verteilt die Teile auf alle Drucker, druckt Fehlschläge nach und pausiert bei zu wenig Material. Mit **Auswurf-Automatik** (Bandroboter, Plattenwechsler) läuft die Serie ohne Eingreifen durch. Ohne sie wartet jeder Drucker, bis das Druckbett geleert wurde.
- **Plugins für weitere Drucker-Systeme:** eigene Adapter als Python-Datei in `data/plugins/` ablegen, siehe [docs/ADAPTER.md](docs/ADAPTER.md).
- **Benachrichtigungen:** Meldung bei Druck fertig, Fehler, Abbruch und knappem Material per Handy-Push (ntfy), Discord, E-Mail oder Webhook.
- **Konten mit Rollen:** Admin, Bediener und „Nur ansehen“, getrennte Passwörter pro Person.
- **Installierbare Web-App (PWA):** wie eine App auf dem Startbildschirm des Handys.
- **Material:** Filament und Resin mit Hersteller, Farbe, Restmenge und Lagerort (Drucker, Trockner, Lager). Prüfung, ob das Material für einen Druck reicht.
- **Waage:** Restmenge per Wägezelle (ESP32), Umrechnung Resin 1,1 g pro ml.
- **Trockner, Ersatzteile, Wartung, Kalibrierung:** Aufgaben nach Druckstunden, Hinweise bei knappem Vorrat.
- **Verlauf:** abgeschlossene und abgebrochene Drucke mit Verbrauch.
- **Direkt aus dem Slicer senden:** OrcaSlicer, PrusaSlicer, SuperSlicer und Cura können über die eingebaute OctoPrint-kompatible Schnittstelle G-Code an die Cloud schicken.
- **Datenbank mit automatischer Sicherung:** PostgreSQL (verschlüsselt, nur intern erreichbar) bei neuen Installationen, SQLite weiterhin möglich. Täglich eine Kopie, die letzten 7 bleiben erhalten. Umstellen mit `./migrate-to-postgres.sh`.
- **Resin-Drucker** sind vollwertig dabei, mit eigenen Wartungsaufgaben und Dateien (.ctb, .goo, .pwmx …).

| Kameraansicht (simuliert) | 3D-Vorschau |
|---|---|
| ![Kameraansicht](docs/screenshots/uebersicht.png) | ![3D-Vorschau](docs/screenshots/uebersicht-3d.png) |

| Druckerseite mit Schichtregler | Dateien mit Vorschaubild |
|---|---|
| ![Druckerseite](docs/screenshots/druckerseite.png) | ![Dateien](docs/screenshots/dateien.png) |

| Material | System |
|---|---|
| ![Material](docs/screenshots/material.png) | ![System](docs/screenshots/system.png) |

> Die Bilder zeigen den Simulator. Die Kameraansicht ist eine **Simulation**, solange keine echte Kamera verbunden ist, und ist als solche beschriftet.

## 🔌 Unterstützte Drucker-Systeme

| System | Anbindung | Stand |
|---|---|---|
| Klipper (Creality K1 Max, Voron, Elegoo Neptune 4 …) | Moonraker | gebaut, gegen nachgebauten Moonraker getestet |
| OctoPrint | REST-API | nach Dokumentation gebaut, ungetestet |
| PrusaLink | PrusaLink-API | nach Dokumentation gebaut, ungetestet |
| Elegoo Centauri Carbon und andere SDCP-Drucker | SDCP (WebSocket, Port 3030) | nach der öffentlichen Spezifikation gebaut, gegen nachgebauten Drucker getestet, **nicht an echtem Elegoo geprüft**. Kein Setzen von Temperatur, Lüfter, Tempo (kennt SDCP nicht). |
| Resin-Drucker, Anycubic, Creality, Elegoo (ohne Schnittstelle) | Dateiweg | fertig |
| **Anycubic, alle Modelle** | je nach Modell: Kobra 2 Pro, 3, 3 Max, 3 V2, S1, S1 Max mit der Community-Firmware [Rinkhals](https://github.com/rinkhals-community/Rinkhals) über Moonraker; Marlin-Modelle (Vyper, Mega, i3 Mega, Kobra 1/Neo) über OctoPrint auf einem Raspberry Pi; Photon (Resin) über den Dateiweg | Wege nach Projektangaben beschrieben, noch an keinem Anycubic getestet. Kobra X wird von Rinkhals nicht unterstützt. |
| Duet / RepRapFirmware (Duet 2 und 3) | HTTP-Schnittstelle (`rr_model`, `rr_gcode`, `rr_upload`) | nach Dokumentation gebaut, gegen nachgebauten Duet getestet, nicht an echter Hardware geprüft |
| Simulator | zum Ausprobieren ohne Drucker | fertig |
| Repetier-Server | als Plugin ([Anleitung](docs/ADAPTER.md)) | noch nicht gebaut, Issue vorhanden |
| **Bambu Lab** | **derzeit gesperrt** | Aktuell nicht möglich. Eine Anbindung kommt eventuell irgendwann später, möglicherweise als Erweiterung mit monatlicher Lizenz. Es gibt keinen Termin und keine Zusage. |

## 🚀 Installation

Voraussetzung: ein Server mit Docker und Docker Compose v2 (Mini-PC, Heimserver, NAS, Raspberry Pi 4/5).

```bash
git clone https://github.com/felixstadlmann09/3D-Drucker-Cloud.git && cd 3D-Drucker-Cloud && ./install.sh
```
*Lädt das Projekt, wechselt in den Ordner und startet die Installation. Das Skript legt `.env` und `data/` an, baut das Image, startet den Dienst und zeigt dein Passwort. Es fragt nach nichts.*

Danach im Browser öffnen: `https://<Adresse-des-Servers>:8080` (der Browser warnt einmal vor dem selbst erzeugten Zertifikat, siehe [Installation](docs/INSTALLATION.md)).

📖 **Ausführliche Anleitung mit allen Schritten:** [docs/INSTALLATION.md](docs/INSTALLATION.md)

Von Hand starten: `docker compose up -d --build` (baut und startet im Hintergrund), Protokoll: `docker compose logs -f`, stoppen: `docker compose down`. Die Daten in `data/` bleiben erhalten.

## 🧱 Aufbau

```
Browser  ←HTTP→  Drucker-Cloud (FastAPI)  ──  SQLite-Datenbank + Dateispeicher (data/)
                       │                       tägliche Sicherung (data/backups)
                       ├── Adapter Moonraker / OctoPrint / PrusaLink / Dateiweg / Simulator
                       ├── OctoPrint-kompatible Upload-Schnittstelle (für Slicer)
                       └── Kamera-Weiterleitung (MJPEG)
```

`backend/app/` Backend und Adapter · `frontend/` Oberfläche (HTML/CSS/JS, kein Build-Schritt) · `demo/` ursprüngliche Demo · `docs/` Anleitung, Auftrag, Prüfbericht.

## 🔒 Sicherheit

- Nur im Heimnetz betreiben, von außen nur per VPN (WireGuard, Tailscale). Drucker nie direkt ins Internet stellen.
- **Verschlüsselt:** HTTPS (TLS 1.2/1.3) ist eingebaut, Passwörter nur als scrypt-Hash, Geheimnisse in der Datenbank mit AES-256-GCM, Sitzungen nur als Hash. Details und Grenzen in [SECURITY.md](SECURITY.md).
- Anmeldung mit Name und Passwort (Konto `admin`, Passwort beim ersten Start erzeugt), Rollen Admin, Bediener und „Nur ansehen“, API-Schlüssel für Slicer und Waage.
- Container ohne Root-Rechte, schreibgeschützt, ohne Sonderrechte.
- Mehr in [SECURITY.md](SECURITY.md).

## 🤖 Mit KI gemacht

Diese Software wurde mit Hilfe von künstlicher Intelligenz (**Claude** von Anthropic) entwickelt, in Zusammenarbeit mit dem Projektinhaber. Sie hat automatische Tests und wurde im Browser geprüft, ist aber **noch nicht an vielen echten Druckern erprobt**. Prüfe wichtige Einstellungen selbst und lasse Drucke nie unbeaufsichtigt, besonders am Anfang. Was getestet ist und was nicht, steht ehrlich in [docs/PRUEFBERICHT.md](docs/PRUEFBERICHT.md).

## 💬 Community auf Discord

Es gibt einen **Discord-Server** zur Drucker-Cloud für Fragen, Hilfe, Ideen und Erfahrungen mit verschiedenen Druckern.

👉 **Einladungslink:** wird hier ergänzt, sobald er feststeht.

## 🗺️ Was noch kommt

Cloud-Slicer (OrcaSlicer im Container), Vorschau für Resin-Dateien, Firmware für die ESP32-Waage, Tests an echten Druckern, optional PostgreSQL für größere Installationen. Den Stand findest du unter [Issues](https://github.com/felixstadlmann09/3D-Drucker-Cloud/issues).

## 🤝 Mitmachen

Siehe [CONTRIBUTING.md](CONTRIBUTING.md). Änderungen stehen im [CHANGELOG](CHANGELOG.md).

## 📄 Lizenz

[MIT](LICENSE)
