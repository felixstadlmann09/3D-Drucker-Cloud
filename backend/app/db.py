"""Datenbank: SQLite (Standard) oder PostgreSQL (DATABASE_URL). Schema und kleine Hilfsfunktionen, beide Systeme mit demselben Code."""
import logging
import re
import sqlite3
import threading
import time
from contextlib import contextmanager

from . import config, crypto

log = logging.getLogger("drucker-cloud")
IS_PG = config.IS_PG
if IS_PG:
    import psycopg
    from psycopg.rows import dict_row

SCHEMA = """
CREATE TABLE IF NOT EXISTS printers(
  id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, short TEXT NOT NULL,
  kind TEXT NOT NULL DEFAULT 'fdm', link TEXT NOT NULL DEFAULT 'Moonraker',
  addr TEXT NOT NULL DEFAULT '', cam TEXT NOT NULL DEFAULT '', api_key TEXT NOT NULL DEFAULT '', auto_clear INTEGER NOT NULL DEFAULT 0,
  hours REAL NOT NULL DEFAULT 0, bed_x REAL NOT NULL DEFAULT 220, bed_y REAL NOT NULL DEFAULT 220,
  bed_z REAL NOT NULL DEFAULT 250, created REAL NOT NULL);
CREATE TABLE IF NOT EXISTS files(
  id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, stored TEXT NOT NULL,
  printer_id INTEGER, kind TEXT NOT NULL DEFAULT 'fdm', material TEXT NOT NULL DEFAULT '',
  color TEXT NOT NULL DEFAULT '#9A8CF0', secs INTEGER, layers INTEGER, grams REAL,
  size INTEGER NOT NULL DEFAULT 0, source TEXT NOT NULL DEFAULT 'upload', created REAL NOT NULL);
CREATE TABLE IF NOT EXISTS queue(
  id INTEGER PRIMARY KEY AUTOINCREMENT, file_id INTEGER NOT NULL, printer_id INTEGER NOT NULL,
  pos INTEGER NOT NULL DEFAULT 0, created REAL NOT NULL, batch_id INTEGER);
CREATE TABLE IF NOT EXISTS history(
  id INTEGER PRIMARY KEY AUTOINCREMENT, file_name TEXT NOT NULL, printer_id INTEGER,
  printer_name TEXT NOT NULL, started REAL, ended REAL NOT NULL, ok INTEGER NOT NULL,
  secs REAL NOT NULL DEFAULT 0, used REAL);
CREATE TABLE IF NOT EXISTS materials(
  id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT NOT NULL DEFAULT 'fdm', material TEXT NOT NULL,
  brand TEXT NOT NULL DEFAULT '', color_name TEXT NOT NULL DEFAULT '', color TEXT NOT NULL DEFAULT '#888888',
  total REAL NOT NULL DEFAULT 1000, left REAL NOT NULL DEFAULT 1000, tare REAL NOT NULL DEFAULT 230,
  place TEXT NOT NULL DEFAULT '', at_type TEXT NOT NULL DEFAULT '', at_id INTEGER,
  weighed REAL, est INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS dryers(
  id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, temp INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS parts(
  id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, printer_id INTEGER,
  n INTEGER NOT NULL DEFAULT 0, min_n INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS care(
  id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, printer_id INTEGER NOT NULL,
  every REAL NOT NULL, since REAL NOT NULL DEFAULT 0, last REAL NOT NULL,
  kind TEXT NOT NULL DEFAULT 'care', part_id INTEGER);
CREATE TABLE IF NOT EXISTS batches(
  id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, qty INTEGER NOT NULL, done INTEGER NOT NULL DEFAULT 0,
  failed INTEGER NOT NULL DEFAULT 0, status TEXT NOT NULL DEFAULT 'draft', auto INTEGER NOT NULL DEFAULT 0,
  requeue INTEGER NOT NULL DEFAULT 1, note TEXT NOT NULL DEFAULT '', created REAL NOT NULL);
CREATE TABLE IF NOT EXISTS batch_files(batch_id INTEGER NOT NULL, file_id INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY AUTOINCREMENT, at REAL NOT NULL, text TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY, created REAL NOT NULL, user_id INTEGER);
CREATE TABLE IF NOT EXISTS users(
  id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, pw TEXT NOT NULL,
  role TEXT NOT NULL DEFAULT 'viewer', created REAL NOT NULL);
CREATE UNIQUE INDEX IF NOT EXISTS users_name_lower ON users(lower(name));
CREATE TABLE IF NOT EXISTS notify(
  id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT NOT NULL, name TEXT NOT NULL, cfg TEXT NOT NULL DEFAULT '{}',
  on_done INTEGER NOT NULL DEFAULT 1, on_error INTEGER NOT NULL DEFAULT 1, on_low INTEGER NOT NULL DEFAULT 1,
  enabled INTEGER NOT NULL DEFAULT 1);
"""

