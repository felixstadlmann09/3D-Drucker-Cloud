"""Bambu Lab ist bewusst gesperrt. Erkennung an Name, Adresse, Verbindungsart und Antwort des Druckers."""
import re

MESSAGE = "Bambu-Lab-Drucker werden in dieser Cloud nicht unterstützt."
# Nur eindeutige Begriffe und Modellnamen, damit Fremdgeräte (z. B. "Voron X1") nicht fälschlich blockiert werden.
_NAME = re.compile(r"bambu|bblp|\b(x1c|x1e|x1-carbon|p1s|p1p|p2s|a1[ -]mini|h2[dsc])\b", re.I)
# Typische Bambu-Ports: 8883 (MQTT über TLS), 990 (FTPS), 322 (RTSP-Kamera)
_PORTS = {"8883", "990", "322"}


def check_static(name: str, addr: str, link: str, cam: str = "") -> str:
    """Gibt eine Fehlermeldung zurück oder leeren Text, wenn nichts auffällt."""
    if (link or "").lower() == "bambu":
        return MESSAGE
    for text in (name, addr, cam):
        if text and _NAME.search(text):
            return MESSAGE
    m = re.search(r":(\d+)(?:/|$)", addr or "")
    if m and m.group(1) in _PORTS:
        return MESSAGE
    return ""


def check_response(text: str) -> str:
    """Prüft die Antwort des Druckers (z. B. Moonraker- oder OctoPrint-Infos)."""
    return MESSAGE if text and re.search(r"bambu|bblp", text, re.I) else ""
