# Änderungen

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
