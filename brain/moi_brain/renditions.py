"""Renditions: a view's items made into one of the declared forms, a step at a time.

    start -> script (one model call) -> voice (say) -> scenes (drawn by the lens engine) -> film or sound (ffmpeg)
      -> renditions/<view>/<day>_<time>_<form>.<ext>, with a .json beside it

Which steps a form takes is its entry in FORMS; which tool does a step is in TOOLS. The brain owns every step and
runs the tools; the shell asks for the next step until the rendition is ready and does the one that is the lens
engine's (drawing). A form whose tool is missing does not start: the answer names the tool and how to get it.

What comes out is a plain file of yours that you can open, send or delete; the .json beside it says what it was made
from. A view whose items did not change since its last rendition of the same kind gets that one back, with no model
call. Work in progress lives under .moi and is removed at the end.
"""

import hashlib
import json
import shutil
import threading
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from operator import attrgetter
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, ValidationError

from moi_brain import tools
from moi_brain.compile import BadInput
from moi_brain.config import Paths
from moi_brain.files import write_atomic
from moi_brain.enrich import language
from moi_brain.forms import FORMS, MAX_ITEM_TEXT, STEPS, Form, FormSpec, Script, Where, as_markdown, asked_language, items_wanted, known_forms, parse_form
from moi_brain.items import WEB_SCHEMES, ViewItem, source_name
from moi_brain.llm import LlmError
from moi_brain.tools import ToolError, ToolNeed

# A scene is drawn as a 16:9 page; the film is a size up, so a sharp screen's picture keeps its sharpness.
SCENE_WIDTH = 1280
SCENE_HEIGHT = 720
FILM_WIDTH = 1920
FILM_HEIGHT = 1080
# A breath after each scene's words before the next begins.
PAUSE_SECONDS = 0.6
MAX_PICTURES = 2
# A scene of a film cuts between up to this many of its items' pictures.
MAX_SHOTS = 3
CREDITS_FILE = "credits.png"
# How a scene is drawn: whole (a poster), one picture alone for the camera to move over (plate), the words alone
# on nothing to lay over the pictures (words), or the card that closes a film (credits).
Layer = Literal["whole", "plate", "words", "credits"]
MAX_PICTURE_BYTES = 30_000_000
PNG_START = b"\x89PNG\r\n\x1a\n"
MAX_WORKING = 8
MAX_LISTED = 30
# The view's name and its items: (view id, the items named or none for what it shows, how many at most).
ItemsOf = Callable[[str, list[str], int], tuple[str, list[ViewItem]]]
ScriptWriter = Callable[[str, FormSpec, list[ViewItem]], Script]


class SceneCard(BaseModel):
    """One scene as the lens engine draws it and the file its picture goes to."""

    index: int
    total: int
    # The view it is from, shown small above the heading.
    view: str
    heading: str
    points: list[str]
    items: list[ViewItem]
    file: str
    layer: Layer = "whole"
    # Whose words a scene of a film is from, for the line under them: a name, then where it was read.
    by: list[str] = Field(default_factory=list)
    # The lines of the closing card.
    credits: list[str] = Field(default_factory=list)


class Drawing(BaseModel):
    """What the lens engine needs for its step: the page that draws a scene, each scene and the size of the page."""

    lens: str
    width: int
    height: int
    scenes: list[SceneCard]


class Rendition(BaseModel):
    rendition_id: str
    view_id: str
    # The view's name, the form by name and as people say it and the words it was asked for with.
    title: str = ""
    form: str
    label: str
    words: str = ""
    status: Literal["working", "ready", "failed"] = "working"
    # The step to do next, who does it and what the side panel says meanwhile.
    step: str | None = None
    where: Where | None = None
    doing: str = ""
    script: Script | None = None
    drawing: Drawing | None = None
    # What came out: the file, its kind and how long it runs.
    file: str = ""
    media_type: str = ""
    seconds: float = 0
    # Something spoken: when each scene starts, in seconds, and how loud the voice is along the way (0 to 100), so
    # a player can show the words as they are said and draw the wave.
    starts: list[float] = Field(default_factory=list)
    wave: list[int] = Field(default_factory=list)
    made_at: datetime
    # What it was made from, as one fingerprint; reused says an earlier file with the same one was given back.
    made_from: str = ""
    reused: bool = False
    problem: str = ""
    # A tool the form needs that is not on this Mac yet.
    missing: ToolNeed | None = None


