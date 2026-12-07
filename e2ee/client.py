"""A közvetítő szerver elérése a kliens oldaláról (HTTP + JSON, csak a standard könyvtárral)."""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.request

from . import primitives as p
from .account import Account
from .server import canonical
from .x3dh import PreKeyBundle


class ServerError(Exception):
    """A szerver hibát jelzett, vagy nem érhető el."""


class ServerClient:
    def __init__(self, base_url: str, timeout: float = 5.0):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def _call(self, path: str, body: dict | None = None) -> dict:
        data = json.dumps(body).encode("utf-8") if body is not None else None
        request = urllib.request.Request(self.base_url + path, data=data,
                                         headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            try:
                detail = json.loads(exc.read().decode("utf-8")).get("error", str(exc))
            except Exception:
                detail = str(exc)
            raise ServerError(detail) from exc
        except (urllib.error.URLError, OSError) as exc:
            raise ServerError(f"a szerver nem érhető el ({self.base_url}): {exc}") from exc

    def register(self, account: Account) -> int:
        """Feltölti a publikus kulcscsomagot; az egészet aláírjuk az identitáskulccsal."""
        body = account.registration()
        body["sig"] = p.b64(account.sign(canonical(body)))
        return self._call("/register", body)["opks"]

    def fetch_bundle(self, user: str) -> PreKeyBundle:
        return PreKeyBundle.from_dict(self._call(f"/bundle/{user}"))

    def send(self, to: str, message: dict) -> None:
        self._call("/send", {"to": to, "message": message})

    def fetch(self, account: Account) -> tuple[list[dict], int]:
        """Letölti a várakozó üzeneteket. Vissza: (üzenetek, a szerveren maradt OPK-k száma)."""
        ts = int(time.time())
        sig = account.sign(f"fetch|{account.name}|{ts}".encode())
        reply = self._call("/fetch", {"user": account.name, "ts": ts, "sig": p.b64(sig)})
        return reply["messages"], reply["opks"]

    def status(self) -> dict:
        return self._call("/status")
