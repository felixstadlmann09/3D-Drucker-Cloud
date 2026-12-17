"""3D-Vorschau: liest die Außenwände aus dem G-Code und liefert wenige, vereinfachte Schichten für die Oberfläche."""
import json
import math
import re

MAX_LAYERS = 110       # mehr Schichten braucht die Vorschau nicht
MAX_POINTS = 60_000    # Obergrenze für die Größe der Antwort
_TYPE = re.compile(r";\s*TYPE:(.*)", re.I)
_OUTER = re.compile(r"outer|external", re.I)
_E = re.compile(r"E(-?[\d.]+)")


def _simplify(layers: list[dict]) -> None:
    """Lässt Punkte weg, die dichter als 'd' beieinander liegen, bis die Gesamtzahl klein genug ist."""
    d = 0.3
    for _ in range(12):
        total = 0
        for l in layers:
            new = []
            for loop in l["raw"]:
                out = [loop[0]]
                for p in loop[1:-1]:
                    if math.hypot(p[0] - out[-1][0], p[1] - out[-1][1]) >= d:
                        out.append(p)
                out.append(loop[-1])
                if len(out) >= 2:
                    new.append([[round(x, 1), round(y, 1)] for x, y in out])
            l["loops"] = new
            total += sum(len(x) for x in new)
        if total <= MAX_POINTS:
            return
        d *= 1.6


def build(path: str) -> dict | None:
    """Gibt None zurück, wenn sich aus der Datei keine Druckwege lesen lassen."""
    with open(path, "rb") as fh:
        head = fh.read(2_000_000).decode("utf-8", "ignore")
    typed = bool(re.search(r";\s*TYPE:", head, re.I))
    rel = bool(re.search(r"^M83", head, re.M))
    x = y = z = e = 0.0
    outer = not typed
    cur = None
    by: dict[float, list] = {}
    with open(path, "r", errors="ignore") as fh:
        for line in fh:
            c = line[:1]
            if c == ";":
                m = _TYPE.match(line)
                if m:
                    outer = bool(_OUTER.search(m.group(1)))
                    cur = None
                continue
            if line.startswith("G92"):
                m = _E.search(line)
                if m:
                    e = float(m.group(1))
                continue
            if len(line) < 3 or line[0] != "G" or line[1] not in "0123" or line[2] not in " \t":
                continue
            nx, ny, nz, ne = x, y, z, None
            for t in line.split(";", 1)[0].split()[1:]:
                try:
                    v = float(t[1:])
                except ValueError:
                    continue
                k = t[0]
                if k == "X": nx = v
                elif k == "Y": ny = v
                elif k == "Z": nz = v
                elif k == "E": ne = v
            moved = nx != x or ny != y
            ext = ne is not None and ((ne > 0) if rel else (ne > e)) and moved
            if ne is not None and not rel:
                e = ne
            if ext and outer:
                if cur is None:
                    cur = [[x, y]]
                    by.setdefault(round(nz, 2), []).append(cur)
                cur.append([nx, ny])
            elif moved or nz != z:
                cur = None
            x, y, z = nx, ny, nz
    zs = sorted(by)
    if len(zs) < 2:
        return None
    step = max(1.0, len(zs) / MAX_LAYERS)
    picked = [zs[int(i)] for i in _frange(0, len(zs), step)]
    layers = [{"z": k, "raw": [lp for lp in by[k] if len(lp) >= 2]} for k in picked]
    layers = [l for l in layers if l["raw"]]
    if len(layers) < 2:
        return None
    _simplify(layers)
    xs = [p[0] for l in layers for lp in l["loops"] for p in lp]
    ys = [p[1] for l in layers for lp in l["loops"] for p in lp]
    if not xs:
        return None
    return {"layers": [{"z": l["z"], "loops": l["loops"]} for l in layers], "closed": typed,
            "cx": round((min(xs) + max(xs)) / 2, 1), "cy": round((min(ys) + max(ys)) / 2, 1),
            "diag": round(math.hypot(max(xs) - min(xs), max(ys) - min(ys)), 1), "h": layers[-1]["z"], "count": len(zs)}


def _frange(a, b, s):
    v = a
    while v < b:
        yield v
        v += s


def cached(path: str) -> dict | None:
    """Liest die Vorschau aus dem Zwischenspeicher oder erstellt sie einmalig."""
    cache = path + ".preview.json"
    try:
        with open(cache) as fh:
            return json.load(fh) or None
    except (OSError, ValueError):
        pass
    res = build(path)
    with open(cache, "w") as fh:
        json.dump(res, fh, separators=(",", ":"))
    return res
