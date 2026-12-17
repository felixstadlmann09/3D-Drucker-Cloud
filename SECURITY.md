# Sicherheit

Die Drucker-Cloud ist für das **Heimnetz** gedacht. Stelle sie nicht direkt ins Internet. Für den Zugriff von unterwegs nutze ein VPN (WireGuard oder Tailscale).

## Sicherheitslücke melden
Bitte melde Lücken **nicht** öffentlich in einem Issue. Nutze auf GitHub den Reiter „Security“ → „Report a vulnerability“ (private Meldung), oder schreibe privat im Discord-Server an die Betreiber.

## Gut zu wissen
- Moonraker und OctoPrint haben im Werkszustand keine eigene Anmeldung. Die Cloud schützt nur sich selbst.
- Der Container läuft ohne Root-Rechte, mit schreibgeschütztem Dateisystem und ohne Sonderrechte.
- **HTTPS ist eingebaut** (TLS 1.2 und 1.3) mit einem selbst erzeugten Zertifikat. Passwörter und Sitzungen laufen nie im Klartext durchs Netz. Ein vertrauenswürdiges Zertifikat gibt es mit einem Reverse-Proxy (Caddy, Traefik, Nginx Proxy Manager) davor: dann `TLS=off` setzen und im Proxy HTTPS einrichten.
- **Passwörter** werden mit scrypt (N=32768, eigenes Salz pro Passwort) gehasht, nie im Klartext gespeichert. Mindestens 10 Zeichen. Bremse gegen Raten pro Adresse und pro Konto.
- **Geheimnisse in der Datenbank** (Drucker-Schlüssel, Webhook-Adressen, Mail-Passwort, API-Schlüssel) liegen mit AES-256-GCM verschlüsselt. Der Hauptschlüssel steht in `data/secret.key` (nur für den Dienst lesbar) oder in `SECRET_KEY`. **Sichere ihn getrennt von den Datenbank-Sicherungen**, sonst nützt die Verschlüsselung nichts. Ohne ihn lassen sich diese Werte nicht mehr lesen, die Passwörter der Benutzer bleiben davon unberührt.
- **PostgreSQL** (Standard bei neuen Installationen) hat keinen Port nach außen. Die Cloud verbindet sich über das interne Docker-Netz mit TLS, scram-sha-256-Passwort (zufällig erzeugt, nur in `.env`) und `verify-full`: Sie prüft, dass sie wirklich mit der eigenen Datenbank spricht. Unverschlüsselte Verbindungen werden abgelehnt. Die Datenbank-Dateien im Volume `pgdata` sind nicht verschlüsselt, dafür gilt wieder die Festplattenverschlüsselung des Servers.
- Sitzungs-Tokens stehen nur als Hash in der Datenbank. Sicherheits-Kopfzeilen (CSP, kein Einbetten in fremde Seiten) und Herkunftsprüfung bei Änderungen sind aktiv.
- **Grenzen:** Die Datenbankdatei ist nicht als Ganzes verschlüsselt. Nutze dafür die Festplattenverschlüsselung des Servers. Zwischen Cloud und Druckern ist es so verschlüsselt, wie der Drucker es erlaubt: Klipper, OctoPrint und PrusaLink sprechen im Heimnetz normalerweise nur HTTP. Wer den Server selbst übernimmt, kommt auch an den Schlüssel.
