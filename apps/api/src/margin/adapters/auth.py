import os
import re
import time
from collections import OrderedDict, deque
from threading import Lock

import firebase_admin
from firebase_admin import auth, credentials
from google.auth.credentials import AnonymousCredentials

from margin.adapters.config import local
from margin.application.errors import Problem


class EmulatorCredentials(credentials.Base):  # type: ignore[misc]
    def get_credential(self) -> AnonymousCredentials:
        return AnonymousCredentials()  # type: ignore[no-untyped-call]


def firebase() -> dict[str, str]:
    project = os.environ["FIREBASE_PROJECT_ID"]
    key = os.environ["FIREBASE_WEB_API_KEY"]
    emulator = os.getenv("FIREBASE_AUTH_EMULATOR_HOST", "")
    if local():
        if not project.startswith("demo-") or emulator != "127.0.0.1:9099":
            raise ValueError("Local mode requires demo Firebase emulator")
        cred = EmulatorCredentials()
    else:
        if (
            any("EMULATOR" in name or "TEST_AUTH" in name for name in os.environ)
            or not re.fullmatch("[a-z][a-z0-9-]{4,28}[a-z0-9]", project)
            or project.startswith("demo-")
            or not re.fullmatch(r"AIza[\w-]{35}", key)
        ):
            raise ValueError("Invalid Firebase deployment configuration")
        cred = credentials.ApplicationDefault()
        cred.get_credential()
    firebase_admin.initialize_app(cred, options={"projectId": project})
    return {
        "projectId": project,
        "apiKey": key,
        "authDomain": project + ".firebaseapp.com",
        "emulator": emulator,
    }


_lock = Lock()
_windows: OrderedDict[str, deque[float]] = OrderedDict()


def verify(header: str) -> str:
    try:
        if not header.startswith("Bearer ") or len(header) > 8192:
            raise ValueError
        claims = auth.verify_id_token(header[7:], check_revoked=True)
        uid = str(claims["uid"])
        if (
            not uid
            or len(uid) > 128
            or (not local() and claims["firebase"]["sign_in_provider"] != "google.com")
        ):
            raise ValueError
    except Exception as exc:
        raise Problem(401, "Session expired. Sign in again.") from exc
    with _lock:
        now = time.monotonic()
        window = _windows.setdefault(uid, deque())
        _windows.move_to_end(uid)
        if len(_windows) > 4096:
            _windows.popitem(last=False)
        while window and window[0] < now - 60:
            window.popleft()
        if len(window) >= 180:
            raise Problem(429, "Too many requests. Try again in a minute.")
        window.append(now)
    return uid
