# Drucker-Cloud: Übergabe an Claude Code

Stand: 16.12.2026. Sprache aller Texte, Oberfläche und Antworten: Deutsch.

## 1. Ziel in einem Satz

Eine lokal gehostete Webseite („Drucker-Cloud“), über die man alle 3D-Drucker im Heimnetz sieht, steuert und mit Aufträgen versorgt. Dazu gehören Dateien, Slicer, Filament- und Harzbestand, Trockner, Ersatzteile, Wartung und Kalibrierung. Alles läuft auf dem eigenen Server. Es geht nichts ins Internet.

## 2. Was bisher gebaut wurde (nur Demo, kein Server)

Es gibt eine klickbare Demo als Artifact „Drucker-Cloud Oberfläche“ (Datei `project/Main.dc.html`, Typ „Design“). Sie ist **nur die Oberfläche** mit simulierten Druckern. Es gibt kein Backend, keine echte Verbindung zu einem Drucker und keine Datenbank. Die Demo zeigt, wie die echte Version aussehen und sich verhalten soll.

Die Quelldatei liegt als `Demo_Oberflaeche_Main.dc.html` bei. Sie nutzt das Design-Component-Format (`{{platzhalter}}`, `sc-for`, `sc-if`, `class Component extends DCLogic`). Für die echte Version sollte sie als Vorlage für Aussehen und Abläufe dienen, nicht als Code zum Weiterverwenden.

### Seiten der Demo

| Seite | Was sie kann |
|---|---|
| Übersicht | Karten aller Drucker mit Status, Fortschritt, Vorschaubild, Aufgaben (Wartung fällig, Material knapp), nächste Aufträge |
| Druckerseite | Kamerabild oder 3D-Vorschau (umschaltbar), Fortschritt, Pause und Abbruch, Düse, Druckbett und Geschwindigkeit, Temperaturverlauf, Leiste „Druckt seit / Noch / Fertig voraussichtlich“, eingelegtes Material, Bearbeiten und Löschen |
| Dateien | G-Code- und Resin-Dateien (Knopf „Datei hochladen“) mit Material, Druckzeit, Gewicht; Suche und Filter; Dialog „Drucken“ mit Prüfung, ob das Material reicht |
| Slicer | Cloud-Slicer (siehe Abschnitt 5), Tabelle „Slicer verbinden“, Tabelle „Unterstützte Drucker-Systeme“ |
| Warteschlange | Aufträge pro Drucker, mit Reihenfolge ändern, Entfernen und voraussichtlicher Startzeit |
| Material | Filamentspulen und Resin-Flaschen mit Material oder Resin-Typ, Hersteller, Farbe, Restmenge (g oder ml), Lagerort und Farbvorschau (Spule oder Flasche und gedrucktes Teil). Dazu Waage, Trockner und Ersatzteile. Über „Material hinzufügen“ wählt man Filament oder Resin. |
| Wartung | Aufgaben nach Druckstunden, getrennt nach Wartung und Kalibrierung |
| Verlauf | Abgeschlossene und abgebrochene Drucke |

### Wichtige Regeln, die in der Demo schon gelten