@dataclass
class Work:
    """A rendition on its way: what is left to do and what the steps so far made."""

    rendition: Rendition
    spec: FormSpec
    item_ids: list[str]
    folder: Path
    steps: list[str]
    entries: dict[str, ViewItem] = field(default_factory=dict)
    clips: list[tuple[Path, float]] = field(default_factory=list)
    # A film: the pictures of each scene, each a shot, and every file the lens engine is to draw.
    shots: list[list[Path]] = field(default_factory=list)
    files: list[Path] = field(default_factory=list)
    lock: threading.Lock = field(default_factory=threading.Lock)


def byline(entry: ViewItem) -> list[str]:
    """Whose words a scene is from: their name when the item has one, then where it was read."""
    name = entry.item.author_name or (f"@{entry.item.author_handle}" if entry.item.author_handle else "")
    return [part for part in (name, source_name(entry.item.source_id)) if part]


def explain(error: Exception) -> str:
    return str(error) or error.__class__.__name__


def fingerprint(spec: FormSpec, entries: list[ViewItem]) -> str:
    """What a rendition is made from: the form as asked and each item's words, whatever order the view has them in
    now (reading an item moves it down). The same again means nothing new to say."""
    made_of = sorted([entry.item.item_id, entry.item.title or "", (entry.item.extra.get("summary") or entry.item.text or "")[:MAX_ITEM_TEXT]] for entry in entries)
    return hashlib.sha256(json.dumps([spec.form, spec.seconds, spec.words, made_of]).encode()).hexdigest()


