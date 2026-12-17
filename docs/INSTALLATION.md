# Installationsanleitung Drucker-Cloud

Diese Anleitung bringt die Drucker-Cloud auf einen eigenen Server im Heimnetz. Alles läuft lokal, es geht nichts ins Internet. Du wirst nirgends nach Benutzername, Passwort oder IP-Adresse gefragt: Das Passwort erzeugt die Cloud beim ersten Start selbst, Adressen trägst du später in der Oberfläche ein.

## 1. Was du brauchst

- Einen Rechner, der dauerhaft läuft: Mini-PC, Heimserver, NAS mit Docker oder Raspberry Pi 4/5 (64 Bit). Linux wird empfohlen (Debian, Ubuntu, Raspberry Pi OS).
- Docker und Docker Compose v2 (Schritt 2).
- Git (Schritt 3).
- Die Drucker im selben Heimnetz. Klipper-Drucker brauchen Moonraker (Creality K1 Max: mit Root-Zugang).

## 2. Docker installieren (falls noch nicht vorhanden)

Prüfen, ob Docker schon da ist:

```bash
docker --version && docker compose version
```
*Zeigt die Versionen von Docker und Docker Compose. Kommen zwei Versionsnummern, geh weiter zu Schritt 3.*

Sonst installieren (Debian, Ubuntu, Raspberry Pi OS):

```bash
curl -fsSL https://get.docker.com | sh
```
*Lädt das offizielle Installationsskript von Docker und führt es aus. Es installiert Docker samt Compose.*

```bash
sudo usermod -aG docker $USER
```
*Erlaubt deinem Benutzer, Docker ohne `sudo` zu benutzen. Danach einmal abmelden und wieder anmelden.*

## 3. Projekt herunterladen

```bash
git clone https://github.com/felixstadlmann09/3D-Drucker-Cloud.git
```
*Kopiert das Projekt von GitHub auf den Server.*

```bash
cd 3D-Drucker-Cloud
```
*Wechselt in den Projektordner.*

Solange der Pull Request noch nicht in `main` übernommen ist, brauchst du zusätzlich diesen Schritt (danach nicht mehr):

```bash
git checkout claude/magical-newton-rhv6wk
```
*Wechselt auf den Zweig mit dem fertigen Code.*

## 4. Installieren

```bash
./install.sh
```
*Das Skript prüft Docker, legt die Einstellungsdatei `.env` und den Datenordner `data/` an, baut das Docker-Image, startet den Dienst im Hintergrund und wartet, bis er antwortet. Am Ende zeigt es dein Passwort.*

Das erste Bauen dauert einige Minuten. Das Passwort steht danach auch in `data/ERSTES_PASSWORT.txt`.

## 5. Anmelden

1. Öffne im Browser `https://<Adresse-des-Servers>:8080`. Die Adresse ist der Name oder die IP des Servers in deinem Heimnetz. **Wichtig: `https://`, nicht `http://`.**
   Beim ersten Mal warnt der Browser vor dem Zertifikat („Verbindung nicht sicher“). Das ist normal: Die Cloud erzeugt ihr Zertifikat selbst, damit alles verschlüsselt läuft. Die Verbindung ist trotzdem verschlüsselt. Klicke auf „Erweitert“ und „Weiter“. Den Fingerabdruck zum Vergleichen und das Zertifikat zum Installieren findest du unter **System, Sicherheit und Verschlüsselung**.
2. Gib als Name `admin` und das Passwort aus Schritt 4 ein.
3. Notiere das Passwort und lösche danach die Datei `data/ERSTES_PASSWORT.txt`.

## 6. Ersten Drucker einrichten