_lock = threading.RLock()
_conn = None
TABLES_NO_ID = {"batch_files", "settings", "sessions"}   # Tabellen ohne Zähler-Spalte id
_LEFT = re.compile(r'(?<![\w"])left(?![\w"(])(?!\s+(?:outer\s+)?join)', re.I)   # "left" ist in PostgreSQL ein Schlüsselwort
_INS = re.compile(r"\s*INSERT\s+INTO\s+(\w+)", re.I)


_SCALAR = re.compile(r"\b(MAX|MIN)\(([^()]*,[^()]*)\)", re.I)   # SQLite: MAX(a,b) mit zwei Werten, PostgreSQL: GREATEST/LEAST


def _pg_sql(sql: str) -> str:
    sql = _SCALAR.sub(lambda m: ("GREATEST(" if m.group(1).upper() == "MAX" else "LEAST(") + m.group(2) + ")", sql)
    return _LEFT.sub('"left"', sql.replace("%", "%%")).replace("?", "%s")


def _pg_ddl(sql: str) -> str:
    return re.sub(r"\bREAL\b", "DOUBLE PRECISION", sql.replace("INTEGER PRIMARY KEY AUTOINCREMENT", "BIGSERIAL PRIMARY KEY"))


class _PG:
    """Dünne Hülle um psycopg: gleiche Schreibweise (?) wie bei SQLite, Zeilen als Wörterbuch, automatisch wieder verbinden."""
    def __init__(self):
        self.c = None
        self.connect()

    def connect(self, wait: int = 90):
        """Beim Start kann die Datenbank noch hochfahren (Docker): bis zu 90 Sekunden alle 2 Sekunden neu versuchen."""
        t0 = time.time()
        while True:
            try:
                self.c = psycopg.connect(config.DATABASE_URL, autocommit=True, row_factory=dict_row, connect_timeout=10)
                return
            except psycopg.OperationalError as e:
                if time.time() - t0 > wait:
                    raise
                log.warning("Datenbank noch nicht bereit (%s). Neuer Versuch in 2 Sekunden.", str(e).splitlines()[0][:120])
                time.sleep(2)

    def execute(self, sql, args=()):
        if self.c is None or self.c.closed or self.c.broken:
            self.connect()
        return self.c.execute(_pg_sql(sql), args)

    def script(self, sql):
        for st in _pg_ddl(sql).split(";"):
            if st.strip():
                self.c.execute(_LEFT.sub('"left"', st))

    def close(self):
        if self.c is not None:
            self.c.close()


def connect():
    global _conn
    if _conn is None:
        config.DATA_DIR.mkdir(parents=True, exist_ok=True)
        try:
            config.DATA_DIR.chmod(0o700)  # Datenordner (Datenbank, Schlüssel, Zertifikat) nur für den Dienst
        except OSError:
            pass
        config.FILES_DIR.mkdir(parents=True, exist_ok=True)
        if IS_PG:
            c = _PG()
            c.script(SCHEMA)
        else:
            c = sqlite3.connect(config.DB_PATH, check_same_thread=False, isolation_level=None)
            c.row_factory = sqlite3.Row
            c.execute("PRAGMA journal_mode=WAL")
            c.execute("PRAGMA foreign_keys=ON")
            c.executescript(SCHEMA)
        _migrate(c)
        _conn = c
    return _conn


MIGRATIONS = [("printers", "auto_clear", "INTEGER NOT NULL DEFAULT 0"), ("queue", "batch_id", "INTEGER"), ("sessions", "user_id", "INTEGER")]


