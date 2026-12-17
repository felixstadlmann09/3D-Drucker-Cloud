# Lego und Eigenbau-Drucker

> LEGO® ist eine Marke der LEGO Gruppe. Die Drucker-Cloud ist nicht mit der LEGO Gruppe verbunden und wird von ihr nicht unterstützt.

## Ehrlich vorweg

Einen **offiziellen LEGO-3D-Drucker zum Kaufen gibt es nach meiner Recherche nicht**. LEGO setzt 3D-Druck selbst nur in der Fertigung ein, etwa bei der gedruckten Ente oder einem Teil im [Holiday Express](https://www.lego.com/de-at/aboutus/news/2025/november/printer-wonderland-the-game-changing-technology-that-just-arrived-on-the-lego-holiday-express), gefertigt mit einer Industriemaschine. Dafür gibt es Drucker, die Bastler **aus Lego Technic selbst bauen**, und viele drucken **Lego-kompatible Steine**. Die Drucker-Cloud unterstützt beides, aber nicht über eine erfundene Marken-Schnittstelle.

## Fall A: Dein Lego-Drucker läuft mit Klipper, OctoPrint oder PrusaLink

Dann brauchst du nichts Neues. Wähle beim Drucker-Hinzufügen die passende Verbindung („Klipper (Moonraker)“ oder „OctoPrint“).

## Fall B: Selbstbau aus Lego Technic mit eigener Steuerung (Raspberry Pi, Build HAT, Mindstorms …)

Dafür gibt es die Verbindung **„Eigenbau / Lego-Selbstbau“**. Die Cloud spricht dabei eine kleine, offene Schnittstelle. Du brauchst auf dem Raspberry Pi des Druckers ein Programm, das sie anbietet. Eine fertige **Brücke** liegt in `tools/eigenbau-bridge/`. Sie läuft ohne Installation (nur Python):

```bash
python3 tools/eigenbau-bridge/bridge.py --machine sim --key MEIN-WORT
```

*Startet die Brücke im Testmodus (`sim`): Sie tut nur so, als würde sie drucken, damit du die Anbindung ohne Hardware ausprobieren kannst. `--key` ist ein selbst gewähltes Schlüsselwort, das du in der Cloud beim Drucker als „API-Schlüssel“ einträgst. Port ist 8090.*

In der Cloud: **Drucker hinzufügen**, Verbindung „Eigenbau / Lego-Selbstbau“, Adresse des Raspberry Pi, Schlüsselwort. Danach sind Status, Fortschritt, Pause, Abbruch, Warteschlange und Produktion wie bei jedem anderen Drucker nutzbar.

**Was getestet ist und was nicht:**
- Getestet: Cloud, Adapter und Brücke zusammen (Hochladen, Start, Pause, Fortsetzen, Abbruch, Fertigmeldung, falscher Schlüssel) im Simulationsmodus.
- **Nicht getestet:** Alles mit echten Lego-Motoren. `tools/eigenbau-bridge/buildhat_machine.py` ist nur eine **Vorlage** für Motoren am Raspberry Pi Build HAT ([Dokumentation](https://www.raspberrypi.com/documentation/accessories/build-hat.html)). Anschlüsse, Übersetzungen, Referenzfahrt und Heizung musst du selbst anpassen. Ein Lego-Motor ist kein Schrittmotor, Kraft und Genauigkeit sind begrenzt. Der Build HAT hat keine Heizungssteuerung, dafür brauchst du eine eigene, mit Temperatursicherung. Beginne ohne Heizung und ohne Filament und beaufsichtige jeden Druck.

### Die Schnittstelle (Version 1)

Alles ist JSON über HTTP, optional mit Header `X-Api-Key`:

| Aufruf | Zweck |
|---|---|
| `GET /v1/info` | `{"api":"drucker-cloud-eigenbau","version":1}` |
| `GET /v1/status` | `state` (`idle`, `printing`, `heating`, `paused`, `done`, `cancelled`, `error`), `file`, `progress` (0 bis 1), `elapsed`, `remaining`, `nozzle`, `nozzle_target`, `bed`, `bed_target`, `layer`, `layers`, `message` |
| `PUT /v1/files/<Name>` | G-Code hochladen (roher Inhalt im Body) |
| `POST /v1/job` | `{"command":"start","file":"<Name>"}`, `pause`, `resume`, `cancel` |
| `POST /v1/temperature` | `{"nozzle":200,"bed":60}` |

Eine eigene Steuerung (Arduino, ESP32, Mindstorms …) muss nur diese Aufrufe beantworten, dann kann die Cloud sie steuern.

## Fall C: Lego-kompatible Steine drucken (Produktion)

Mit der **Produktion** druckst du Serien (z. B. 200 Steine) auf mehreren Druckern. Maße der Originalsteine, die du zum Kalibrieren brauchst:

| Maß | Wert |
|---|---|
| Noppen-Durchmesser | 4,8 mm |
| Raster (Abstand von Noppe zu Noppe) | 8,0 mm |
| Höhe eines Steins (ohne Noppen) | 9,6 mm |
| Höhe einer Platte (ohne Noppen) | 3,2 mm |

Praktisch: Drucke zuerst **einen** Testkörper, miss ihn mit dem Messschieber und stelle die Maßkorrektur im Slicer ein, bis er mit einem Originalstein sauber klemmt, nicht zu fest und nicht zu locker. Das Ergebnis hängt stark von Drucker, Düse und Material ab, darum gebe ich keine festen Slicer-Werte vor. Lege dann mit „Produktion, Neue Serie“ die Stückzahl fest.