1. Klicke links auf **Drucker hinzufügen**.
2. Vergib einen Namen und wähle die Art (Filament oder Resin).
3. Wähle die Verbindung:
   - **Klipper (Moonraker)** für Creality K1 Max, Voron und andere Klipper-Drucker. Trage die Adresse des Druckers im Heimnetz ein (der Port 7125 wird automatisch ergänzt).
   - **Elegoo Neptune 4**: ebenfalls **Klipper (Moonraker)** wählen.
   - **Elegoo (Netzwerk, SDCP)** für Elegoo Centauri Carbon und andere Drucker mit dem Elegoo-Protokoll SDCP: Adresse des Druckers im Heimnetz eintragen (Port 3030 wird automatisch ergänzt). Gebaut nach der öffentlichen Spezifikation, noch nicht an einem echten Elegoo geprüft. Temperatur, Lüfter und Tempo lassen sich darüber nicht setzen. Die Kamera von SDCP-Druckern ist ein RTSP-Strom, den Browser nicht anzeigen; dafür bei Bedarf eine Kamera-Adresse von Hand eintragen.
   - **Duet (RepRapFirmware)**: Adresse des Duet eintragen, Passwort nur falls am Duet gesetzt. Nicht an echter Hardware geprüft.
   - **Anycubic (alle Modelle)**: Kobra 2 Pro, 3, 3 Max, 3 V2, S1 und S1 Max: Community-Firmware Rinkhals installieren (bringt Moonraker mit), dann **Klipper (Moonraker)**. Marlin-Modelle (Vyper, Mega, i3 Mega, Kobra 1/Neo): OctoPrint auf einem Raspberry Pi anschließen, dann **OctoPrint**. Photon (Resin) und alle anderen: **Anycubic (alle Modelle, Dateiweg)**. Noch an keinem Anycubic getestet.
   - **OctoPrint**: Adresse und API-Schlüssel von OctoPrint eintragen.
   - **PrusaLink**: Adresse und API-Schlüssel eintragen.
   - **Dateiweg** für Resin-Drucker und Drucker ohne Schnittstelle: Dateien hochladen und am Drucker starten.
   - **Simulator** zum Ausprobieren ohne echten Drucker.
4. Kamera-Adresse ist optional. Bei Moonraker wird die Kamera meist automatisch gefunden.

Bambu-Lab-Drucker lassen sich derzeit nicht hinzufügen. Eine Anbindung kommt eventuell später, möglicherweise mit monatlicher Lizenz. Es gibt keinen Termin.

## 7. Aus dem Slicer direkt senden

1. Öffne in der Cloud die Seite **Slicer**. Dort stehen Adresse und API-Schlüssel mit „Kopieren“-Knopf.
2. In OrcaSlicer, PrusaSlicer, SuperSlicer oder Cura: **Physischen Drucker hinzufügen**, Hosttyp **OctoPrint**, Adresse und API-Schlüssel einfügen, **Testen**.
3. Nach dem Slicen auf **Hochladen** klicken. Die Datei erscheint unter **Dateien**. „Hochladen und drucken“ reiht sie nur ein und startet nie von selbst.

Creality Print, Anycubic Slicer Next, Elegoo Slicer und Resin-Slicer (ChituBox, Lychee): Datei speichern und unter **Dateien** hochladen.

## 8. Material und Waage

- Unter **Material** Spulen und Flaschen mit Hersteller, Farbe und Restmenge erfassen und dem Drucker, Trockner oder Lager zuweisen.
- Waage (ESP32 mit HX711): sendet das Gewicht per HTTP an `/v1/scale/reading` mit dem API-Schlüssel im Header `X-Api-Key`. Die Firmware dafür ist noch nicht Teil des Projekts. Das Gewicht kann auch von Hand eingetragen werden.

## 9. Alltag

```bash
docker compose logs -f
```
*Zeigt das Protokoll live. Beenden mit Strg+C.*

```bash
docker compose ps
```
*Zeigt, ob der Dienst läuft und gesund ist.*

```bash
docker compose restart
```
*Startet den Dienst neu.*

```bash
docker compose down
```
*Stoppt und entfernt den Container. Deine Daten in `data/` bleiben.*

### Aktualisieren

```bash
git pull && ./install.sh
```
*Holt die neueste Version und baut sie neu. Daten in `data/` bleiben erhalten.*

### Sichern

```bash
tar czf drucker-cloud-backup-$(date +%F).tar.gz data
```
*Packt Datenbank und alle hochgeladenen Dateien in ein Archiv mit dem heutigen Datum.*

