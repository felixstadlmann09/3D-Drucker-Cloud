"""VORLAGE für Lego Technic am Raspberry Pi Build HAT. NICHT an echter Hardware getestet: Anschlüsse und Übersetzungen musst du anpassen.
Voraussetzung: Raspberry Pi mit Build HAT, Python-Paket "buildhat" (pip install buildhat), Motoren an den Anschlüssen A bis D.
Ein Lego-Motor ist kein Schrittmotor: Genauigkeit und Kraft reichen nicht für jeden Drucker. Probiere es zuerst ohne Heizung und ohne Filament."""
import time

from buildhat import Motor  # type: ignore

# ANPASSEN: Wie viele Motor-Grad ergeben einen Millimeter Bewegung (hängt von Zahnrädern und Zahnstangen ab)?
DEGREES_PER_MM = {"x": 360 / 20.0, "y": 360 / 20.0, "z": 360 / 4.0}
PORTS = {"x": "A", "y": "B", "z": "C", "e": "D"}


class BuildHatMachine:
    def __init__(self):
        self.m = {k: Motor(p) for k, p in PORTS.items()}
        self.pos = {"x": 0.0, "y": 0.0, "z": 0.0}
        self.nt = self.bt = 0.0

    def home(self):
        # ANPASSEN: Hier fehlt eine Referenzfahrt (Endschalter). Ohne sie gilt die aktuelle Stellung als Nullpunkt.
        self.pos = {"x": 0.0, "y": 0.0, "z": 0.0}

    def move(self, x, y, z, e, feed):
        speed = max(10, min(100, int(feed / 60.0)))  # grob: mm pro Sekunde als Prozent der Motorleistung
        for axis, target in (("x", x), ("y", y), ("z", z)):
            d = (target - self.pos[axis]) * DEGREES_PER_MM[axis]
            if abs(d) >= 1:
                self.m[axis].run_for_degrees(int(d), speed=speed, blocking=False)
        time.sleep(0.05)  # ANPASSEN: auf das Ende aller Motoren warten (z. B. über .get_position())
        self.pos = {"x": x, "y": y, "z": z}

    def set_temps(self, nozzle=None, bed=None):
        # Heizung: Der Build HAT hat keine. Ein Lego-Eigenbau braucht eine eigene Heizungssteuerung (z. B. über GPIO und Relais mit Thermosicherung).
        if nozzle is not None: self.nt = nozzle
        if bed is not None: self.bt = bed

    def temps(self):
        return 0.0, self.nt, 0.0, self.bt  # ANPASSEN: echte Messwerte lesen
