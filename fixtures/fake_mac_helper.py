#!/usr/bin/env python3
"""A stand in for moi_mac_helper in tests: the same commands and answers, from a JSON world file.

MOI_FAKE_APPS names the world file: {"status": {"calendar": "not_asked", ...}, "grant": {"calendar": "allowed"},
"calendar": [...events], "mail": [...messages], "notes": [...notes], "files": [...files]}. A request for a
capability writes the granted status back, as macOS would remember it. Every call is appended to <world>.log, so a
test can see what openMoi asked and that it never asked to write.
"""

import json
import os
import re
import sys
from datetime import datetime
from operator import itemgetter
from pathlib import Path


def when(text: str) -> datetime:
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


def calendar(events: list, args: dict) -> list:
    """Events overlapping the window asked for, as EventKit gives them."""
    start, end = when(args["from"]), when(args["to"])
    return [event for event in events if when(event["start"]) < end and when(event["end"]) > start][: args.get("limit", 200)]


def mail(messages: list, args: dict) -> dict:
    """As the helper's script does: the newest messages since the time asked for that openMoi does not know yet, at
    most limit with their words; another kind of mail is passed over by id; more says there is more to ask for."""
    since = when(args["since"])
    orders = re.compile(args.get("orders", "order"), re.IGNORECASE)
    known, mode = set(args.get("known", [])), args.get("mode")
    found, skipped, more = [], [], False
    for message in sorted((message for message in messages if when(message["date"]) >= since), key=itemgetter("date"), reverse=True):
        if len(found) >= args.get("limit", 50):
            more = True
            break
        if message["id"] in known:
            continue
        ordered, listed = bool(orders.search(message.get("subject", ""))), bool(message.get("unsubscribe"))
        if (mode == "orders" and not ordered) or (mode == "newsletters" and not listed) or (mode == "inbox" and listed and not ordered):
            skipped.append(message["id"])
            continue
        found.append(message)
    return {"messages": found, "skipped": skipped, "more": more}


def notes(entries: list, args: dict) -> list:
    return entries[: args.get("limit", 50)]


DATA_COMMANDS = {"calendar": calendar, "mail": mail, "notes": notes}


def answer(payload: dict) -> None:
    print(json.dumps(payload))
    sys.exit(0 if payload.get("ok") else 1)


def main() -> None:
    world_path = Path(os.environ["MOI_FAKE_APPS"])
    world = json.loads(world_path.read_text())
    command = sys.argv[1] if len(sys.argv) == 2 else ""
    raw = sys.stdin.read()
    try:
        args = json.loads(raw) if raw.strip() else {}
    except ValueError:
        answer({"ok": False, "kind": "bad_input", "error": "the arguments on stdin must be one JSON object"})
    with Path(f"{world_path}.log").open("a") as log:
        log.write(json.dumps({"command": command, "args": args}) + "\n")
    status = world.setdefault("status", {})
    if command == "status":
        answer({"ok": True, "data": {"calendar": status.get("calendar", "not_asked"), "mail": status.get("mail", "not_asked"), "notes": status.get("notes", "not_asked"), "files": "allowed"}})
    if command == "request":
        capability = args.get("capability")
        if capability not in DATA_COMMANDS:
            answer({"ok": False, "kind": "bad_input", "error": "capability must be calendar, mail or notes"})
        status[capability] = world.get("grant", {}).get(capability, "denied")
        world_path.write_text(json.dumps(world))
        answer({"ok": True, "data": {capability: status[capability]}})
    if command in DATA_COMMANDS:
        if status.get(command, "not_asked") != "allowed":
            answer({"ok": False, "kind": "permission", "error": f"{command.title()} access is {status.get(command, 'not_asked')}"})
        answer({"ok": True, "data": DATA_COMMANDS[command](world.get(command, []), args)})
    if command == "travel":
        # Minutes that follow from the two places alone, so a test knows them; a place called Nowhere is not on the map.
        start, end = str(args.get("from", "")), str(args.get("to", ""))
        if "nowhere" in f"{start} {end}".lower():
            answer({"ok": False, "kind": "not_found", "error": f"Apple Maps knows no way from {start} to {end}"})
        pace = {"driving": 1, "transit": 2, "walking": 10}.get(args.get("by", "driving"), 1)
        answer({"ok": True, "data": {"minutes": (len(start) + len(end)) * pace, "km": len(start), "from": start, "to": end}})
    if command == "owner":
        # The world says who is at the Mac: "yes" its owner, "no" someone else, "none" a Mac that cannot ask.
        here = world.get("owner", "yes")
        if args.get("check"):
            answer({"ok": True, "data": {"can": here != "none"}})
        if here == "none":
            answer({"ok": False, "kind": "unavailable", "error": "this Mac cannot ask for its owner: no password is set"})
        answer({"ok": True, "data": {"owner": here == "yes"}})
    if command == "files":
        folders = args.get("folders") or []
        if not folders:
            answer({"ok": False, "kind": "bad_input", "error": "folders must list the folders you opted into"})
        inside = [entry for entry in world.get("files", []) if any(entry["path"].startswith(folder.rstrip("/") + "/") for folder in folders)]
        answer({"ok": True, "data": inside[: args.get("limit", 100)]})
    answer({"ok": False, "kind": "bad_input", "error": f"unknown command {command}"})


if __name__ == "__main__":
    main()
