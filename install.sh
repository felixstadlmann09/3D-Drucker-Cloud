#!/usr/bin/env bash
# Installiert oder aktualisiert die Drucker-Cloud. Fragt nach nichts (kein Benutzer, kein Passwort, keine IP).
# Aufruf:  ./install.sh
set -euo pipefail                      # bei jedem Fehler anhalten, nicht stillschweigend weitermachen
cd "$(dirname "$0")"                   # in den Ordner dieses Skripts wechseln

# 1) Ist Docker mit Compose da?
if ! command -v docker >/dev/null 2>&1; then
  echo "Docker fehlt. Installiere es zuerst: https://docs.docker.com/engine/install/" >&2; exit 1
fi
if ! docker compose version >/dev/null 2>&1; then
  echo "Docker Compose (Version 2) fehlt. Siehe https://docs.docker.com/compose/install/" >&2; exit 1
fi

# 2) Einstellungsdatei anlegen, falls es noch keine gibt (vorhandene bleibt unverändert)
[ -f .env ] || cp .env.example .env

# 3) Datenordner anlegen. Der Container läuft als Benutzer 10001 und muss dort schreiben dürfen.
mkdir -p data
chmod 777 data 2>/dev/null || true

# 4) Image bauen und Dienst im Hintergrund starten (-d), neu bauen bei Änderungen (--build)
docker compose up -d --build

# 5) Warten, bis der Dienst antwortet
PORT=$(grep -E '^PORT=' .env | cut -d= -f2); PORT=${PORT:-8080}
echo -n "Warte auf den Start"
for _ in $(seq 1 40); do
  if curl -fs "http://127.0.0.1:${PORT}/health" >/dev/null 2>&1; then echo " – läuft."; break; fi
  echo -n "."; sleep 1
done

echo
echo "Drucker-Cloud ist installiert. Öffne im Browser:  http://<Adresse-dieses-Servers>:${PORT}"
if [ -f data/ERSTES_PASSWORT.txt ]; then
  echo "Dein Passwort (nur beim ersten Start erzeugt):"
  cat data/ERSTES_PASSWORT.txt
fi
echo "Protokoll ansehen:  docker compose logs -f"
