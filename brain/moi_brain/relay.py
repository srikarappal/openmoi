"""The Chrome relay: the openMoi extension connects here and runs page operations in your own Chrome.

The app's calls go out to the extension and wait for its reply. Events come back the other way:
records from pages you browsed yourself plus pages you asked to see as Mine. Everything stays on 127.0.0.1.

Pairing: when you allow an extension in the app, the hub gives it a secret. On every later connection
each side proves it holds that secret for a fresh nonce from the other, so neither another local
program posing as the extension nor one posing as openMoi (while openMoi is closed) gets anywhere.
"""

import hashlib
import hmac
import json
import re
import secrets
import sys
import threading
import time
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any

from websockets.exceptions import ConnectionClosed
from websockets.protocol import State
from websockets.sync.server import Server, ServerConnection, serve

from moi_brain.files import read_json, write_atomic

DEFAULT_PORT = 47321
CALL_TIMEOUT_SECONDS = 30.0
EXTENSION_ORIGIN = "chrome-extension://"
EXTENSION_PROOF = "extension:"
HUB_PROOF = "openmoi:"
NONCE = re.compile(r"[0-9a-f]{32}")
# You clicked Allow while the extension was between connections: its next connection within this long is the one you allowed.
APPROVAL_WINDOW_SECONDS = 120.0

EventHandler = Callable[[dict[str, Any]], None]
ConfigSource = Callable[[], dict[str, Any]]


class RelayError(Exception):
    """Chrome is not connected, or a page operation in Chrome failed."""


class PendingCall:
    def __init__(self) -> None:
        self.done = threading.Event()
        self.result: Any = None
        self.error: str | None = None


def proof(secret: str, label: str, nonce: str) -> str:
    """What the holder of secret answers to nonce; the label keeps the hub's and the extension's answers apart."""
    return hmac.new(bytes.fromhex(secret), f"{label}{nonce}".encode(), hashlib.sha256).hexdigest()


def read_trusted(path: Path) -> dict[str, str]:
    """Paired extensions and their secrets. A file from before pairing secrets (a plain list) pairs nobody: allow again."""
    trusted = read_json(path, {})
    if not isinstance(trusted, dict):
        return {}
    return {key: value for key, value in trusted.items() if isinstance(key, str) and isinstance(value, str)}


def extension_id_of(connection: ServerConnection) -> str | None:
    """The extension id from the Origin header; web pages and other clients get None."""
    origin = connection.request.headers.get("Origin", "") if connection.request else ""
    extension_id = origin.removeprefix(EXTENSION_ORIGIN).strip("/")
    return extension_id if origin.startswith(EXTENSION_ORIGIN) and extension_id.isalnum() else None


