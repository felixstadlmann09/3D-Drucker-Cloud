"""Datenbank-Werkzeug: Sicherung als Datei, Wiederherstellung und Umzug von SQLite nach PostgreSQL.
  python -m app.dbtool migrate            SQLite-Datei (/data) nach PostgreSQL kopieren (DATABASE_URL muss gesetzt sein)
  python -m app.dbtool export DATEI       alles in eine .json.gz-Datei sichern
  python -m app.dbtool import DATEI [--replace]   aus so einer Datei zurückspielen
Verschlüsselte Felder bleiben dabei verschlüsselt (Schlüssel: data/secret.key)."""
import gzip
import json
import re
import sqlite3
import sys
import time
from pathlib import Path

from . import config, db

TABLES = re.findall(r"CREATE TABLE IF NOT EXISTS (\w+)", db.SCHEMA)
FORMAT = 1


def _raw_rows(table: str) -> list[dict]:
    with db._lock:
        return [dict(r) for r in db.connect().execute(f"SELECT * FROM {table}").fetchall()]


def export_to(path: Path) -> dict:
    data = {"format": FORMAT, "created": time.time(), "tables": {t: _raw_rows(t) for t in TABLES}}
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    with gzip.open(tmp, "wt", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    tmp.chmod(0o600)
    tmp.replace(path)
    return {t: len(v) for t, v in data["tables"].items()}


def _has_data() -> bool:
    return any(db.one(f"SELECT COUNT(*) AS n FROM {t}")["n"] for t in ("printers", "files", "users", "history", "materials"))


def import_tables(tables: dict, replace: bool = False) -> dict:
    """Schreibt Tabellen (Name -> Zeilen) in die aktuelle Datenbank. Ohne replace muss sie leer sein."""
    if not replace and _has_data():
        raise SystemExit("Die Zieldatenbank ist nicht leer. Zum Überschreiben --replace angeben.")
    counts = {}
    with db.tx() as c:
        if replace:
            for t in reversed(TABLES):
                c.execute(f"DELETE FROM {t}")
        for t in TABLES:
            rows = tables.get(t, [])
            for r in rows:
                cols = list(r)
                c.execute(f'INSERT INTO {t}({",".join(chr(34) + k + chr(34) for k in cols)}) VALUES({",".join("?" * len(cols))})', [r[k] for k in cols])
            counts[t] = len(rows)
        if db.IS_PG:  # Zähler hinter die höchste vorhandene Nummer setzen
            for t in TABLES:
                if t not in db.TABLES_NO_ID:
                    c.execute(f"SELECT setval(pg_get_serial_sequence('{t}','id'), COALESCE((SELECT MAX(id) FROM {t}), 0) + 1, false)")
    return counts


def import_from(path: Path, replace: bool = False) -> dict:
    with gzip.open(path, "rt", encoding="utf-8") as f:
        data = json.load(f)
    if data.get("format") != FORMAT:
        raise SystemExit("Unbekanntes Format der Sicherungsdatei.")
    return import_tables(data["tables"], replace)


def migrate_sqlite() -> dict:
    src = config.DB_PATH
    if not db.IS_PG:
        raise SystemExit("DATABASE_URL ist nicht gesetzt: Ziel ist keine PostgreSQL-Datenbank.")
    if not src.exists():
        raise SystemExit(f"Keine SQLite-Datei gefunden ({src}). Nichts zu übernehmen.")
    s = sqlite3.connect(f"file:{src}?mode=ro", uri=True)
    s.row_factory = sqlite3.Row
    have = {r[0] for r in s.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    tables = {t: [dict(r) for r in s.execute(f"SELECT * FROM {t}")] for t in TABLES if t in have}
    s.close()
    counts = import_tables(tables)
    src.rename(src.with_suffix(".sqlite3.migriert"))  # die alte Datei bleibt als Kopie liegen, wird aber nicht mehr benutzt
    return counts


def main(argv: list[str]) -> int:
    if not argv or argv[0] not in ("migrate", "export", "import"):
        print(__doc__)
        return 2
    db.connect()
    if argv[0] == "migrate":
        counts = migrate_sqlite()
    elif argv[0] == "export":
        counts = export_to(Path(argv[1]))
    else:
        counts = import_from(Path(argv[1]), "--replace" in argv)
    for t, n in counts.items():
        print(f"{t:14} {n:6} Zeilen")
    print("Fertig.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
