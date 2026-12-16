# Prüfbericht

Geprüft wurden `Drucker-Cloud_Auftrag_fuer_Claude_Code.md` und `Demo_Oberflaeche_Main.dc.html` (Stand 16.12.2026), danach der neu gebaute Code.

## A. Funde in Auftrag und Demo

| # | Fund | Folge in der echten Version |
|---|---|---|
| 1 | Die Demo lädt `support.js` und die Schrift von `fonts.googleapis.com`. Das widerspricht „es geht nichts ins Internet“. | Keine externen Dateien. Schrift: IBM Plex Sans, wenn installiert, sonst Systemschrift. |
| 2 | Die Bambu-Erkennung der Demo (`\b(x1c?\|x1e\|p1p\|…)\b`) trifft auch Fremdgeräte mit „X1“ im Namen und prüft nur Name und Adresse. | Nur eindeutige Begriffe und Modellnamen; zusätzlich Verbindungsart, Bambu-Ports (8883, 990, 322) und die Antwort des Druckers (Moonraker/OctoPrint-Selbstauskunft). |
| 3 | Resin-Dateien: Die Demo ordnet sie immer dem ersten Resin-Drucker zu und erfindet Zeit (120 Min.) und Menge. | Zuordnung nur bei genau einem Resin-Drucker, sonst manuell. Zeit und Menge bleiben „unbekannt“, statt falsche Zahlen zu zeigen. |
| 4 | Kopfzeile der Demo zeigt eine simulierte Uhr, die mit „Zeitraffer“ läuft. | Echte Uhrzeit mit Sekunden. |
| 5 | Die Demo füllt Drucker-Zuordnung bei eigenen G-Code-Dateien nur für „k1“ und „kobra s1“ fest verdrahtet. | Zuordnung über den Druckernamen aus `printer_model` im G-Code, für beliebige Drucker. |
| 6 | Auftrag empfiehlt selbst, den API-Schlüssel der OctoPrint-Schnittstelle zu prüfen (Moonraker prüft ihn nicht). | Umgesetzt: Schlüssel wird geprüft (`X-Api-Key`), sonst 401. |
| 7 | Auftrag lässt die Anmeldung als offenen Punkt; Moonraker und OctoPrint haben im Werkszustand keine eigene Anmeldung. | Cloud-Anmeldung per Passwort, Login-Bremse (8 Fehlversuche je 5 Minuten), Passwort wird beim ersten Start erzeugt. |
| 8 | Auftrag: Anycubic Kobra S1 über LAN-Modus plus Brücke und Resin-Anbindung sind ungeprüft. | Nicht als „fertig“ eingebaut. Kobra S1 nur über Moonraker-Brücke, Resin über Dateiweg. Beides steht in der README als ungetestet. |
| 9 | Auftrag: Ports von Fluidd (4408) und Mainsail (4409) auf dem K1 Max sind als Fakt genannt, aber nicht belegt. | Werden nirgends gebraucht. Die Cloud nutzt nur Moonraker (7125). |

## B. Beim Bauen und Testen beachtet oder behoben

1. Wartungszähler und Druckstunden laufen nur während des Druckens, nicht beim Aufheizen oder bei Pause (Anforderung, so gebaut).
2. Ein Druck landet nur **einmal** im Verlauf, auch wenn der Drucker „fertig“ dauerhaft meldet (Moonraker bleibt bei `complete`). Getestet.
3. Direkt nach dem Hinzufügen eines Druckers hatte das System noch keinen Status, der Start scheiterte kurz. Jetzt wird sofort abgefragt.
4. Beim Warteschlangen-Abruf überschrieb `f.*` die Spalte `q.id`. Behoben.
5. Die Seitenleiste reagierte nicht auf Klicks (Handler nur im Hauptbereich). Behoben, im Browser geprüft.
6. Der Klick auf „+“ bei ausgeschalteter Temperatur setzte nur 25 °C. Jetzt sinnvolle Starttemperatur (Düse 195, Bett 55).
7. Das Material-Formular zeigte nach dem Umschalten Filament/Resin eine veraltete Vorschau. Behoben.

## C. Nicht geprüft (ehrlich)

- Kein echter Drucker war angeschlossen. Moonraker wurde gegen einen nachgebauten Server mit denselben Pfaden getestet, OctoPrint und PrusaLink nur nach Dokumentation gebaut.
- In der Entwicklungsumgebung lief kein Docker-Dienst. `docker compose config` ist fehlerfrei, das Image wurde dort **nicht gebaut**. Die GitHub-Action baut es und startet den Dienst bei jedem Push.
- OrcaSlicer, PrusaSlicer und Cura selbst wurden nicht gegen die OctoPrint-Schnittstelle getestet, nur Anfragen im gleichen Format.
