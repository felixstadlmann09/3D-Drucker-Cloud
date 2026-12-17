#!/bin/sh
# Startet PostgreSQL nur mit Verschlüsselung (TLS 1.2+) und Passwort-Anmeldung (scram-sha-256).
# Das Zertifikat kommt vom Schritt "pg-tls" (gemeinsames Volume), hier wird nur eine Kopie mit den richtigen Rechten angelegt.
set -e
mkdir -p /tmp/pgtls
cp /pgtls/server.crt /pgtls/server.key /tmp/pgtls/
chown postgres:postgres /tmp/pgtls/server.crt /tmp/pgtls/server.key   # PostgreSQL verlangt: Schlüssel gehört dem Datenbank-Benutzer
chmod 600 /tmp/pgtls/server.key
exec docker-entrypoint.sh postgres \
  -c ssl=on -c ssl_cert_file=/tmp/pgtls/server.crt -c ssl_key_file=/tmp/pgtls/server.key \
  -c ssl_min_protocol_version=TLSv1.2 -c password_encryption=scram-sha-256 \
  -c hba_file=/etc/postgres-hba.conf
