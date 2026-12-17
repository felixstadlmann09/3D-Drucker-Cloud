# Änderungen

## 0.8.0 (17.12.2026)
- **Anycubic, alle Modelle:** Anleitung und Auswahl für alle Familien (Kobra mit Rinkhals über Moonraker, Marlin-Modelle über OctoPrint, Photon über den Dateiweg). Noch an keinem Anycubic getestet.
- **Duet / RepRapFirmware:** neuer Adapter (Status, Start mit Upload, Pause, Fortsetzen, Abbrechen, Temperatur, Tempo, Lüfter), gegen nachgebauten Duet getestet.
- Bambu Lab: Text auf „derzeit gesperrt, eventuell später, möglicherweise mit monatlicher Lizenz“ geändert. Die Sperre im Programm bleibt.
- Ideenliste für weitere Drucker in der README.

## 0.7.0 (17.12.2026)
- **Elegoo-Unterstützung:** neue Verbindungsart „Elegoo (Netzwerk, SDCP)“ für Drucker mit dem Elegoo-Protokoll SDCP (z. B. Centauri Carbon): Status, Start mit Datei-Upload, Pause, Fortsetzen, Abbrechen. Gebaut nach der öffentlichen SDCP-Spezifikation V3.0.0 und gegen einen nachgebauten Drucker getestet, noch nicht an einem echten Elegoo. Temperatur, Lüfter und Tempo setzen gibt es in SDCP nicht.
- Elegoo Neptune 4 (Klipper) läuft schon über „Klipper (Moonraker)“.
- Die Bambu-Prüfung gilt auch für SDCP.
- Die kurz eingebaute Lego-Unterstützung (Missverständnis) ist wieder entfernt.

## 0.6.0 (17.12.2026)
- **PostgreSQL** als Datenbank. Neue Installationen bekommen es automatisch (zufälliges Passwort, nichts einzugeben). Bestehende Installationen stellt `./migrate-to-postgres.sh` um, alle Daten bleiben erhalten.
- Verbindung zur Datenbank **verschlüsselt** (TLS 1.2+, `verify-full`) und nur intern im Docker-Netz erreichbar, Anmeldung mit scram-sha-256.
- SQLite funktioniert unverändert weiter. Die Tests laufen in der CI gegen beide Datenbanken.
- Sicherungen mit PostgreSQL als `.json.gz`, Rückspielen mit `python -m app.dbtool import`.
- Systemseite zeigt Art, Version und Verschlüsselung der Datenbankverbindung.

## 0.5.1 (17.12.2026)
- **Zahnrad unten in der Seitenleiste** mit dem angemeldeten Namen und der Rolle. „System“ steht nicht mehr im Hauptmenü.
- **System (Benutzer, Sicherungen, Benachrichtigungen, Sicherheit) nur noch für Admins**, auch auf dem Server abgesichert. Alle anderen sehen unter dem Zahnrad nur „Mein Konto“ (Passwort ändern).

## 0.5.0 (17.12.2026)
- **HTTPS eingebaut** (TLS 1.2/1.3, selbst erzeugtes ECDSA-Zertifikat, Standard an, `TLS=off` für eigenen Proxy). Sitzungs-Cookie nur über HTTPS. Zertifikat und Fingerabdruck auf der Seite „System“.
- **Geheimnisse verschlüsselt gespeichert** (AES-256-GCM): Drucker-Schlüssel, Webhooks, Mail-Passwort, API-Schlüssel. Hauptschlüssel in `data/secret.key` oder `SECRET_KEY`. Altbestand wird beim Start automatisch verschlüsselt.
- **Stärkere Passwort-Hashes** (scrypt N=32768), alte Hashes werden beim nächsten Anmelden erneuert. Mindestlänge 10. Bremse pro Konto zusätzlich zur Bremse pro Adresse.
- Sitzungs-Tokens nur noch als Hash gespeichert (bestehende Sitzungen enden, einmal neu anmelden).
- Sicherheits-Kopfzeilen (CSP, X-Frame-Options, nosniff …) und Herkunftsprüfung gegen Angriffe aus fremden Webseiten.
- Datenordner und Sicherungen nur für den Dienst lesbar. Das Startpasswort wird nach der ersten Passwortänderung des Admins gelöscht.
- **Hinweis zum Update:** Die Adresse ist jetzt `https://…:8080`.

## 0.4.0 (17.12.2026)
- **Benachrichtigungen** bei Druck fertig, Fehler/Abbruch, Serie fertig oder pausiert und knappem Material: Discord, Handy-Push (ntfy), E-Mail, Webhook. Testknopf pro Kanal, Zugangsdaten werden nie zurückgegeben.
- **Konten mit Rollen** (Admin, Bediener, Nur ansehen). Das bisherige gemeinsame Passwort wird zum Konto `admin`. Admin-Schutz: letzter Admin und eigenes Konto nicht löschbar, Passwortwechsel meldet andere Geräte ab.
- **Installierbare Web-App** (Manifest, Service Worker, Symbole).
- Anmeldung nach Name und Passwort, Bremse bei zu vielen Fehlversuchen bleibt.

## 0.3.0 (17.12.2026)
- **Produktion:** Serien mit Stückzahl anlegen (eine oder mehrere Dateien), per Klick starten. Die Cloud verteilt die Stück ausgewogen auf alle Drucker der Art, druckt Fehlschläge nach und pausiert bei zu wenig Material.
- **Auswurf-Automatik** pro Drucker (Bandroboter, Plattenwechsler): Nur dort startet das nächste Stück ohne Bestätigung. Alle anderen warten auf „Druckbett ist leer“.
- **Plugins für Drucker-Adapter** (`data/plugins/`), Anleitung in `docs/ADAPTER.md`, Beispiel in `plugins-example/`. Bambu Lab bleibt gesperrt.
- Verbindungsarten im Druckerformular kommen jetzt vom Server (`GET /v1/links`).
- Alte Datenbanken werden beim Start automatisch um neue Spalten ergänzt.

## 0.2.0 (17.12.2026)
- 3D-Vorschau aus dem G-Code: Das Objekt wächst mit dem Druck, die Düse läuft mit. Schichtregler, Drehen per Maus.
- Kameraansicht mit Bauraum und Druckkopf (als Simulation gekennzeichnet); echte Kamera, sobald verbunden.
- Vorschau auf jeder Druckerkarte und als Vorschaubild in der Dateiliste.

## 0.1.0 (16.12.2026)
- Erste Version: Übersicht, Druckerseite, Dateien, Warteschlange, Material, Trockner, Ersatzteile, Wartung, Verlauf.
- Adapter für Moonraker (Klipper), OctoPrint, PrusaLink, Dateiweg und Simulator. Bambu Lab ist gesperrt.
- OctoPrint-kompatible Upload-Schnittstelle für OrcaSlicer, PrusaSlicer, SuperSlicer und Cura.
- Anmeldung per Passwort, API-Schlüssel für Slicer und Waage.
- Tägliche automatische Sicherung der Datenbank, Seite „System“.
- Docker Compose, Installationsskript, Tests, GitHub-Action.
