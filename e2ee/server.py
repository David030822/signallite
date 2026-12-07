"""Nem megbízható közvetítő szerver.

A szerver két dolgot csinál:
    1. kulcscsomagokat tárol és ad ki (minden kérésre legfeljebb egy OPK-t, amit rögtön töröl),
    2. üzeneteket tárol a címzettnek, amíg az le nem tölti őket (store-and-forward).

Amit a szerver lát: ki kinek küld, mikor, mekkora üzenetet (metaadat), a publikus kulcsokat és a
rejtjelezett szöveget. Amit nem lát: az üzenetek tartalmát és bármilyen privát kulcsot.
A kapcsolat szándékosan sima HTTP: a tartalmat a végpontok közötti titkosítás védi, nem a csatorna.

Indítás:  python -m e2ee.server --port 8080
"""
from __future__ import annotations

import argparse
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import primitives as p
from .x3dh import PreKeyBundle, verify_bundle

MAX_BODY = 256 * 1024
FETCH_WINDOW = 120          # másodperc: ennyi ideig érvényes egy aláírt letöltési kérés


def canonical(data: dict) -> bytes:
    """Rögzített JSON alak, hogy az aláíró és az ellenőrző ugyanazokat a bájtokat lássa."""
    return json.dumps(data, sort_keys=True, separators=(",", ":")).encode("utf-8")


class RelayState:
    def __init__(self, verbose: bool = True):
        self.lock = threading.Lock()
        self.users: dict[str, dict] = {}        # név -> publikus kulcsok + megmaradt OPK-k
        self.queues: dict[str, list] = {}       # név -> várakozó (rejtjelezett) üzenetek
        self.seen: list[dict] = []              # amit a szerver "látott" (a demóhoz)
        self.verbose = verbose

    def log(self, text: str) -> None:
        if self.verbose:
            print(f"[szerver] {text}", flush=True)

    # -- regisztráció és prekey-k --------------------------------------------
    def register(self, body: dict) -> tuple[int, dict]:
        signature = p.unb64(body.pop("sig"))
        user, ik_sig = body["user"], p.unb64(body["ik_sig"])
        if not p.verify(ik_sig, signature, canonical(body)):
            return 400, {"error": "érvénytelen aláírás a regisztráción"}
        bundle = PreKeyBundle(p.unb64(body["ik_dh"]), ik_sig, body["spk_id"],
                              p.unb64(body["spk"]), p.unb64(body["spk_sig"]))
        if not verify_bundle(bundle):
            return 400, {"error": "érvénytelen SPK aláírás"}
        with self.lock:
            known = self.users.get(user)
            if known and (known["ik_sig"], known["ik_dh"]) != (body["ik_sig"], body["ik_dh"]):
                return 409, {"error": "ez a név már foglalt egy másik identitáskulccsal"}
            if known is None:
                known = {k: body[k] for k in ("ik_dh", "ik_sig", "spk_id", "spk", "spk_sig")}
                known.update(opks={}, opk_high=-1)
                self.users[user] = known
                self.queues.setdefault(user, [])
            else:                                # meglévő fiók: az SPK frissülhet, az identitás nem
                known.update(spk_id=body["spk_id"], spk=body["spk"], spk_sig=body["spk_sig"])
            # Csak a még nem látott (nagyobb sorszámú) OPK-kat vesszük fel. Egy korábban már kiadott
            # OPK így nem kerülhet vissza a készletbe, tehát kétszer nem adjuk ki ugyanazt.
            for o in sorted(body["opks"], key=lambda o: o["id"]):
                if o["id"] > known["opk_high"]:
                    known["opks"][o["id"]] = o["key"]
                    known["opk_high"] = o["id"]
            left = len(self.users[user]["opks"])
        self.log(f"regisztráció: {user} | IK={p.short(bundle.ik_dh)} | {left} db OPK a szerveren")
        return 200, {"ok": True, "opks": left}

    def bundle(self, user: str) -> tuple[int, dict]:
        with self.lock:
            record = self.users.get(user)
            if record is None:
                return 404, {"error": f"nincs ilyen felhasználó: {user}"}
            out = {k: record[k] for k in ("ik_dh", "ik_sig", "spk_id", "spk", "spk_sig")}
            out["opk_id"], out["opk"] = None, None
            if record["opks"]:
                opk_id = next(iter(record["opks"]))
                out["opk_id"], out["opk"] = opk_id, record["opks"].pop(opk_id)   # kiadjuk és töröljük
            left = len(record["opks"])
        self.log(f"kulcscsomag kiadva: {user} | OPK={'#' + str(out['opk_id']) if out['opk'] else 'elfogyott'} | maradt {left}")
        return 200, out

    # -- üzenetek ----------------------------------------------------------------
    def send(self, body: dict) -> tuple[int, dict]:
        to, message = body["to"], body["message"]
        with self.lock:
            if to not in self.queues:
                return 404, {"error": f"nincs ilyen címzett: {to}"}
            self.queues[to].append(message)
            record = {"from": message.get("from"), "to": to, "type": message.get("type"),
                      "bytes": len(p.unb64(message["ct"])), "ct": message["ct"]}
            self.seen.append(record)
        self.log(f"üzenet: {record['from']} → {to} | típus={record['type']} | "
                 f"{record['bytes']} bájt rejtjelezve | ct={message['ct'][:24]}…  (a tartalmat nem ismerem)")
        return 200, {"ok": True}

    def fetch(self, body: dict) -> tuple[int, dict]:
        user, ts = body["user"], int(body["ts"])
        with self.lock:
            record = self.users.get(user)
            if record is None:
                return 404, {"error": f"nincs ilyen felhasználó: {user}"}
            if abs(time.time() - ts) > FETCH_WINDOW:
                return 403, {"error": "lejárt kérés"}
            if not p.verify(p.unb64(record["ik_sig"]), p.unb64(body["sig"]), f"fetch|{user}|{ts}".encode()):
                return 403, {"error": "érvénytelen aláírás: csak a fiók tulajdonosa töltheti le az üzeneteit"}
            messages, self.queues[user] = self.queues[user], []
            left = len(record["opks"])
        if messages:
            self.log(f"letöltés: {user} elvitt {len(messages)} üzenetet, a szerverről törölve")
        return 200, {"messages": messages, "opks": left}

    def status(self) -> tuple[int, dict]:
        with self.lock:
            return 200, {
                "users": {u: {"opks": len(r["opks"]), "queued": len(self.queues[u])} for u, r in self.users.items()},
                "seen": self.seen[-50:],
            }