Wiederherstellen: Dienst mit `docker compose down` stoppen, Archiv mit `tar xzf <Datei>` im Projektordner entpacken, mit `docker compose up -d` starten.

### Datenbank: PostgreSQL

Neue Installationen bekommen **PostgreSQL** automatisch: `./install.sh` erzeugt dafür ein zufälliges Passwort und trägt es in `.env` ein. Du gibst nichts ein.

- Die Datenbank läuft im eigenen Container `drucker-cloud-db` und ist **nicht von außen erreichbar** (kein Port am Server). Nur die Cloud spricht mit ihr, **verschlüsselt (TLS)**, mit Passwort (scram-sha-256) und mit Prüfung des Servers-Zertifikats. Unverschlüsselte Verbindungen lehnt die Datenbank ab.
- Die Daten liegen im Docker-Volume `pgdata`. Die täglichen Sicherungen landen wie bisher in `data/backups` als `.json.gz`.
- Unter **System** siehst du Art, Version und die Verschlüsselung der Verbindung.

**Bestehende Installation (SQLite) umstellen:**

```bash
git pull                       # holt die neue Version
./migrate-to-postgres.sh       # stellt auf PostgreSQL um, ohne dass du etwas eingeben musst
```

*Das Skript hält die Cloud an, legt eine Kopie der SQLite-Datei an (`data/vor-umzug-….kopie`), erzeugt das Passwort, startet PostgreSQL, kopiert alle Daten (Konten, Passwörter, Drucker, Verlauf, Schlüssel) hinüber und startet die Cloud neu. Die alte Datei bleibt als `*.migriert` liegen.*

**Aus einer Sicherung zurückspielen (PostgreSQL):**

```bash
docker compose run --rm --no-deps drucker-cloud python -m app.dbtool import /data/backups/DATEINAME.json.gz --replace
```

*Spielt die Sicherung zurück und ersetzt dabei den aktuellen Inhalt. `DATEINAME` ist eine Datei aus `data/backups`. Verschlüsselte Werte lassen sich nur mit dem gleichen `data/secret.key` lesen.*

**Ohne PostgreSQL bleiben (SQLite):** Lass in `.env` die Zeilen `COMPOSE_PROFILES`, `POSTGRES_PASSWORD` und `DATABASE_URL` weg. Für ein paar Drucker im Heimnetz reicht SQLite.

### Verschlüsselung und Schlüssel sichern

- Verbindung: HTTPS (TLS 1.2/1.3). Kommst du über eine andere Adresse oder einen Namen als gewohnt und der Browser meldet einen Namensfehler, trage ihn in `.env` bei `TLS_NAMES=` ein (kommagetrennt) und starte neu: `docker compose up -d`.
- Gespeicherte Geheimnisse (Drucker-Schlüssel, Webhooks, Mail-Passwort) sind mit AES-256-GCM verschlüsselt. Der Schlüssel liegt in `data/secret.key`.
- **Sichere `data/secret.key` getrennt von den Datenbank-Sicherungen** (z. B. in deinem Passwortmanager). Die Sicherungen in `data/backups` enthalten nur Verschlüsseltes. Geht der Schlüssel verloren, musst du Drucker-Schlüssel und Benachrichtigungen neu eintragen, die Konten und Passwörter bleiben.
- Slicer (OrcaSlicer, PrusaSlicer): Sie müssen dem selbst erzeugten Zertifikat vertrauen. Lade es unter System herunter und trage es im Slicer als Zertifikatsdatei ein, oder nutze statt des direkten Sendens den Datei-Upload im Browser.
- Eigenes, vertrauenswürdiges Zertifikat: Setze einen Proxy (Caddy, Traefik, Nginx Proxy Manager) davor, stelle `TLS=off` ein und lasse den Proxy HTTPS machen.
- Die Web-App (Offline-Gerüst) funktioniert nur mit einem vom Gerät als vertrauenswürdig erkannten Zertifikat. „Zum Startbildschirm hinzufügen“ geht immer.

### Weitere Benutzer und Rollen

