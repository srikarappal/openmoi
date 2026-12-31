"""The tools the brain makes media with (the Mac's voice, ffmpeg, the lens engine), each declared once, in TOOLS.

A form's steps name what they need done: speak, film, sound, draw. A tool says which of those it does, how it is
found on this Mac and how you get it when it is missing; a step whose tool is missing stops with a prompt to install
it and openMoi installs nothing you did not say yes to. Adding a tool (blender for 3D, a voice model) is one more
entry and the function that runs it.
"""

import json
import os
import re
import shutil
import sys
import subprocess
import wave
from functools import lru_cache
from pathlib import Path
from typing import Literal, NamedTuple

from pydantic import BaseModel

Where = Literal["brain", "shell"]
# Where Homebrew puts programs; an app started from the Dock is not told about them.
EXTRA_PATHS = ("/opt/homebrew/bin", "/usr/local/bin")
SPEAK_SECONDS = 150
# A human voice you may install: where a program of your own is named, openMoi's runner, what it takes and how long.
VOICE_ENV = "MOI_VOICE"
VOICE_TOOL = "the human voice"
VOICE_RUNNER = Path(__file__).with_name("voice_orpheus.py")
VOICE_GB = 2.5
VOICE_FREE_GB = 8.0
VOICE_SECONDS = 600
VOICE_INSTALL_SECONDS = 3600
VOICES_SECONDS = 10
# The wave a player draws for something spoken: this many bars, each from every so many samples of its stretch.
WAVE_BARS = 160
PEAK_STRIDE = 16
# A line of `say -v ?`: the voice's name, its language and region, then a sample after the hash.
VOICE_LINE = re.compile(r"^(.+?)\s+([a-z]{2})_\w+\s+#")
FILM_SECONDS = 600
INSTALL_SECONDS = 1800
FILM_FPS = 24
# How far the camera moves over a picture, and how much larger than the frame a picture is laid out so it stays sharp.
ZOOM = 0.1
ZOOM_ROOM = 1.25
# The closing card of a film holds this long, in silence.
CREDITS_SECONDS = 2.6
MAX_PROBLEM = 300


class Tool(BaseModel):
    """One program the brain uses, or a part of openMoi it asks."""

    name: str
    # What it does for a form (speak, film, sound, draw) and, in words, what that is.
    does: tuple[str, ...]
    what_for: str
    where: Where = "brain"
    # The program looked for and the setting that says where it is instead (tests point it at a stand in).
    command: str = ""
    env: str = ""
    # How you get it, as the command openMoi offers to run for you; none: it comes with macOS or with openMoi.
    install: tuple[str, ...] = ()


DECLARED = (
    Tool(name="say", does=("speak",), what_for="reads a script aloud in the voice of this Mac", command="say", env="MOI_SAY"),
    Tool(name="ffmpeg", does=("film", "sound"), what_for="puts pictures and sound together as a video or an audio file", command="ffmpeg", env="MOI_FFMPEG", install=("brew", "install", "ffmpeg")),
    Tool(name="lens engine", does=("draw",), what_for="draws each scene as a page and photographs it", where="shell"),
)
TOOLS: dict[str, Tool] = {tool.name: tool for tool in DECLARED}
INSTALLER = Tool(name="brew", does=(), what_for="installs programs on a Mac (Homebrew)", command="brew", env="MOI_BREW")


class ToolNeed(BaseModel):
    """A tool a form needs that is not on this Mac: what it is for and how to get it."""

    name: str
    what_for: str
    # The command that installs it, as you would type it; empty when openMoi knows none.
    install: str = ""
    # Whether openMoi can run that command for you (Homebrew is here).
    can_install: bool = False


class ToolError(Exception):
    """A tool ran and failed, or is not there to run."""


def found(tool: Tool) -> Path | None:
    """Where a tool is on this Mac; None when it is missing. A part of openMoi is always there."""
    named = os.environ.get(tool.env, "") if tool.env else ""
    if named:
        return Path(named) if Path(named).is_file() else None
    if not tool.command:
        return None
    path = os.pathsep.join([os.environ.get("PATH", ""), *EXTRA_PATHS])
    located = shutil.which(tool.command, path=path)
    return Path(located) if located else None


def tool_for(need: str) -> Tool:
    """The tool that does something a step needs."""
    return next(tool for tool in DECLARED if need in tool.does)