def make_handler(state: RelayState):
    class Handler(BaseHTTPRequestHandler):
        def _reply(self, code: int, data: dict) -> None:
            body = json.dumps(data).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _body(self) -> dict:
            length = int(self.headers.get("Content-Length", "0"))
            if length > MAX_BODY:
                raise ValueError("túl nagy kérés")
            return json.loads(self.rfile.read(length).decode("utf-8"))

        def do_GET(self):
            try:
                if self.path.startswith("/bundle/"):
                    self._reply(*state.bundle(self.path[len("/bundle/"):]))
                elif self.path == "/status":
                    self._reply(*state.status())
                else:
                    self._reply(404, {"error": "ismeretlen útvonal"})
            except Exception as exc:
                self._reply(400, {"error": f"hibás kérés: {exc}"})

        def do_POST(self):
            routes = {"/register": state.register, "/send": state.send, "/fetch": state.fetch}
            try:
                handler = routes.get(self.path)
                if handler is None:
                    self._reply(404, {"error": "ismeretlen útvonal"})
                else:
                    self._reply(*handler(self._body()))
            except Exception as exc:              # hibás JSON, hiányzó mező stb.
                self._reply(400, {"error": f"hibás kérés: {exc}"})

        def log_message(self, *args):             # a saját, beszédesebb naplónkat használjuk
            pass

    return Handler


def serve(host: str = "127.0.0.1", port: int = 8080, verbose: bool = True) -> tuple[ThreadingHTTPServer, RelayState]:
    state = RelayState(verbose)
    httpd = ThreadingHTTPServer((host, port), make_handler(state))
    return httpd, state


def main() -> None:
    parser = argparse.ArgumentParser(description="Nem megbízható közvetítő szerver az E2EE demóhoz")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8080)
    args = parser.parse_args()
    httpd, state = serve(args.host, args.port)
    state.log(f"figyelek: http://{args.host}:{args.port}  (csak publikus kulcsokat és rejtjelezett üzeneteket tárolok)")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        state.log("leállítva")


if __name__ == "__main__":
    main()
