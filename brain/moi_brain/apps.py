"""Apps on this Mac (L8), read through moi_mac_helper, never clicked or typed into.

The helper answers one command per run with JSON. Calendar comes through EventKit; Mail and Notes through Apple Events
(JXA); Files from folders a view opts into. Each needs its own macOS permission, asked only when you say /allow, one
at a time; a source whose permission is missing reads nothing and its view says how to allow it. Nothing here writes
to an app.

Mail gives three sources: newsletters (messages with a List-Unsubscribe header) to read, order confirmations, which
count as your own shopping history like an export. The third is the inbox: everything else, the mail written to you, which
needs a yes of its own (/allow inbox).
"""

import json
import os
import re
import signal
import subprocess
from datetime import datetime, time, timedelta
from pathlib import Path
from typing import Any, Literal
from urllib.parse import quote, urlparse

from moi_brain.compile import AppName, AppRef
from moi_brain.config import REPO_DIR
from moi_brain.items import is_private_host
from moi_brain.shop import parse_price

Capability = Literal["calendar", "mail", "notes", "files", "inbox"]
MailKind = Literal["newsletters", "orders", "inbox"]
HELPER_TIMEOUT = 30
# Mail is asked for a few messages at a time, newest first, so the first show within seconds: the first call is
# small, later ones larger, each with a few seconds for Mail to find the words of those messages.
MAIL_FIRST = 4
MAIL_BATCH = 12
MAIL_BUDGET_MS = 8_000
MAIL_TIMEOUT = 45
# A macOS permission prompt waits for you; asking gets this long.
REQUEST_TIMEOUT = 300
# A person takes a while to find the key or type a password.
OWNER_TIMEOUT = 120
SECOND_LEVEL = {"co", "com", "org", "net", "ac", "gov", "edu"}
DEFAULT_HELPER = REPO_DIR / "helper" / "build" / "moi_mac_helper"
MAIL_DAYS = 14
ORDER_DAYS = 90
MAX_FILE_TEXT = 4000
TEXT_FILES = (".txt", ".md", ".markdown")
LINK = re.compile(r"https://[^\s<>\"')\]]+")
# An order confirmation's subject, written so Python and the helper's JavaScript read it the same way.
ORDER_PATTERN = r"\border\s*#\s*\w|\border (confirm|number|received|placed)|\byour order (has|is|was|of|from|#)|\byour (package|shipment|item|items|order) (has|have) (shipped|been shipped)|\byour receipt\b|\bpurchase confirm"
ORDER_SUBJECT = re.compile(ORDER_PATTERN, re.IGNORECASE)
# A reply, a forward, or a store asking you to finish buying is no order.
NOT_ORDER = re.compile(r"^\s*(re|fwd?|aw)\s*:|\bcomplete your order\b|\bsave \d+\s*%|% off\b|\bstill in your cart\b|\bforgot something\b", re.IGNORECASE)
# The text a newsletter's web copy link usually has nearby; the first link is the fallback.
WEB_COPY = re.compile(r"(view (it |this )?(in|on) (your |a )?(web )?browser|view online|read online|web version)", re.IGNORECASE)
WHY = {
    "calendar": "to show today's meetings in your views. It reads events only and never changes them.",
    "mail": "to read newsletters and order confirmations from your inbox. It reads messages only and never sends or moves one.",
    "notes": "to show your notes in a view. It reads them only and never changes them.",
    "files": "to show the files in the folders your views name. It reads them only and never changes them.",
    "inbox": "to show the mail people wrote to you in the views that name it. It reads messages only and never sends, moves or deletes one. "
    "What a hosted model may see of them follows /model privacy.",
}


class AppError(Exception):
    """The helper could not read an app: no permission yet, the app or helper unavailable, or a bad request."""

    def __init__(self, kind: str, message: str):
        super().__init__(message)
        self.kind = kind


def helper_path() -> Path:
    return Path(os.environ.get("MOI_MAC_HELPER", DEFAULT_HELPER)).expanduser()


def app_url(app: AppName, native_id: str) -> str:
    return f"moi-app://{app}/{quote(native_id, safe='')[:600]}"