- Eine G-Code-Datei gehört zu dem Drucker, für den sie geslict wurde. Im Dialog „Drucken“ ist der andere Drucker gesperrt.
- Material kann „Im Drucker“, „Im Trockner“ oder „Im Lager“ liegen. Ein Drucker, der gerade druckt, lässt keinen Materialwechsel zu.
- **Resin-Drucker** sind vollwertig eingebaut. In der Demo ist als Beispiel der Elegoo Saturn 4 Ultra schon angelegt. Weitere lassen sich über „Drucker hinzufügen“ mit der Art „Resin“ ergänzen. Sie haben statt Düse und Druckbett nur eine Resin-Temperatur, eigene Wartungsaufgaben (FEP-Folie, Resinwanne, Belichtungszeit, Bauplatte nivellieren), eigene Dateien (.ctb) und brauchen einen Resin-Slicer, nicht den Cloud-Slicer.
- **Material mit Hersteller:** Jede Spule und jede Flasche hat ein Feld „Hersteller“ (zum Beispiel Elegoo, Siraya Tech, eSun, Prusament). So sieht man in der Liste sofort, welches Filament oder Resin man zu Hause hat. Das Feld „Material oder Resin-Typ“ ist Freitext (PLA, PETG, Standard-Resin, ABS-ähnlich, wasserwaschbar …).
- Resin-Menge: Waage liefert Gramm, Umrechnung in ml mit 1,1 g pro ml.
- Kalibrierung wird nach einer einstellbaren Zahl Druckstunden fällig.
- **Bambu Lab ist bewusst gesperrt.** Beim Hinzufügen kommt die Meldung „Bambu-Lab-Drucker werden in dieser Cloud nicht unterstützt.“ Die Demo erkennt es am Namen oder an der Adresse. In der echten Version muss es zusätzlich an der Verbindungsart und der Antwort des Druckers erkannt werden.
- Nicht wieder einbauen: den Hinweis „Nur im Heimnetz erreichbar“ in der Kopfzeile. Der Nutzer hat ihn bewusst entfernt.
- Kopfzeile oben rechts: nur Datum und Uhrzeit mit Sekunden. Kein Zeitraffer, keine Druckeranzahl, kein „Demo“-Schild.

### Aussehen (Design-Regeln)

- Helles, nüchternes Unternehmens-Design (ähnlich IBM Carbon), keine verspielten Elemente.
- Dunkle Kopfzeile `#161A1F`, weiße Seitenleiste, Inhaltsfläche `#EEF1F4`, weiße Flächen mit 1-px-Rand `#D5DAE0`, Ecken 2 px.
- Akzentfarbe Blau `#0B5FD6`. Status: grün `#1E8E4E`, gelb `#D08700`, rot `#C93C37`.
- Schrift IBM Plex Sans. Kamera- und 3D-Flächen bleiben dunkel (`#0C0F11`).
- Bedienelemente mindestens 40 px hoch (44 px auf Touch-Geräten). Keine horizontale Scroll-Leiste bei 390 px Breite.

## 3. Ziel-Architektur der echten Version

```
Browser (Vue/React/Svelte)  <--HTTPS/WebSocket-->  Backend (Python FastAPI oder Node)
                                                     |-- Datenbank (SQLite oder PostgreSQL)
                                                     |-- Dateispeicher (G-Code, STL, .ctb)
                                                     |-- Drucker-Adapter (ein Modul pro System)
                                                     |-- Slicer-Dienst (OrcaSlicer ohne Fenster, Docker)
                                                     |-- Kamera-Weiterleitung (MJPEG/WebRTC)
                                                     |-- Waage (ESP32, meldet per MQTT oder HTTP)
```

Alles in Docker Compose auf dem eigenen Server. Zugriff von außen nur über ein VPN (WireGuard oder Tailscale). Die Drucker nie direkt ins Internet stellen.

### Drucker-Adapter (je ein Modul mit gleicher Schnittstelle)

Gemeinsame Schnittstelle: `status()`, `start(datei)`, `pause()`, `fortsetzen()`, `abbrechen()`, `temperatur_setzen()`, `datei_hochladen()`, `kamera_url()`.

| System | Anbindung | Hinweis |
|---|---|---|
| Klipper | Moonraker (HTTP-API Port 7125 plus WebSocket) | Gilt für Creality K1 Max (mit Root-Zugang), Voron, Elegoo-Klipper-Modelle. Auf dem K1 Max liegen Fluidd (Port 4408) und Mainsail (4409). |
| OctoPrint | OctoPrint-REST-API mit API-Schlüssel | Optional später ein kleines OctoPrint-Plugin, das den Drucker selbst bei der Cloud anmeldet. |
| PrusaLink | PrusaLink-API | |
| Anycubic Kobra S1 | LAN-Modus am Drucker, dazu eine Brücke (`kobra-connect` als Moonraker-Brücke oder `Rinkhals`) | Im LAN-Modus sind Anycubic-Cloud und App aus. Muss vor dem Bau geprüft werden. |
| Creality (andere) | je nach Modell Moonraker oder Dateiweg | |
| Elegoo | je nach Modell Moonraker, Resin über Dateiweg (.ctb) | Der Saturn 4 Ultra in der Demo ist ein Resin-Drucker. Die echte Anbindung von Resin-Druckern muss vor dem Bau geprüft werden. |
| **Bambu Lab** | **gesperrt, nie anbinden** | |