class RelayHub:
    def __init__(self, trust_file: Path, on_event: EventHandler, config: ConfigSource, changed: Callable[[], None] | None = None):
        self.changed = changed
        self.trust_file = trust_file
        self.on_event = on_event
        self.config = config
        self.lock = threading.Lock()
        self.send_lock = threading.Lock()
        self.trusted = read_trusted(trust_file)
        self.connection: ServerConnection | None = None
        self.extension_id: str | None = None
        # The connection waiting for you to allow it: (connection, extension id, its nonce for the hub's proof).
        self.candidate: tuple[ServerConnection, str, str] | None = None
        self.allowed_at: dict[str, float] = {}
        # An extension that offered a proof the hub cannot check: paired with an earlier openMoi, it needs Pair again.
        self.unrecognized: str | None = None
        self.pending: dict[str, tuple[ServerConnection, PendingCall]] = {}
        self.server: Server | None = None

    def start(self, port: int = DEFAULT_PORT) -> int:
        """Listen on 127.0.0.1 in a background thread; returns the bound port."""
        self.server = serve(self.handle, "127.0.0.1", port)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        return self.server.socket.getsockname()[1]

    def stop(self) -> None:
        if self.server:
            self.server.shutdown()
            self.server = None

    @property
    def connected(self) -> bool:
        with self.lock:
            return self.connection is not None

    def status(self) -> dict[str, Any]:
        with self.lock:
            return {
                "connected": self.connection is not None,
                "extension_id": self.extension_id,
                "waiting_for_approval": self.candidate[1] if self.candidate else None,
                "unrecognized": self.unrecognized,
                "paired": bool(self.trusted),
            }

    def handle(self, connection: ServerConnection) -> None:
        """Challenge first; the connection only takes calls once the extension proved it is the paired one."""
        extension_id = extension_id_of(connection)
        if extension_id is None:
            connection.close(code=1008, reason="only the openMoi extension may connect")
            return
        challenge = secrets.token_hex(16)
        try:
            self.send(connection, {"type": "challenge", "nonce": challenge})
            for raw in connection:
                self.receive(connection, extension_id, challenge, json.loads(raw))
        except (ConnectionClosed, ValueError):
            pass
        finally:
            self.forget(connection)
            if self.changed:
                self.changed()

    def hello(self, connection: ServerConnection, extension_id: str, challenge: str, message: dict[str, Any]) -> None:
        """A paired extension that answered the challenge is welcomed; anything else waits for you to allow it."""
        nonce = str(message.get("nonce") or "")
        if not NONCE.fullmatch(nonce):
            connection.close(code=1008, reason="bad hello")
            return
        secret = self.trusted.get(extension_id)
        offered = message.get("proof")
        if secret and isinstance(offered, str) and hmac.compare_digest(offered, proof(secret, EXTENSION_PROOF, challenge)):
            self.activate(connection, extension_id, nonce, secret, issued=False)
            return
        with self.lock:
            paired_and_here = self.connection is not None and self.extension_id == extension_id
        if paired_and_here:
            # The paired extension is connected with its secret right now, so one without it is not that extension.
            connection.close(code=1008, reason="that extension is already connected")
            return
        if isinstance(offered, str) and offered:
            # It holds a secret from an earlier pairing that this openMoi does not know: allowing it here could never
            # work, since it keeps the secret it has. It has to forget it first (Pair again in the extension).
            with self.lock:
                self.unrecognized = extension_id
            self.send(connection, {"type": "approval_needed", "extension_id": extension_id})
            return
        allowed_at = self.allowed_at.pop(extension_id, None)
        if secret and allowed_at is not None and time.monotonic() - allowed_at < APPROVAL_WINDOW_SECONDS:
            self.activate(connection, extension_id, nonce, secret, issued=True)
            return
        with self.lock:
            self.candidate = (connection, extension_id, nonce)
            if self.unrecognized == extension_id:
                self.unrecognized = None
        self.send(connection, {"type": "approval_needed", "extension_id": extension_id})

    def activate(self, connection: ServerConnection, extension_id: str, nonce: str, secret: str, issued: bool) -> bool:
        """A new connection replaces the old one; calls sent on the old one will never be answered, so they fail now.

        The welcome carries the hub's proof for the extension's nonce, plus the secret itself on first pairing.
        A connection that closed meanwhile is not made the connected one (it would lock the real one out)."""
        with self.lock:
            if connection.state is not State.OPEN:
                return False
            previous = self.connection
            self.connection = connection
            self.extension_id = extension_id
            self.candidate = None
            if self.unrecognized == extension_id:
                self.unrecognized = None
        if previous is not None and previous is not connection:
            self.fail_calls(previous, "Chrome reconnected before answering")
            previous.close()
        welcome = {"type": "welcome", "proof": proof(secret, HUB_PROOF, nonce), **self.safe_config()}
        if issued:
            welcome["secret"] = secret
        self.send(connection, welcome)
        return True

    def safe_config(self) -> dict[str, Any]:
        """The passive sources for the extension; a broken view file must not leave a connection half set up."""
        try:
            return self.config()
        except Exception as error:
            print(f"relay config failed: {error!r}", file=sys.stderr)
            return {"passive": []}

    def forget(self, connection: ServerConnection) -> None:
        """A closed connection fails every call still waiting on it."""
        with self.lock:
            if self.candidate and self.candidate[0] is connection:
                self.candidate = None
            if self.connection is connection:
                self.connection = None
        self.fail_calls(connection, "Chrome disconnected")

    def fail_calls(self, connection: ServerConnection, reason: str) -> None:
        with self.lock:
            failed = [call_id for call_id, (sent_on, _) in self.pending.items() if sent_on is connection]
            calls = [self.pending.pop(call_id)[1] for call_id in failed]
        for call in calls:
            call.error = reason
            call.done.set()

    def receive(self, connection: ServerConnection, extension_id: str, challenge: str, message: dict[str, Any]) -> None:
        kind = message.get("type")
        if kind == "ping":
            self.send(connection, {"type": "pong"})
            return
        if kind == "hello":
            self.hello(connection, extension_id, challenge, message)
            if self.changed:
                self.changed()
            return
        with self.lock:
            active = connection is self.connection
        if not active:
            return
        if kind == "reply":
            with self.lock:
                entry = self.pending.pop(str(message.get("call_id")), None)
            if entry:
                call = entry[1]
                call.result = message.get("result")
                call.error = message.get("error")
                call.done.set()
        elif kind == "event":
            try:
                self.on_event(message)
            except Exception as error:
                print(f"relay event failed: {error}", file=sys.stderr)

    def send(self, connection: ServerConnection, message: dict[str, Any]) -> None:
        with self.send_lock:
            try:
                connection.send(json.dumps(message))
            except ConnectionClosed:
                pass

    def call(self, op: str, args: dict[str, Any], timeout: float = CALL_TIMEOUT_SECONDS) -> Any:
        """Run one operation in Chrome and wait for its answer."""
        call = PendingCall()
        call_id = uuid.uuid4().hex
        with self.lock:
            connection = self.connection
            if connection is None:
                raise RelayError("Chrome is not connected")
            self.pending[call_id] = (connection, call)
        self.send(connection, {"type": "call", "call_id": call_id, "op": op, "args": args})
        if not call.done.wait(timeout):
            with self.lock:
                self.pending.pop(call_id, None)
            raise RelayError(f"Chrome did not answer {op} within {timeout:g} s")
        if call.error:
            raise RelayError(call.error)
        return call.result

    def trust(self, extension_id: str) -> None:
        """You allowed an extension. One waiting right now gets a new secret and becomes the connected one.
        Otherwise (it is between connections) its next connection is the one you allowed. A second click on a
        connected extension changes nothing, so the secret it holds keeps working."""
        with self.lock:
            candidate = self.candidate if self.candidate and self.candidate[1] == extension_id else None
            if candidate:
                self.candidate = None
            connected = self.connection is not None and self.extension_id == extension_id
        if connected and not candidate:
            return
        secret = secrets.token_hex(32) if candidate or extension_id not in self.trusted else self.trusted[extension_id]
        self.trusted[extension_id] = secret
        write_atomic(self.trust_file, json.dumps(self.trusted, indent=2, sort_keys=True), private=True)
        if not (candidate and self.activate(candidate[0], extension_id, candidate[2], secret, issued=True)):
            self.allowed_at[extension_id] = time.monotonic()
        if self.changed:
            self.changed()

    def push_config(self) -> None:
        """Send the current passive sources to a connected extension."""
        with self.lock:
            connection = self.connection
        if connection is not None:
            self.send(connection, {"type": "config", **self.safe_config()})