class Renditions:
    def __init__(self, paths: Paths, items_of: ItemsOf, write_script: ScriptWriter, clock: Callable[[], datetime]):
        self.paths = paths
        self.items_of = items_of
        self.write_script = write_script
        self.clock = clock
        self.lock = threading.Lock()
        self.working: dict[str, Work] = {}

    def start(self, view_id: str, words: str, item_ids: list[str]) -> Rendition:
        """A rendition asked for in plain words ("a two minute video"). Nothing is made yet: the answer names the
        first step, or the tool that has to be installed first."""
        spec = parse_form(words)
        if spec is None:
            raise BadInput(f"openMoi can make {known_forms()}. Say for example: /as a two minute video.")
        form = FORMS[spec.form]
        if not form.steps:
            raise BadInput("Cards are what this view shows already. Ask for a digest, audio, a video or a poster.")
        rendition = Rendition(rendition_id=uuid.uuid4().hex, view_id=view_id, form=form.name, label=form.label, words=spec.words, made_at=self.clock())
        need = tools.missing([STEPS[name].needs for name in form.steps if STEPS[name].needs])
        if need is not None:
            rendition.status, rendition.missing = "failed", need
            rendition.problem = f"{form.label.capitalize()} needs {need.name}, which {need.what_for}. It is not on this Mac yet."
            return rendition
        work = Work(rendition=rendition, spec=spec, item_ids=item_ids, folder=self.paths.rendition_work / rendition.rendition_id, steps=list(form.steps))
        with self.lock:
            for stale in list(self.working)[: max(0, len(self.working) - MAX_WORKING + 1)]:
                self.forget(self.working.pop(stale))
            self.working[rendition.rendition_id] = work
        return self.next_step(work)

    def step(self, rendition_id: str, drawn: list[str]) -> Rendition:
        """Does the next step when it is the brain's, or takes what the lens engine drew; the answer names the step
        after it."""
        with self.lock:
            work = self.working.get(rendition_id)
        if work is None:
            raise BadInput("That rendition is finished or gone.")
        with work.lock:
            rendition = work.rendition
            if rendition.status != "working" or not work.steps:
                return rendition
            name = work.steps[0]
            try:
                if STEPS[name].where == "shell":
                    self.take_drawn(work, drawn)
                else:
                    {"script": self.script, "write": self.write, "voice": self.voice, "film": self.film, "sound": self.sound, "keep": self.keep}[name](work)
                work.steps.pop(0)
                return self.next_step(work)
            except (BadInput, ToolError, LlmError, OSError, ValidationError) as error:
                return self.fail(work, f"{STEPS[name].doing} did not work: {explain(error)}")

    def next_step(self, work: Work) -> Rendition:
        rendition = work.rendition
        rendition.drawing = None
        if not work.steps:
            rendition.step, rendition.where, rendition.doing, rendition.status = None, None, "", "ready"
            if not rendition.reused:
                write_atomic(Path(f"{rendition.file}.json"), rendition.model_dump_json(indent=2))
            self.finish(work)
            return rendition
        step = STEPS[work.steps[0]]
        rendition.step, rendition.where, rendition.doing = step.name, step.where, step.doing
        if step.where == "shell":
            rendition.drawing = self.drawing(work)
        return rendition

    def fail(self, work: Work, problem: str) -> Rendition:
        work.rendition.status, work.rendition.problem = "failed", problem
        work.rendition.step, work.rendition.where, work.rendition.doing, work.rendition.drawing = None, None, "", None
        self.finish(work)
        return work.rendition

    def finish(self, work: Work) -> None:
        with self.lock:
            self.working.pop(work.rendition.rendition_id, None)
        self.forget(work)

    def forget(self, work: Work) -> None:
        shutil.rmtree(work.folder, ignore_errors=True)

    def target(self, work: Work, form: Form) -> Path:
        """Where the finished file goes: renditions/<view>/<day>_<time>_<form>.<ext>, never over an earlier one."""
        folder = self.paths.renditions / work.rendition.view_id
        folder.mkdir(parents=True, exist_ok=True)
        stamp = f"{self.clock().astimezone():%Y%m%d_%H%M%S}"
        target = folder / f"{stamp}_{form.name}.{form.extension}"
        number = 2
        while target.exists():
            target = folder / f"{stamp}_{form.name}_{number}.{form.extension}"
            number += 1
        return target

    def done(self, work: Work, target: Path, seconds: float) -> None:
        form = FORMS[work.rendition.form]
        work.rendition.file, work.rendition.media_type, work.rendition.seconds = str(target), form.media_type, round(seconds, 1)

    def script(self, work: Work) -> None:
        """One script for whatever form, written from what the view shows now. Items and words that are the same
        as the last time give back what was made then: no model call and nothing left to do."""
        rendition = work.rendition
        title, entries = self.items_of(rendition.view_id, work.item_ids, items_wanted(work.spec))
        if not entries:
            raise BadInput(f"{title} has nothing to make {rendition.label} from yet.")
        rendition.title, rendition.made_from = title, fingerprint(work.spec, entries)
        earlier = next((made for made in self.listed(rendition.view_id) if made.made_from == rendition.made_from and made.form == rendition.form), None)
        if earlier is not None:
            rendition.script, rendition.file, rendition.media_type, rendition.seconds = earlier.script, earlier.file, earlier.media_type, earlier.seconds
            rendition.made_at, rendition.reused = earlier.made_at, True
            work.steps = ["script"]
            return
        rendition.script = self.write_script(title, work.spec, entries)
        work.entries = {entry.item.item_id: entry for entry in entries}

    def write(self, work: Work) -> None:
        """A digest: the script as a page to read, with links to the items that open in a browser."""
        script = work.rendition.script
        if script is None:
            raise BadInput("There is no script to write down.")
        links = {
            item_id: ((entry.item.title or entry.item.text or entry.item.url).replace("]", " ")[:120], entry.item.url)
            for item_id, entry in work.entries.items()
            if entry.item.url.split(":", 1)[0] in WEB_SCHEMES
        }
        target = self.target(work, FORMS[work.rendition.form])
        write_atomic(target, as_markdown(script, links))
        self.done(work, target, work.spec.seconds)

    def voice(self, work: Work) -> None:
        """Each scene's words spoken into a clip of its own, so a film knows how long each scene lasts. A script in
        another language (the ask named one, or the words are in one) is spoken by a voice of that language."""
        script = work.rendition.script
        if script is None:
            raise BadInput("There is no script to speak.")
        work.folder.mkdir(parents=True, exist_ok=True)
        work.clips = []
        asked = asked_language(work.spec.words)
        spoken = asked[1] if asked else language(" ".join(scene.narration for scene in script.scenes))
        voice = tools.voice_for(spoken)
        # The human voice speaks English; another language keeps the Mac's voice of that language.
        human = tools.human_voice(self.paths.voice_marker) if spoken in ("en", "und") else None
        for number, scene in enumerate(script.scenes):
            clip = work.folder / f"clip_{number:02d}.wav"
            work.clips.append((clip, tools.speak(scene.narration, clip, voice, human)))

    def drawing(self, work: Work) -> Drawing:
        script = work.rendition.script
        if script is None:
            raise BadInput("There is no script to draw.")
        work.folder.mkdir(parents=True, exist_ok=True)
        filmed = "film" in FORMS[work.rendition.form].steps
        cards: list[SceneCard] = []
        work.shots = []
        for number, scene in enumerate(script.scenes):
            shown = [work.entries[item_id] for item_id in scene.item_ids if item_id in work.entries]
            pictured = [entry for entry in shown if entry.item.image_url]
            about = {"index": number, "total": len(script.scenes), "view": work.rendition.title, "heading": scene.heading or script.title, "points": scene.points}
            if not filmed:
                cards.append(SceneCard(**about, items=[*pictured, *(entry for entry in shown if not entry.item.image_url)][:MAX_PICTURES], file=str(self.frame(work, number))))
                continue
            # A film: the words on nothing, then each picture alone, so the camera can move over the pictures
            # while the words stay still. A scene with no picture gets one quiet ground to move over.
            cards.append(SceneCard(**about, items=shown[:MAX_PICTURES], file=str(self.frame(work, number)), layer="words", by=byline(shown[0]) if shown else []))
            plates = [work.folder / f"plate_{number:02d}_{shot}.png" for shot in range(max(1, min(len(pictured), MAX_SHOTS)))]
            cards += [SceneCard(**about, items=pictured[shot : shot + 1], file=str(plate), layer="plate") for shot, plate in enumerate(plates)]
            work.shots.append(plates)
        if filmed:
            sources = {source_name(work.entries[item_id].item.source_id) for scene in script.scenes for item_id in scene.item_ids if item_id in work.entries}
            made_from = f"Made from {len(sources)} source{'' if len(sources) == 1 else 's'}" if sources else ""
            cards.append(
                SceneCard(index=len(script.scenes), total=len(script.scenes), view=work.rendition.title, heading=script.title, points=[], items=[], file=str(work.folder / CREDITS_FILE), layer="credits", credits=[line for line in (made_from, "a film by openMoi") if line])
            )
        work.files = [Path(card.file) for card in cards]
        return Drawing(lens=self.paths.scene_lens.read_text(), width=SCENE_WIDTH, height=SCENE_HEIGHT, scenes=cards)

    def frame(self, work: Work, number: int) -> Path:
        return work.folder / f"scene_{number:02d}.png"

    def frames(self, work: Work) -> list[Path]:
        script = work.rendition.script
        return [self.frame(work, number) for number in range(len(script.scenes) if script else 0)]

    def take_drawn(self, work: Work, drawn: list[str]) -> None:
        """The lens engine says it drew the scenes: every picture must be there, in the work folder and be a PNG."""
        expected = work.files or self.frames(work)
        if sorted(drawn) != sorted(frame.name for frame in expected):
            raise BadInput("The scenes are not all drawn.")
        for frame in expected:
            if not frame.is_file() or frame.is_symlink() or frame.stat().st_size > MAX_PICTURE_BYTES:
                raise BadInput(f"{frame.name} is missing or too large.")
            with frame.open("rb") as handle:
                if handle.read(len(PNG_START)) != PNG_START:
                    raise BadInput(f"{frame.name} is not a picture.")

    def timed(self, work: Work) -> list[tuple[Path, float]]:
        """Each clip with how long its scene lasts: its words, then a breath."""
        return [(clip, round(seconds + PAUSE_SECONDS, 2)) for clip, seconds in work.clips]

    def spoken(self, work: Work) -> None:
        """When each scene starts and the wave of the whole reading, for the player."""
        timed = self.timed(work)
        work.rendition.starts = [round(sum(seconds for _, seconds in timed[:number]), 2) for number in range(len(timed))]
        work.rendition.wave = tools.wave_of(timed)

    def sound(self, work: Work) -> None:
        target = self.target(work, FORMS[work.rendition.form])
        self.spoken(work)
        self.done(work, target, tools.sound(self.timed(work), target))

    def film(self, work: Work) -> None:
        target = self.target(work, FORMS[work.rendition.form])
        scenes = [tools.FilmScene(plates=plates, words=frame, clip=clip, seconds=seconds) for frame, plates, (clip, seconds) in zip(self.frames(work), work.shots, self.timed(work), strict=True)]
        self.spoken(work)
        self.done(work, target, tools.film(scenes, work.folder / CREDITS_FILE, target, FILM_WIDTH, FILM_HEIGHT))

    def keep(self, work: Work) -> None:
        """A poster: the one scene's picture, kept as it was drawn."""
        frames = self.frames(work)
        if not frames:
            raise BadInput("There is no picture to keep.")
        target = self.target(work, FORMS[work.rendition.form])
        shutil.copyfile(frames[0], target)
        self.done(work, target, 0)

    def listed(self, view_id: str | None = None) -> list[Rendition]:
        """What was made before, newest first: each file that still exists, by the note beside it."""
        pattern = f"{view_id}/*.json" if view_id else "*/*.json"
        found = []
        for note in self.paths.renditions.glob(pattern):
            try:
                rendition = Rendition.model_validate_json(note.read_text())
            except (OSError, ValidationError):
                continue
            if rendition.status == "ready" and Path(rendition.file).is_file() and Path(rendition.file).parent == note.parent:
                found.append(rendition)
        return sorted(found, key=attrgetter("made_at"), reverse=True)[:MAX_LISTED]