def missing(needs: list[str]) -> ToolNeed | None:
    """The first tool these needs call for that is not on this Mac, with how to get it; None when all are here."""
    for need in needs:
        tool = tool_for(need)
        if tool.where == "brain" and found(tool) is None:
            return ToolNeed(name=tool.name, what_for=tool.what_for, install=" ".join(tool.install), can_install=bool(tool.install) and found(INSTALLER) is not None)
    return None


def run(tool: Tool, arguments: list[str], seconds: float) -> str:
    """Runs a tool with arguments (never through a shell) and gives back what it printed; a tool that fails or takes
    too long is a ToolError with the last of what it said."""
    program = found(tool)
    if program is None:
        raise ToolError(f"{tool.name} is not on this Mac")
    return run_program(tool.name, [str(program), *arguments], seconds)


def run_program(name: str, command: list[str], seconds: float) -> str:
    """Runs one program by its full command, never through a shell; what it printed, or a ToolError in its words."""
    try:
        done = subprocess.run(command, capture_output=True, text=True, timeout=seconds, check=False)
    except subprocess.TimeoutExpired as error:
        raise ToolError(f"{name} did not finish within {int(seconds)} s") from error
    except OSError as error:
        raise ToolError(f"{name} could not start: {error}") from error
    if done.returncode != 0:
        said = (done.stderr or done.stdout or "").strip()[-MAX_PROBLEM:]
        raise ToolError(f"{name} failed: {said}" if said else f"{name} failed")
    return done.stdout


def human_voice(marker: Path) -> list[str] | None:
    """The command that reads aloud in a human voice: the program MOI_VOICE names, else openMoi's own runner (Orpheus
    through uv) once you installed the voice, which the marker file says. None: the Mac's own voice reads."""
    named = os.environ.get(VOICE_ENV, "")
    if named:
        return [named] if Path(named).is_file() else None
    runner = shutil.which("uv", path=os.pathsep.join([os.environ.get("PATH", ""), *EXTRA_PATHS]))
    return [runner, "run", "--no-project", "--python", "3.12", "--with", "mlx-audio", "python", str(VOICE_RUNNER)] if runner and marker.is_file() else None


def install_voice(marker: Path, free_bytes: int) -> str:
    """Fetches the human voice and has it say a line, after you said yes. It is not started on a Mac with too
    little room: the model is about 2.5 GB and a full disk hurts more than a plainer voice."""
    if human_voice(marker) is not None:
        return "The human voice is installed."
    if free_bytes < VOICE_FREE_GB * 1024**3:
        raise ToolError(f"A human voice takes about {VOICE_GB} GB and openMoi wants {VOICE_FREE_GB:g} GB free before it fetches one. This Mac has {free_bytes / 1024**3:.1f} GB free.")
    runner = shutil.which("uv", path=os.pathsep.join([os.environ.get("PATH", ""), *EXTRA_PATHS]))
    if runner is None:
        raise ToolError("The human voice is run with uv, which is not on this Mac.")
    run_program(VOICE_TOOL, [runner, "run", "--no-project", "--python", "3.12", "--with", "mlx-audio", "python", str(VOICE_RUNNER), "--prepare"], VOICE_INSTALL_SECONDS)
    marker.parent.mkdir(parents=True, exist_ok=True)
    marker.write_text(json.dumps({"voice": "orpheus"}))
    return "The human voice is installed. Audio and video are read in it from now on."


def install(name: str) -> str:
    """Installs a declared tool with its own declared command, after you said yes; what happened, in words."""
    tool = TOOLS.get(name)
    if tool is None or not tool.install:
        raise ToolError(f"openMoi knows no way to install {name}")
    if found(tool) is not None:
        return f"{tool.name} is already on this Mac."
    if tool.install[0] != INSTALLER.command or found(INSTALLER) is None:
        raise ToolError(f"Homebrew is not on this Mac. Get it at https://brew.sh, then run: {' '.join(tool.install)}")
    run(INSTALLER, list(tool.install[1:]), INSTALL_SECONDS)
    if found(tool) is None:
        raise ToolError(f"{tool.name} was installed but openMoi cannot find it. Start openMoi again.")
    return f"{tool.name} is installed."


def clip_seconds(clip: Path) -> float:
    with wave.open(str(clip), "rb") as sound:
        return sound.getnframes() / float(sound.getframerate() or 1)


