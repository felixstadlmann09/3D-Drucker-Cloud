#!/usr/bin/env bash
# Stellt eine bestehende Installation von SQLite auf PostgreSQL um. Fragt nach nichts (kein Benutzer, kein Passwort, keine IP).
# Alle Daten, Konten, Passwörter und Schlüssel bleiben erhalten. Die alte SQLite-Datei bleibt als Kopie liegen.
# Aufruf:  ./migrate-to-postgres.sh
set -euo pipefail
cd "$(dirname "$0")"

[ -f .env ] || cp .env.example .env
if grep -q '^DATABASE_URL=' .env; then echo "Diese Installation nutzt schon PostgreSQL. Nichts zu tun."; exit 0; fi
if [ ! -f data/drucker-cloud.sqlite3 ]; then echo "Keine SQLite-Datenbank in data/ gefunden. Für eine neue Installation nutze ./install.sh" >&2; exit 1; fi

echo "1/6 Cloud anhalten (damit sich während des Umzugs nichts ändert)"
docker compose stop drucker-cloud || true

echo "2/6 Sicherheitskopie der SQLite-Datenbank anlegen"
STAMP=$(date +%Y%m%d-%H%M%S)
cp data/drucker-cloud.sqlite3 "data/vor-umzug-$STAMP.sqlite3.kopie"
[ -f data/drucker-cloud.sqlite3-wal ] && cp data/drucker-cloud.sqlite3-wal "data/vor-umzug-$STAMP.sqlite3.kopie-wal" || true

echo "3/6 PostgreSQL-Einstellungen in .env eintragen (zufälliges Passwort)"
PW=$(head -c 24 /dev/urandom | od -An -tx1 | tr -d ' \n')
{
  echo "COMPOSE_PROFILES=postgres"
  echo "POSTGRES_PASSWORD=$PW"
  echo "DATABASE_URL=postgresql://drucker:$PW@postgres:5432/drucker?sslmode=verify-full&sslrootcert=/pgtls/server.crt"
} >> .env
chmod 600 .env

echo "4/6 PostgreSQL starten"
docker compose up -d --build postgres
for i in $(seq 1 60); do
  if docker compose exec -T postgres pg_isready -U drucker -d drucker -q 2>/dev/null; then break; fi
  sleep 2
done

echo "5/6 Daten von SQLite nach PostgreSQL kopieren"
docker compose run --rm --no-deps drucker-cloud python -m app.dbtool migrate

echo "6/6 Cloud mit PostgreSQL starten"
docker compose up -d --build

echo
echo "Fertig. Die Cloud läuft jetzt mit PostgreSQL. Die alte Datei liegt noch als Kopie in data/ (data/drucker-cloud.sqlite3.migriert)."
echo "Wenn alles passt, kannst du die Kopien (*.migriert, *.kopie) später löschen."
