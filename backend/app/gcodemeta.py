"""Liest Zeit, Gewicht, Material und Druckermodell aus den Kommentaren von OrcaSlicer, PrusaSlicer, Cura & Co."""
import re

RESIN_EXT = (".ctb", ".goo", ".pwmx", ".pwma", ".pwms", ".pws", ".photon", ".cbddlp", ".sl1", ".cws", ".phz")
FDM_EXT = (".gcode", ".gco", ".g", ".bgcode")


def kind_of(name: str) -> str | None:
    n = name.lower()
    if n.endswith(RESIN_EXT): return "resin"
    if n.endswith(FDM_EXT): return "fdm"
    return None


def _dur(text: str) -> int | None:
    parts = {u: int(v) for v, u in re.findall(r"(\d+)\s*([dhms])\b", text)}
    s = parts.get("d", 0) * 86400 + parts.get("h", 0) * 3600 + parts.get("m", 0) * 60 + parts.get("s", 0)
    return s or None


def parse(path: str) -> dict:
    """Gibt zurück: secs, layers, grams, material, color, printer_model, nozzle, bed. Unbekanntes bleibt None."""
    with open(path, "rb") as fh:
        head = fh.read(300_000)
        fh.seek(0, 2)
        size = fh.tell()
        fh.seek(max(0, size - 300_000))
        tail = fh.read()
    txt = (head.decode("utf-8", "ignore") + "\n" + tail.decode("utf-8", "ignore"))

    def get(rx):
        m = re.search(rx, txt, re.I | re.M)
        return m.group(1).strip() if m else ""

    secs = (_dur(get(r"^;\s*estimated printing time[^=\n]*=\s*(.+)$")) or _dur(get(r"^;\s*total estimated time:\s*(.+)$"))
            or (int(get(r"^;TIME:(\d+)")) if get(r"^;TIME:(\d+)") else None))
    g = get(r"^;\s*total filament used \[g\]\s*=\s*([\d.]+)") or get(r"^;\s*filament used \[g\]\s*=\s*([\d.]+)")
    layers = get(r"^;\s*total layer number:\s*(\d+)") or get(r"^;\s*total layers count\s*=\s*(\d+)") or get(r"^;LAYER_COUNT:(\d+)")
    mat = get(r"^;\s*filament_type\s*=\s*([^;,\n]+)") or get(r"^;\s*filament_type:\s*([^;,\n]+)")
    col = get(r"^;\s*filament_colou?r\s*=\s*(#[0-9a-f]{6})")
    model = get(r"^;\s*printer_model\s*=\s*(.+)$") or get(r"^;\s*printer_settings_id\s*=\s*(.+)$")
    noz = get(r"^;\s*nozzle_temperature\s*=\s*(\d+)") or get(r"^;\s*temperature\s*=\s*(\d+)")
    bed = get(r"^;\s*(?:hot_plate_temp|bed_temperature)\s*=\s*(\d+)")
    return {"secs": secs, "grams": float(g) if g else None, "layers": int(layers) if layers else None,
            "material": mat.upper() if mat else "", "color": col or "#9A8CF0", "printer_model": model,
            "nozzle": int(noz) if noz else None, "bed": int(bed) if bed else None}


def norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())


def match_printer(model: str, printers: list[dict]) -> int | None:
    """Ordnet eine Datei dem Drucker zu, dessen Name im Modelltext steckt (z. B. 'K1 Max' in 'Creality K1 Max')."""
    m = norm(model)
    if not m: return None
    hits = [p["id"] for p in printers if p["kind"] == "fdm" and (norm(p["short"]) and norm(p["short"]) in m or norm(p["name"]) in m or (norm(p["name"]) and m in norm(p["name"])))]
    return hits[0] if len(hits) == 1 else None
