"""Einstellungen aus Umgebungsvariablen. Alles hat einen sinnvollen Standard."""
import os
from pathlib import Path

DATA_DIR = Path(os.environ.get("DATA_DIR", "/data"))
FILES_DIR = DATA_DIR / "files"
DB_PATH = DATA_DIR / "drucker-cloud.sqlite3"
FRONTEND_DIR = Path(os.environ.get("FRONTEND_DIR", Path(__file__).resolve().parents[2] / "frontend"))
# "on" = Anmeldung nötig (Standard). "off" nur für ein vollständig abgeschottetes Heimnetz.
AUTH = os.environ.get("DRUCKER_CLOUD_AUTH", "on").lower() != "off"
# Optional: festes Passwort. Leer = beim ersten Start wird eins erzeugt.
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "")
MAX_UPLOAD_MB = int(os.environ.get("MAX_UPLOAD_MB", "500"))
POLL_SECONDS = float(os.environ.get("POLL_SECONDS", "3"))
# Nur für Tests: Simulator schneller laufen lassen (Faktor).
SIM_SPEEDUP = float(os.environ.get("SIM_SPEEDUP", "30"))
# Optionaler Cloud-Slicer-Dienst (Etappe 7), leer = nicht eingerichtet.
SLICER_URL = os.environ.get("SLICER_URL", "")
# Cookie nur über HTTPS senden? Im Heimnetz meist HTTP, daher aus.
COOKIE_SECURE = os.environ.get("COOKIE_SECURE", "off").lower() == "on"
# HTTPS direkt im Dienst (Standard an). "off" nur hinter einem eigenen Proxy, der selbst HTTPS spricht.
TLS = os.environ.get("TLS", "on").lower() != "off"
TLS_NAMES = [n.strip() for n in os.environ.get("TLS_NAMES", "").split(",") if n.strip()]
# Hauptschlüssel für gespeicherte Geheimnisse. Leer = Datei data/secret.key (wird automatisch angelegt).
SECRET_KEY = os.environ.get("SECRET_KEY", "")
KEY_FILE = DATA_DIR / "secret.key"
# Optional: PostgreSQL statt SQLite, z. B. postgresql://drucker:PASSWORT@postgres:5432/drucker?sslmode=verify-full&sslrootcert=/pgtls/server.crt
# Leer = eingebaute SQLite-Datenbank in /data.
DATABASE_URL = os.environ.get("DATABASE_URL", "")
IS_PG = DATABASE_URL.startswith(("postgres://", "postgresql://"))