Vorschlag für die Reihenfolge: zuerst Moonraker (K1 Max), dann OctoPrint, dann die Kobra S1.

## 4. Datenmodell (Vorschlag, aus dem Demo-Zustand abgeleitet)

- **Drucker**: id, Name, Kurzname, Art (Filament oder Resin), Verbindungsart, Adresse im Heimnetz, Kamera-Adresse, Druckstunden gesamt.
- **Datei**: id, Name, Drucker (an den sie gebunden ist), Material, Farbe, Druckzeit in Sekunden, Schichtenzahl, Gewicht in g, Vorschaubild.
- **Auftrag (Warteschlange)**: id, Datei, Drucker, Position.
- **Verlauf**: Datei, Drucker, Start, Ende, Ergebnis (fertig oder abgebrochen), Verbrauch.
- **Material**: id, Art (Filament oder Resin), Material oder Resin-Typ, Hersteller, Farbname, Farbe, Gesamtmenge, Restmenge (g bei Filament, ml bei Resin), Leergewicht der Spule (Tara), Ort (Drucker-id, Trockner-id oder Lager mit Fach), letzte Wägung.
- **Trockner**: id, Name, Temperatur, Inhalt.
- **Ersatzteil**: Name, Anzahl, Mindestbestand, Drucker.
- **Wartungsaufgabe**: Name, Drucker, Intervall in Druckstunden, letzter Stand, Art (Wartung oder Kalibrierung).

## 5. Slicer

Ehrlicher Stand: Ein Slicer-Plugin direkt in Creality Print oder Anycubic Slicer Next ist nicht möglich. Beide haben keine Plugin-Schnittstelle dafür. Beide bauen auf OrcaSlicer auf. Darum drei Wege:

1. **Cloud-Slicer im Browser.** Auf dem Server läuft OrcaSlicer ohne Fenster in Docker. Das Backend ruft ihn mit STL und Profil auf und bekommt G-Code zurück. Die Kommandozeilen-Schalter von OrcaSlicer sind nur teilweise dokumentiert und müssen beim Bau geprüft werden. Fertige Docker-Wrapper dafür existieren (zum Beispiel `orca-slicer-api`). Resin-Drucker brauchen eine andere Slicer-Engine.
2. **Direkt senden aus OrcaSlicer, PrusaSlicer, SuperSlicer und Cura.** Diese Programme laden G-Code zu einem Server hoch, der die OctoPrint-Schnittstelle anbietet. Die Cloud muss diese Schnittstelle selbst nachbauen, mindestens:
   - `GET /api/version` (liefert Server- und API-Version)
   - `POST /api/files/local` (Datei hochladen als Multipart-Formular mit dem Feld `file`, Kopfzeile `X-Api-Key`)
   - Optional `GET /api/printer` und `GET /api/job`
   Moonraker macht das mit dem Abschnitt `[octoprint_compat]` in `moonraker.conf` bereits vor. Der API-Schlüssel wird dort nicht geprüft, in der Cloud sollte er geprüft werden.
3. **Resin-Slicer (ChituBox, Lychee Slicer, Anycubic Photon Workshop).** Resin-Drucker brauchen eine andere Slicer-Engine als Filament-Drucker. Der Cloud-Slicer ist nur für Filament. Die Resin-Datei (je nach Drucker zum Beispiel `.ctb`, `.goo`, `.pwmx`) wird im Resin-Slicer erzeugt und unter „Dateien“ hochgeladen. Die Demo nimmt diese Endungen an und ordnet die Datei dem ersten Resin-Drucker zu. Zeit und Menge sind dabei nur Platzhalter, die echte Version muss sie aus der Datei lesen. Direktes Senden gibt es bei Resin-Slicern meist nur an den eigenen Drucker.
4. **Creality Print, Anycubic Slicer Next, Elegoo Slicer.** G-Code speichern und unter „Dateien“ hochladen. Direktes Senden gibt es bei ihnen nur an die eigenen Drucker im LAN.