Unter **System, Benutzer** legst du weitere Konten an: *Admin* (darf alles), *Bediener* (drucken, Material, Serien, aber keine Drucker, Konten oder Systemeinstellungen) und *Nur ansehen*. Ein Ansehen-Konto kann nichts verändern und sieht den API-Schlüssel nicht. Das eigene Passwort ändert jeder unter **System, Mein Konto**.

Bei einem Update bleibt dein bisheriges Passwort erhalten, es gehört dann zum Konto `admin`.

### Benachrichtigungen einrichten

Unter **System, Benachrichtigungen, Kanal hinzufügen** wählst du, wohin die Cloud meldet (Druck fertig, Fehler, Material knapp):

- **Handy-Push (ntfy):** Installiere die App „ntfy“ aufs Handy, abonniere ein langes, geheimes Thema und trage in der Cloud `https://ntfy.sh/dein-thema` ein. Wer das Thema kennt, kann mitlesen, also nimm ein zufälliges.
- **Discord:** In Discord unter Servereinstellungen, Integrationen, Webhooks einen Webhook anlegen und die Adresse eintragen.
- **E-Mail:** Mailserver (SMTP), Absender und Empfänger eintragen.
- **Webhook:** Die Cloud schickt eine JSON-Nachricht an eine Adresse, z. B. für Home Assistant.

Mit **Test senden** prüfst du jeden Kanal. Die Zugangsdaten liegen in der Datenbank auf deinem Server.

### Als App aufs Handy (PWA)

Öffne die Cloud im Browser des Handys und wähle „Zum Startbildschirm hinzufügen“ (iPhone: Teilen, „Zum Home-Bildschirm“). Dann startet sie wie eine App. Das Installieren-Fenster von Chrome erscheint nur bei `https://` oder auf dem Server selbst (`localhost`). Im reinen Heimnetz mit `http://` funktioniert das Hinzufügen über das Browser-Menü trotzdem. Die App zeigt nie veraltete Druckerstände, ohne Verbindung öffnet sie nur das Gerüst.

### Passwort ändern

(Mindestens 10 Zeichen.)

Trage in der Datei `.env` die Zeile `ADMIN_PASSWORD=dein-neues-passwort` ein, dann:

```bash
docker compose up -d
```
*Startet den Dienst mit der neuen Einstellung.*

### Anderer Port

Setze in `.env` zum Beispiel `PORT=9090` und führe `docker compose up -d` aus.

## 10. Von außen erreichen

Die Cloud gehört nur ins Heimnetz. Von unterwegs nur über ein VPN (WireGuard oder Tailscale) auf den Server zugreifen. Stelle weder die Cloud noch die Drucker direkt ins Internet. Moonraker und OctoPrint haben im Werkszustand keine eigene Anmeldung.

## 11. Probleme lösen

| Problem | Lösung |
|---|---|
| Seite lädt nicht | `docker compose ps` prüfen, `docker compose logs` lesen, Port in `.env` und Firewall des Servers prüfen |
| „Permission denied“ bei `data/` | `chmod 777 data` ausführen, dann `docker compose restart` (der Container läuft als Benutzer 10001) |
| Drucker steht auf „Nicht erreichbar“ | Adresse prüfen, vom Server aus im Browser öffnen: `http://<Drucker>:7125/printer/info` (Moonraker). Der Server muss den Drucker im Netz erreichen |
| Kein Kamerabild | Bei „Bearbeiten“ die Adresse des MJPEG-Stroms eintragen |
| Passwort vergessen (Admin) | In `.env` ein neues `ADMIN_PASSWORD=` setzen und `docker compose up -d` |
| Bambu-Drucker wird abgelehnt | Gewollt, Bambu Lab ist derzeit gesperrt |

## 12. Was noch nicht fertig ist

Cloud-Slicer (OrcaSlicer im Container) und die ESP32-Firmware für die Waage fehlen noch. Die 3D-Vorschau gibt es nur für G-Code, nicht für Resin-Dateien. Moonraker ist gegen einen nachgebauten Server getestet, aber noch nicht an einem echten Drucker. OctoPrint und PrusaLink sind ungetestet. Details: `docs/PRUEFBERICHT.md`.
