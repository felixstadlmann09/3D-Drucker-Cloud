"""Elegoo (und andere CBD-Systeme) über SDCP V3.0.0: WebSocket auf Port 3030, Datei-Upload per HTTP auf demselben Port.

Gebaut nach der öffentlichen Spezifikation (cbd-tech/SDCP-Smart-Device-Control-Protocol-V3.0.0) und gegen einen
nachgebauten Drucker getestet. NICHT an einem echten Elegoo getestet. Nur Befehle, die in der Spezifikation stehen:
Status (0), Start (128), Pause (129), Stopp (130), Fortsetzen (131), Dateiliste (258). Temperatur, Lüfter und
Geschwindigkeit setzen kennt die Spezifikation nicht, sie sind hier bewusst nicht eingebaut."""
import asyncio
import hashlib
import json
import time
import uuid

import httpx
from websockets.asyncio.client import connect

from .base import Adapter, AdapterError, Status, base_url

PORT = 3030
CHUNK = 1024 * 1024  # laut Spezifikation 1 MB je Paket
_START_ACK = {1: "Der Drucker ist beschäftigt.", 2: "Datei nicht auf dem Drucker gefunden.", 3: "Prüfsumme der Datei falsch.",
              4: "Der Drucker konnte die Datei nicht lesen.", 5: "Auflösung der Datei passt nicht zum Drucker.",
              6: "Dateiformat unbekannt.", 7: "Druckermodell unbekannt."}
# Resin-Zustände laut Spezifikation (PrintInfo.Status). Die Spezifikation beschreibt Resin-Drucker.
_RESIN = {0: "idle", 1: "printing", 2: "printing", 3: "printing", 4: "printing", 5: "paused", 6: "paused",
          7: "cancelled", 8: "cancelled", 9: "done", 10: "heating"}
# Filament-Drucker (Centauri Carbon): Werte aus Beobachtungen der Community, nicht aus der Spezifikation.
_FDM = {0: "idle", 5: "paused", 8: "heating", 9: "heating", 10: "paused", 13: "printing", 20: "printing"}