def _migrate(c):
    """Rüstet Spalten nach, wenn die Datenbank von einer älteren Version stammt."""
    for table, col, ddl in MIGRATIONS:
        if IS_PG:
            c.execute(f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS {col} {ddl}")
        elif col not in [r["name"] for r in c.execute(f"PRAGMA table_info({table})")]:
            c.execute(f"ALTER TABLE {table} ADD COLUMN {col} {ddl}")


def kind() -> str:
    return "PostgreSQL" if IS_PG else "SQLite"


def info() -> dict:
    """Art, Version und Größe der Datenbank für die Systemseite."""
    if IS_PG:
        r = one("SELECT pg_database_size(current_database()) AS size, current_setting('server_version') AS v")
        ssl = one("SELECT ssl, version, cipher FROM pg_stat_ssl WHERE pid=pg_backend_pid()")
        return {"database": f"PostgreSQL {r['v']}", "db_size": int(r["size"]), "db_tls": (f"{ssl['version']}, {ssl['cipher']}" if ssl and ssl["ssl"] else None)}
    return {"database": "SQLite", "db_size": config.DB_PATH.stat().st_size if config.DB_PATH.exists() else 0, "db_tls": None}


def close():
    global _conn
    if _conn is not None:
        _conn.close()
        _conn = None


@contextmanager
def tx():
    """Eine Transaktion; alles oder nichts."""
    with _lock:
        c = connect()
        c.execute("BEGIN")
        try:
            yield c
            c.execute("COMMIT")
        except BaseException:
            c.execute("ROLLBACK")
            raise


SECRET_COLS = ("api_key", "cfg")      # Spalten, die verschlüsselt gespeichert werden
SECRET_SETTINGS = ("api_key",)        # Einstellungen, die verschlüsselt gespeichert werden


def q(sql: str, args=()) -> list[dict]:
    with _lock:
        rows = [dict(r) for r in connect().execute(sql, args).fetchall()]
    for r in rows:
        for c in SECRET_COLS:
            if c in r and crypto.is_encrypted(r[c]):
                r[c] = crypto.dec(r[c])
    return rows


def migrate_secrets():
    """Verschlüsselt beim Start alles, was aus älteren Versionen noch im Klartext in der Datenbank steht."""
    c = connect()
    with _lock:
        for t in ("printers", "notify"):
            col = "api_key" if t == "printers" else "cfg"
            for r in c.execute(f"SELECT id,{col} AS v FROM {t}").fetchall():
                if r["v"] and not crypto.is_encrypted(r["v"]):
                    c.execute(f"UPDATE {t} SET {col}=? WHERE id=?", (crypto.enc(r["v"]), r["id"]))
        for k in SECRET_SETTINGS:
            r = c.execute("SELECT value FROM settings WHERE key=?", (k,)).fetchone()
            if r and r["value"] and not crypto.is_encrypted(r["value"]):
                c.execute("UPDATE settings SET value=? WHERE key=?", (crypto.enc(r["value"]), k))


def one(sql: str, args=()) -> dict | None:
    r = q(sql, args)
    return r[0] if r else None


def run(sql: str, args=()) -> int:
    with _lock:
        c = connect()
        if IS_PG:
            m = _INS.match(sql)
            if m and m.group(1).lower() not in TABLES_NO_ID and "ON CONFLICT" not in sql.upper():
                r = c.execute(sql + " RETURNING id", args).fetchone()
                return r["id"] if r else 0
            c.execute(sql, args)
            return 0
        return c.execute(sql, args).lastrowid


def get_setting(key: str, default: str = "") -> str:
    r = one("SELECT value FROM settings WHERE key=?", (key,))
    if not r:
        return default
    return crypto.dec(r["value"]) if key in SECRET_SETTINGS else r["value"]


def set_setting(key: str, value: str):
    if key in SECRET_SETTINGS:
        value = crypto.enc(value)
    run("INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, value))


def log_event(text: str):
    run("INSERT INTO events(at,text) VALUES(?,?)", (time.time(), text))
    run("DELETE FROM events WHERE id NOT IN (SELECT id FROM events ORDER BY id DESC LIMIT 200)")