class MacHelper:
    """Runs the helper, one command per call."""

    def __init__(self, path: Path | None = None):
        self.path = path or helper_path()

    def run(self, command: str, args: dict[str, Any], timeout: float = HELPER_TIMEOUT) -> Any:
        """One command; a helper that does not answer in time is stopped with everything it started (a script it ran
        for Mail included), so nothing it began lives on."""
        if not self.path.exists():
            raise AppError("unavailable", "the Mac helper is not built yet: run helper/build.sh")
        try:
            process = subprocess.Popen([str(self.path), command], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, start_new_session=True)
        except OSError as error:
            raise AppError("unavailable", f"the Mac helper could not start: {error}") from error
        try:
            stdout, _ = process.communicate(json.dumps(args), timeout=timeout)
        except subprocess.TimeoutExpired as error:
            os.killpg(process.pid, signal.SIGKILL)
            process.communicate()
            raise AppError("unavailable", f"the Mac helper did not answer in {int(timeout)} s") from error
        try:
            reply = json.loads(stdout)
        except ValueError as error:
            raise AppError("unavailable", f"the Mac helper answered something that is not JSON: {stdout[:200]}") from error
        if not isinstance(reply, dict) or not reply.get("ok"):
            raise AppError(str(reply.get("kind", "unavailable")) if isinstance(reply, dict) else "unavailable", str(reply.get("error", "")) if isinstance(reply, dict) else "")
        return reply.get("data")

    def status(self) -> dict[str, str]:
        found = self.run("status", {})
        return {str(name): str(value) for name, value in found.items()} if isinstance(found, dict) else {}

    def owner_can(self) -> bool:
        """Whether this Mac can be asked for its owner here (Touch ID or its password); nothing is shown. A helper
        built before it learned to ask, or none at all, cannot."""
        try:
            found = self.run("owner", {"check": True})
        except AppError:
            return False
        return bool(found.get("can")) if isinstance(found, dict) else False

    def owner_ask(self, reason: str) -> bool:
        """Asks macOS for this Mac's owner in the system's own dialog: Touch ID, an Apple Watch or the password. The
        answer is only yes or no; openMoi never sees a password."""
        found = self.run("owner", {"reason": reason}, OWNER_TIMEOUT)
        return bool(found.get("owner")) if isinstance(found, dict) else False

    def allow(self, capability: Capability) -> str:
        found = self.run("request", {"capability": capability}, REQUEST_TIMEOUT)
        return str(found.get(capability, "unavailable")) if isinstance(found, dict) else "unavailable"


def local_when(start: datetime, end: datetime, all_day: bool) -> str:
    """When an event is, as your clock shows it: "10:00 to 10:30", or "all day"."""
    if all_day:
        return "all day"
    return f"{start.astimezone():%H:%M} to {end.astimezone():%H:%M}"


def start_of_day(moment: datetime) -> datetime:
    """Midnight of a moment's local day, with that midnight's own offset (right on the days clocks change)."""
    return datetime.combine(moment.astimezone().date(), time()).astimezone()