def clip_peaks(clip: Path, bars: int) -> list[int]:
    """How loud a spoken clip is along its length, as that many numbers from 0 to 100: the tallest sample of each
    stretch against the tallest of the clip. A clip that cannot be read is flat."""
    try:
        with wave.open(str(clip), "rb") as sound:
            width, channels = sound.getsampwidth(), sound.getnchannels()
            frames = sound.readframes(sound.getnframes())
    except (OSError, wave.Error, EOFError):
        return [0] * bars
    if width != 2 or not frames or bars <= 0:
        return [0] * max(bars, 0)
    samples = memoryview(frames).cast("h")[::channels]
    size = max(1, len(samples) // bars)
    tallest = [max((abs(sample) for sample in samples[start : start + size : PEAK_STRIDE]), default=0) for start in range(0, size * bars, size)]
    top = max(tallest) or 1
    return [round(100 * peak / top) for peak in tallest]


def wave_of(clips: list[tuple[Path, float]], bars: int = WAVE_BARS) -> list[int]:
    """The wave of a whole reading: each scene gets bars for its share of the time, its voice then its breath."""
    total = sum(seconds for _, seconds in clips) or 1.0
    drawn: list[int] = []
    for clip, seconds in clips:
        share = max(1, round(bars * seconds / total))
        try:
            spoken = min(share, max(1, round(share * clip_seconds(clip) / seconds))) if seconds else share
        except (OSError, wave.Error, EOFError):
            spoken = share
        drawn += [*clip_peaks(clip, spoken), *([0] * (share - spoken))]
    return drawn


def voice_rank(name: str) -> int:
    """The better voices first: the large ones you downloaded, then the plain ones named for a person; the novelty
    voices, which carry their language in brackets, last."""
    return 0 if "(Premium)" in name else 1 if "(Enhanced)" in name else 3 if "(" in name else 2


@lru_cache(maxsize=1)
def voices() -> dict[str, str]:
    """The best voice this Mac has for each language, by two letter code; none when the list cannot be had."""
    try:
        listed = run(TOOLS["say"], ["-v", "?"], VOICES_SECONDS)
    except ToolError:
        return {}
    best: dict[str, str] = {}
    for line in listed.splitlines():
        found = VOICE_LINE.match(line)
        if found and (found.group(2) not in best or voice_rank(found.group(1)) < voice_rank(best[found.group(2)])):
            best[found.group(2)] = found.group(1).strip()
    return best


def voice_for(language: str) -> str | None:
    """A voice of this Mac that speaks the language (a two letter code). English, or a language nobody can tell,
    is left to the voice you chose for your Mac."""
    return None if language in ("", "en", "und") else voices().get(language)


def speak(text: str, out: Path, voice: str | None = None, human: list[str] | None = None) -> float:
    """A text spoken into a WAV file, on this Mac; how many seconds it runs. human is the command of a human voice
    you installed: it reads when given, and when it fails the Mac's own voice reads instead, so a form is never
    lost to a voice. voice names a voice of the Mac; none named is the one you chose for your Mac."""
    words = out.with_suffix(".txt")
    words.write_text(text, encoding="utf-8")
    try:
        if human:
            try:
                run_program(VOICE_TOOL, [*human, "--text-file", str(words), "--out", str(out)], VOICE_SECONDS)
                return clip_seconds(out)
            except (ToolError, OSError, wave.Error, EOFError) as error:
                print(f"human voice: {error}", file=sys.stderr)
        run(TOOLS["say"], [*(["-v", voice] if voice else []), "-o", str(out), "--data-format=LEI16@22050", "-f", str(words)], SPEAK_SECONDS)
    finally:
        words.unlink(missing_ok=True)
    try:
        return clip_seconds(out)
    except (OSError, wave.Error, EOFError) as error:
        raise ToolError(f"say wrote no sound: {error}") from error


def sound_filters(clips: list[tuple[Path, float]], first_input: int, step: int) -> list[str]:
    """Each clip padded with silence to its scene's length, so the next one starts on time."""
    return [f"[{first_input + number * step}:a]aresample=44100,apad,atrim=0:{seconds:.2f}[a{number}]" for number, (_, seconds) in enumerate(clips)]


def sound(clips: list[tuple[Path, float]], out: Path) -> float:
    """Clips one after another as one audio file; each lasts the seconds given (its words, then a breath)."""
    arguments = ["-y", "-loglevel", "error"]
    for clip, _ in clips:
        arguments += ["-i", str(clip)]
    joined = "".join(f"[a{number}]" for number in range(len(clips)))
    graph = ";".join([*sound_filters(clips, 0, 1), f"{joined}concat=n={len(clips)}:v=0:a=1[a]"])
    run(TOOLS["ffmpeg"], [*arguments, "-filter_complex", graph, "-map", "[a]", "-c:a", "aac", "-b:a", "96k", str(out)], FILM_SECONDS)
    return sum(seconds for _, seconds in clips)


class FilmScene(NamedTuple):
    """One scene of a film: its pictures, each a shot the camera moves over; its words, drawn on nothing and laid
    over them; the voice, and how long it all lasts."""

    plates: list[Path]
    words: Path
    clip: Path
    seconds: float


def shot_filter(source: int, label: str, frames: int, move: int, width: int, height: int) -> str:
    """One picture as a moving shot: it fills the frame, with room to spare, and the camera pushes in, pulls back
    or drifts across, by turns, so no two shots in a row move alike."""
    room_width, room_height = int(width * ZOOM_ROOM) // 2 * 2, int(height * ZOOM_ROOM) // 2 * 2
    cover = f"scale={room_width}:{room_height}:force_original_aspect_ratio=increase,crop={room_width}:{room_height}"
    last = max(frames - 1, 1)
    centred = "x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
    moves = (
        f"z='1+{ZOOM}*on/{last}':{centred}",
        f"z='{1 + ZOOM}-{ZOOM}*on/{last}':{centred}",
        f"z='{1 + ZOOM}':x='(iw-iw/zoom)*on/{last}':y='ih/2-(ih/zoom/2)'",
    )
    return f"[{source}:v]{cover},zoompan={moves[move % len(moves)]}:d={frames}:s={width}x{height}:fps={FILM_FPS},setsar=1[{label}]"


def film(scenes: list[FilmScene], credits: Path | None, out: Path, width: int, height: int) -> float:
    """Scenes one after another as one film. Each scene cuts between its pictures while the camera moves over
    them, with its words laid on top and its voice under; a closing card, when given, ends it in silence."""
    arguments = ["-y", "-loglevel", "error"]
    graph: list[str] = []
    joined = ""
    source = shot = 0
    for number, scene in enumerate(scenes):
        frames_left = round(scene.seconds * FILM_FPS)
        shots = []
        for position, plate in enumerate(scene.plates):
            frames = frames_left // (len(scene.plates) - position)
            frames_left -= frames
            arguments += ["-i", str(plate)]
            graph.append(shot_filter(source, f"p{number}_{position}", frames, shot, width, height))
            shots.append(f"[p{number}_{position}]")
            source, shot = source + 1, shot + 1
        arguments += ["-i", str(scene.words), "-i", str(scene.clip)]
        if len(shots) > 1:
            graph.append(f"{''.join(shots)}concat=n={len(shots)}:v=1:a=0[g{number}]")
        graph.append(f"[{source}:v]scale={width}:{height}[w{number}]")
        graph.append(f"{shots[0] if len(shots) == 1 else f'[g{number}]'}[w{number}]overlay=0:0:format=auto,format=yuv420p[v{number}]")
        graph.append(f"[{source + 1}:a]aresample=44100,apad,atrim=0:{scene.seconds:.2f}[a{number}]")
        joined += f"[v{number}][a{number}]"
        source += 2
    total = sum(scene.seconds for scene in scenes)
    if credits is not None:
        frames = round(CREDITS_SECONDS * FILM_FPS)
        arguments += ["-i", str(credits)]
        graph.append(f"[{source}:v]scale={width}:{height},zoompan=z=1:d={frames}:s={width}x{height}:fps={FILM_FPS},setsar=1,format=yuv420p[vc]")
        graph.append(f"anullsrc=r=44100:cl=mono,atrim=0:{CREDITS_SECONDS}[ac]")
        joined += "[vc][ac]"
        total += CREDITS_SECONDS
    graph.append(f"{joined}concat=n={len(scenes) + (credits is not None)}:v=1:a=1[v][a]")
    encoding = ["-r", str(FILM_FPS), "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k", "-ac", "1", "-movflags", "+faststart"]
    run(TOOLS["ffmpeg"], [*arguments, "-filter_complex", ";".join(graph), "-map", "[v]", "-map", "[a]", *encoding, str(out)], FILM_SECONDS)
    return round(total, 2)
