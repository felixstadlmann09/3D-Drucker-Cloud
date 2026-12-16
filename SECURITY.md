# Sicherheit

Die Drucker-Cloud ist für das **Heimnetz** gedacht. Stelle sie nicht direkt ins Internet. Für den Zugriff von unterwegs nutze ein VPN (WireGuard oder Tailscale).

## Sicherheitslücke melden
Bitte melde Lücken **nicht** öffentlich in einem Issue. Nutze auf GitHub den Reiter „Security“ → „Report a vulnerability“ (private Meldung), oder schreibe privat im Discord-Server an die Betreiber.

## Gut zu wissen
- Moonraker und OctoPrint haben im Werkszustand keine eigene Anmeldung. Die Cloud schützt nur sich selbst.
- Der Container läuft ohne Root-Rechte, mit schreibgeschütztem Dateisystem und ohne Sonderrechte.
- Die Oberfläche läuft über HTTP. Für HTTPS einen Reverse-Proxy (Caddy, Traefik) davorsetzen und `COOKIE_SECURE=on` setzen.