class SDCP(Adapter):
    label = "Elegoo (Netzwerk, SDCP)"

    def __init__(self, printer):
        super().__init__(printer)
        self.mid = ""

    def _http(self):
        return base_url(self.p["addr"], PORT)

    def _ws(self):
        return "ws" + self._http()[4:] + "/websocket"

    async def _talk(self, cmds, want_status=False, want_attrs=False, timeout=8):
        """Öffnet eine Verbindung, schickt die Befehle und sammelt die Antworten. Rückgabe: (antworten je Cmd, Status, Attribute)."""
        pending: dict[str, int] = {}
        out: dict[int, dict] = {}
        got = {"status": None, "attrs": None}

        def frame(cmd, data):
            rid = uuid.uuid4().hex
            pending[rid] = cmd
            return json.dumps({"Id": "", "Data": {"Cmd": cmd, "Data": data, "RequestID": rid, "MainboardID": self.mid,
                                                  "TimeStamp": int(time.time() * 1000), "From": 0},
                               "Topic": f"sdcp/request/{self.mid}"})

        def take(raw):
            try:
                m = json.loads(raw)
            except (TypeError, ValueError):
                return  # z. B. "pong"
            if not isinstance(m, dict):
                return
            d = m.get("Data") if isinstance(m.get("Data"), dict) else {}
            mid = m.get("MainboardID") or d.get("MainboardID")
            if mid and not self.mid:
                self.mid = str(mid)
            if isinstance(m.get("Status"), dict):
                got["status"] = m["Status"]
            if isinstance(m.get("Attributes"), dict):
                got["attrs"] = m["Attributes"]
            rid = d.get("RequestID")
            if rid in pending:
                out[pending.pop(rid)] = d.get("Data") if isinstance(d.get("Data"), dict) else {}

        def done():
            return not pending and (not want_status or got["status"] is not None) and (not want_attrs or got["attrs"] is not None)

        try:
            async with asyncio.timeout(timeout):
                async with connect(self._ws(), open_timeout=5, max_size=2**22) as ws:
                    first = list(cmds)
                    if want_status:
                        first.insert(0, (0, {}))
                    if want_attrs:
                        first.append((1, {}))
                    if not self.mid:  # erst die MainboardID aus der ersten Antwort lernen
                        await ws.send(frame(*first[0]))
                        take(await ws.recv())
                        first = first[1:]
                    for c in first:
                        await ws.send(frame(*c))
                    while not done():
                        take(await ws.recv())
        except TimeoutError as e:
            raise AdapterError("Drucker antwortet nicht (SDCP, Zeitüberschreitung).") from e
        except (OSError, ValueError) as e:
            raise AdapterError(f"Drucker nicht erreichbar ({type(e).__name__}).") from e
        except Exception as e:  # websockets-Fehler (Handshake, Verbindung getrennt)
            raise AdapterError(f"Drucker nicht erreichbar ({type(e).__name__}).") from e
        return out, got["status"], got["attrs"]

    async def _cmd(self, cmd, data=None):
        out, _, _ = await self._talk([(cmd, data or {})])
        return out.get(cmd, {})

    @staticmethod
    def _check(resp, errors=None):
        ack = resp.get("Ack", 0)
        if ack:
            raise AdapterError((errors or {}).get(ack) or f"Drucker lehnt ab (Code {ack}).")

    async def identify(self):
        _, st, at = await self._talk([], want_attrs=True)
        return json.dumps(at or {}, ensure_ascii=False)

    async def status(self):
        _, s, _ = await self._talk([], want_status=True)
        s = s or {}
        pi = s.get("PrintInfo") or {}
        fdm = "TempOfNozzle" in s
        code = pi.get("Status")
        state = (_FDM if fdm else _RESIN).get(code, "unknown") if code is not None else "unknown"
        msg = "" if state != "unknown" else f"Unbekannter Statuscode {code}"
        if pi.get("ErrorNumber"):
            state, msg = "error", f"Fehlercode {pi['ErrorNumber']}"
        layers, layer = int(pi.get("TotalLayer") or 0), int(pi.get("CurrentLayer") or 0)
        if layers:
            prog = layer / layers
        elif pi.get("TotalTicks"):
            prog = float(pi.get("CurrentTicks") or 0) / float(pi["TotalTicks"])
        else:
            prog = float(pi.get("Progress") or 0) / 100
        if state == "done":
            prog = 1.0
        fan = (s.get("CurrentFanSpeed") or {}).get("ModelFan") or 0
        return Status(state=state, file=pi.get("Filename") or "", progress=max(0.0, min(1.0, prog)),
                      nozzle=float(s.get("TempOfNozzle") or 0), nozzle_target=float(s.get("TempTargetNozzle") or 0),
                      bed=float(s.get("TempOfHotbed") if fdm else s.get("TempOfBox") or 0),
                      bed_target=float(s.get("TempTargetHotbed") if fdm else s.get("TempTargetBox") or 0),
                      fan=int(fan), layer=layer, layers=layers, message=msg)

    async def datei_hochladen(self, filename, path):
        """Upload nach Spezifikation: POST /uploadFile/upload, Pakete zu 1 MB mit Offset, gleiche Uuid, MD5 der ganzen Datei."""
        md5 = hashlib.md5()
        size = 0
        with open(path, "rb") as fh:
            while b := fh.read(CHUNK):
                md5.update(b)
                size += len(b)
        if not size:
            raise AdapterError("Die Datei ist leer.")
        uid, offset = uuid.uuid4().hex, 0
        try:
            async with httpx.AsyncClient(timeout=120) as c:
                with open(path, "rb") as fh:
                    while chunk := fh.read(CHUNK):
                        r = await c.post(self._http() + "/uploadFile/upload", data={
                            "S-File-MD5": md5.hexdigest(), "Check": "1", "Offset": str(offset), "Uuid": uid, "TotalSize": str(size)},
                            files={"File": (filename, chunk, "application/octet-stream")})
                        ok = False
                        try:
                            ok = bool(r.json().get("success"))
                        except ValueError:
                            pass
                        if r.status_code >= 400 or not ok:
                            raise AdapterError(f"Drucker lehnt den Upload ab ({r.status_code}): {r.text[:120]}")
                        offset += len(chunk)
        except httpx.HTTPError as e:
            raise AdapterError(f"Upload fehlgeschlagen ({type(e).__name__}).") from e

    async def _remote_name(self, filename):
        """Der Drucker nennt Dateien mit Pfad (z. B. /local/x.gcode). Wir nehmen den Namen aus seiner Liste, sonst den eigenen."""
        try:
            for url in ("/local", "/usb"):
                for it in (await self._cmd(258, {"Url": url})).get("FileList") or []:
                    n = str(it.get("name", ""))
                    if it.get("type") == 1 and n.rsplit("/", 1)[-1] == filename:
                        return n
        except AdapterError:
            pass
        return filename

    async def start(self, filename, path):
        await self.datei_hochladen(filename, path)
        self._check(await self._cmd(128, {"Filename": await self._remote_name(filename), "StartLayer": 0}), _START_ACK)

    async def pause(self): self._check(await self._cmd(129))
    async def abbrechen(self): self._check(await self._cmd(130))
    async def fortsetzen(self): self._check(await self._cmd(131))

    async def temperatur_setzen(self, nozzle=None, bed=None):
        raise AdapterError("Temperatur setzen kennt SDCP nicht. Bitte am Drucker einstellen.")