def calendar_records(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Each occurrence as its own item, known by its event and start, so a recurring meeting shows every day and a
    moved one leaves its old time behind; attendees without you."""
    records = []
    for event in events:
        if not event.get("id") or not event.get("start") or not event.get("end"):
            continue
        start, end = datetime.fromisoformat(event["start"]), datetime.fromisoformat(event["end"])
        attendees = [person for person in event.get("attendees", []) if isinstance(person, dict) and not person.get("me")]
        native_id = f"{event['id']}@{start.isoformat()}"
        records.append({
            "native_id": native_id,
            "url": app_url("calendar", native_id),
            "title": event.get("title") or "Busy",
            "text": " ".join(part for part in (event.get("location", ""), event.get("notes", "")[:500]) if part),
            "published_at": start.isoformat(),
            "kind": "post",
            "extra.when": local_when(start, end, bool(event.get("all_day"))),
            "extra.end": end.isoformat(),
            "extra.location": event.get("location", ""),
            "extra.calendar": event.get("calendar", ""),
            "extra.attendees": json.dumps([{"name": person.get("name", ""), "email": person.get("email", "")} for person in attendees]) if attendees else "",
        })
    return records


def sender_parts(sender: str) -> tuple[str, str]:
    """("Name", "address") from "Name <address>" or a bare address."""
    match = re.match(r"\s*\"?([^\"<]*)\"?\s*<([^>]+)>", sender)
    if match:
        return match.group(1).strip(), match.group(2).strip().lower()
    return "", sender.strip().lower()


def registrable(host: str) -> str:
    """The part of a host its owner registered: batteryweekly.example of news.batteryweekly.example, shop.co.uk."""
    labels = host.lower().strip(".").split(".")
    keep = 3 if len(labels) >= 3 and labels[-2] in SECOND_LEVEL else 2
    return ".".join(labels[-keep:])


def web_copy(body: str, sender_domain: str) -> str | None:
    """A newsletter's web copy, or an order's page, only on the sender's own site and never on a private address:
    the link after "view in browser", else the first such link; a mail cannot point its card anywhere else."""
    own = registrable(sender_domain) if sender_domain else ""
    marker = WEB_COPY.search(body)
    links = [match.group(0) for match in LINK.finditer(body, marker.end())] if marker else []
    for link in [*links, *(match.group(0) for match in LINK.finditer(body))]:
        host = (urlparse(link).hostname or "").lower()
        if own and host and registrable(host) == own and not is_private_host(host):
            return link
    return None


def is_order(subject: str, body: str) -> bool:
    """An order confirmation: its subject says so, it is no reply, forward or nudge to finish buying, and it names a
    price."""
    return bool(ORDER_SUBJECT.search(subject)) and not NOT_ORDER.search(subject) and parse_price(body) is not None


def mail_kind(message: dict[str, Any]) -> MailKind:
    """Every message is one of three: an order confirmation, a newsletter (it carries a List-Unsubscribe header) or,
    failing both, mail written to you."""
    if is_order(message.get("subject") or "", message.get("body") or ""):
        return "orders"
    return "newsletters" if message.get("unsubscribe") else "inbox"


def mail_records(messages: list[dict[str, Any]], what: MailKind) -> list[dict[str, Any]]:
    """The messages of one kind: newsletters as articles, order confirmations as products, the inbox as posts. A
    newsletter or an order may have a page of its sender's to open; mail written to you stays in Mail."""
    records = []
    for message in messages:
        if not message.get("id") or mail_kind(message) != what:
            continue
        subject, body = message.get("subject") or "", message.get("body") or ""
        name, address = sender_parts(message.get("sender") or "")
        price = parse_price(body)
        records.append({
            "native_id": message["id"],
            "url": (None if what == "inbox" else web_copy(body, address.rpartition("@")[2])) or app_url("mail", message["id"]),
            "title": subject,
            "text": body,
            "author_name": name or address,
            "author_handle": address,
            "published_at": message.get("date"),
            "kind": {"orders": "product", "newsletters": "article", "inbox": "post"}[what],
            "extra.site": address.rpartition("@")[2],
            "extra.price_text": price.text() if what == "orders" and price else "",
        })
    return records


def notes_records(notes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {"native_id": note["id"], "url": app_url("notes", note["id"]), "title": note.get("title", ""), "text": note.get("body", ""), "published_at": note.get("modified"), "kind": "article"}
        for note in notes
        if note.get("id")
    ]


def file_text(path: Path) -> str:
    if path.suffix.lower() not in TEXT_FILES:
        return ""
    try:
        with path.open(encoding="utf-8", errors="replace") as handle:
            return handle.read(MAX_FILE_TEXT)
    except OSError:
        return ""


def file_records(files: list[dict[str, Any]], folders: list[str]) -> list[dict[str, Any]]:
    """Files from opted in folders (only those, whatever the helper said), with the text of plain text files."""
    records = []
    for entry in files:
        path = Path(str(entry.get("path", "")))
        if not any(path.is_relative_to(folder) for folder in folders):
            continue
        records.append({
            "native_id": str(path),
            "url": app_url("files", str(path)),
            "title": path.name,
            "text": file_text(path),
            "published_at": entry.get("modified"),
            "kind": "link",
            "extra.folder": str(path.parent),
        })
    return records


def mail_kind_of(ref: AppRef) -> MailKind:
    return "orders" if ref.what == "orders" else "inbox" if ref.what == "inbox" else "newsletters"


def mail_batch(helper: MacHelper, what: MailKind, now: datetime, known: list[str], limit: int) -> tuple[list[dict[str, Any]], list[str], bool]:
    """The newest messages of one kind that openMoi does not know yet, at most limit of them: the messages with
    their words, the ids of those passed over as another kind of mail and whether there are more to ask for."""
    since = now - timedelta(days=ORDER_DAYS if what == "orders" else MAIL_DAYS)
    asked = {"since": since.isoformat(timespec="seconds"), "limit": limit, "mode": what, "orders": ORDER_PATTERN, "known": known, "budget_ms": MAIL_BUDGET_MS}
    found = helper.run("mail", asked, MAIL_TIMEOUT)
    if not isinstance(found, dict):
        raise AppError("unavailable", "the Mac helper is older than openMoi: run helper/build.sh")
    return [message for message in found.get("messages") or [] if isinstance(message, dict)], [str(passed) for passed in found.get("skipped") or []], bool(found.get("more"))


def read_app(helper: MacHelper, ref: AppRef, now: datetime) -> list[dict[str, Any]]:
    """The records an app source has now: Calendar from the start of today, Mail since a while back, Notes, Files."""
    if ref.app == "calendar":
        today = start_of_day(now)
        end = start_of_day(today + timedelta(days=ref.days, hours=12))
        return calendar_records(helper.run("calendar", {"from": today.isoformat(timespec="seconds"), "to": end.isoformat(timespec="seconds")}))
    if ref.app == "mail":
        what = mail_kind_of(ref)
        return mail_records(mail_batch(helper, what, now, [], 100)[0], what)
    if ref.app == "notes":
        return notes_records(helper.run("notes", {"limit": 50}))
    return file_records(helper.run("files", {"folders": ref.folders, "limit": 100}), ref.folders)


def app_location(ref: AppRef) -> str:
    """Where an app source reads, for its status: each Calendar window and each set of folders on its own."""
    if ref.app == "mail" and ref.what == "inbox":
        return "inbox"
    return f"calendar:{ref.days}" if ref.app == "calendar" else ref.source_id.removeprefix("app:") if ref.app == "files" else ref.app


def permission_text(app: str, kind: str, message: str) -> str:
    """What a view says about an app it cannot read."""
    if kind == "permission":
        return f"needs your permission: say /allow {app}. openMoi would read it {WHY.get(app, '')}".strip()
    if app in ("mail", "notes", "inbox") and "not_running" in message:
        return f"open {'Mail' if app == 'inbox' else app.title()} once, then say /allow {app}"
    return message or "could not be read"