### Abschätzung in der Demo (nur Demo, in der echten Version durch Orca ersetzen)

- Muster-Modelle: `Schichten = Basis × 0,2 / Schichthöhe`. `Filament = Basis × Füllfaktor × (1 + 0,12 bei Stützen)`. `Zeit = Basiszeit × (0,2 / Schichthöhe)^0,85 × (0,85 + 0,15 × Füllverhältnis) × (1 + 0,1 bei Stützen)`.
- Füllfaktor: `0,35 + 0,0065 × Füllung in %`.
- Eigene STL-Datei: Volumen und Maße werden wirklich aus der Datei gelesen (binär und ASCII). Filament in g = `Volumen in cm³ × Dichte × (0,28 + 0,0072 × Füllung %) × (1 + 0,1 bei Stützen)`. Dichten: PLA 1,24, PETG 1,27, ABS 1,04, sonst 1,2.
- Bauraum-Prüfung: K1 Max 300 × 300 × 300 mm, Kobra S1 250 × 250 × 250 mm, sonst 220 × 220 × 250 mm.

## 6. Waage

ESP32 mit HX711 und Wägezelle. Pro Spule wird die Leerspule (Tara) gespeichert. Restmenge = Messwert minus Tara. Bei Harz Gramm durch 1,1 gleich Milliliter. Der ESP32 meldet an die Cloud per MQTT oder HTTP. Die Demo simuliert nur eine Wägung von etwa 3 Sekunden.

## 7. Vorgehen in Etappen

1. Backend-Grundgerüst, Datenbank, Anmeldung, Docker Compose.
2. Adapter Moonraker (K1 Max): Status, Start, Pause, Abbruch, Temperaturen, Kamera.
3. Dateien und Warteschlange, Zuordnung Datei zu Drucker.
4. Oberfläche nach der Demo aufbauen.
5. Material, Trockner, Ersatzteile, Wartung.
6. OctoPrint-kompatible Upload-Schnittstelle, damit OrcaSlicer & Co. direkt senden können.
7. Cloud-Slicer mit OrcaSlicer im Container.
8. Adapter OctoPrint, PrusaLink, Kobra S1.
9. Waage (ESP32).

## 8. Nützliche Befehle (mit Erklärung, Adressen sind Platzhalter)

```bash
# Prüft, ob Moonraker auf dem Drucker antwortet und liefert Druckerinfos
# (curl ruft eine Webadresse auf; <DRUCKER> ist die Adresse im Heimnetz)
curl http://<DRUCKER>:7125/printer/info

# Fragt Temperaturen und Druckstatus ab
curl "http://<DRUCKER>:7125/printer/objects/query?extruder&heater_bed&print_stats"

# Prüft die OctoPrint-kompatible Schnittstelle der Cloud (Demo-Adresse)
curl -H "X-Api-Key: test" http://drucker-cloud.local/api/version

# Lädt eine G-Code-Datei hoch, so wie OrcaSlicer es tut
# (-F sendet ein Formularfeld, @ liest die Datei von der Platte)
curl -H "X-Api-Key: test" -F "file=@Testteil.gcode" http://drucker-cloud.local/api/files/local

# Startet alle Dienste aus der docker-compose.yml im Hintergrund
docker compose up -d
```

## 9. Offene Punkte

- Welche Datenbank (SQLite reicht für einen Haushalt).
- Anmeldung: eine Person oder mehrere, mit welchem Verfahren.
- Kobra S1: LAN-Modus plus Brücke zuerst am echten Drucker testen.
- Kamera: MJPEG ist am einfachsten, WebRTC ist flüssiger.
- Prüfen, ob der OrcaSlicer-Container alle benötigten Profile (K1 Max, Kobra S1) sauber lädt.
