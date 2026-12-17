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
NEU=0
[ -f .env ] || { cp .env.example .env; NEU=1; }

# 2b) Datenbank: Eine neue Installation bekommt PostgreSQL (Passwort wird zufällig erzeugt, du gibst nichts ein).
#     Eine bestehende Installation mit SQLite bleibt unverändert. Umstellen: ./migrate-to-postgres.sh
if [ "$NEU" = 1 ] && [ ! -f data/drucker-cloud.sqlite3 ] && ! grep -q '^DATABASE_URL=' .env; then
  PW=$(head -c 24 /dev/urandom | od -An -tx1 | tr -d ' \n')   # 48 zufällige Hex-Zeichen
  {
    echo "COMPOSE_PROFILES=postgres"
    echo "POSTGRES_PASSWORD=$PW"
    echo "DATABASE_URL=postgresql://drucker:$PW@postgres:5432/drucker?sslmode=verify-full&sslrootcert=/pgtls/server.crt"
  } >> .env
  chmod 600 .env
  echo "Datenbank: PostgreSQL (verschlüsselt, nur intern erreichbar)."
fi

# 3) Datenordner anlegen. Der Container läuft als Benutzer 10001 und muss dort schreiben dürfen.
mkdir -p data
chmod 777 data 2>/dev/null || true

# 4) Image bauen und Dienst im Hintergrund starten (-d), neu bauen bei Änderungen (--build)
docker compose up -d --build

# 5) Warten, bis der Dienst antwortet
PORT=$(grep -E '^PORT=' .env | cut -d= -f2); PORT=${PORT:-8080}
echo -n "Warte auf den Start"
for _ in $(seq 1 40); do
  # -k: Das Zertifikat ist selbst erzeugt, die Prüfung läuft nur gegen den eigenen Server
  if curl -fsk "https://127.0.0.1:${PORT}/health" >/dev/null 2>&1 || curl -fs "http://127.0.0.1:${PORT}/health" >/dev/null 2>&1; then echo " – läuft."; break; fi
  echo -n "."; sleep 1
done

echo
SCHEME=https; grep -qiE '^TLS=off' .env && SCHEME=http
echo "Drucker-Cloud ist installiert. Öffne im Browser:  ${SCHEME}://<Adresse-dieses-Servers>:${PORT}"
[ "$SCHEME" = https ] && echo "Der Browser warnt einmal vor dem selbst erzeugten Zertifikat. Das ist normal, siehe docs/INSTALLATION.md."
if [ -f data/ERSTES_PASSWORT.txt ]; then
  echo "Dein Passwort (nur beim ersten Start erzeugt):"
  cat data/ERSTES_PASSWORT.txt
fi
echo "Protokoll ansehen:  docker compose logs -f"
