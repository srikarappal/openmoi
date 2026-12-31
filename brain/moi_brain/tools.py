"""The tools the brain makes media with (the Mac's voice, ffmpeg, the lens engine), each declared once, in TOOLS.

A form's steps name what they need done: speak, film, sound, draw. A tool says which of those it does, how it is
found on this Mac and how you get it when it is missing; a step whose tool is missing stops with a prompt to install
it and openMoi installs nothing you did not say yes to. Adding a tool (blender for 3D, a voice model) is one more
entry and the function that runs it.
"""

import os
import re
import shutil
import subprocess
import wave
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

Where = Literal["brain", "shell"]
# Where Homebrew puts programs; an app started from the Dock is not told about them.
EXTRA_PATHS = ("/opt/homebrew/bin", "/usr/local/bin")
SPEAK_SECONDS = 150
VOICES_SECONDS = 10
# A line of `say -v ?`: the voice's name, its language and region, then a sample after the hash.
VOICE_LINE = re.compile(r"^(.+?)\s+([a-z]{2})_\w+\s+#")
FILM_SECONDS = 600
INSTALL_SECONDS = 1800
FILM_FPS = 10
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
    try:
        done = subprocess.run([str(program), *arguments], capture_output=True, text=True, timeout=seconds, check=False)
    except subprocess.TimeoutExpired as error:
        raise ToolError(f"{tool.name} did not finish within {int(seconds)} s") from error
    except OSError as error:
        raise ToolError(f"{tool.name} could not start: {error}") from error
    if done.returncode != 0:
        said = (done.stderr or done.stdout or "").strip()[-MAX_PROBLEM:]
        raise ToolError(f"{tool.name} failed: {said}" if said else f"{tool.name} failed")
    return done.stdout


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


def speak(text: str, out: Path, voice: str | None = None) -> float:
    """A text spoken into a WAV file by a voice of this Mac, on this Mac; how many seconds it runs. No voice named:
    the one you chose for your Mac."""
    words = out.with_suffix(".txt")
    words.write_text(text, encoding="utf-8")
    try:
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


def film(scenes: list[tuple[Path, Path, float]], out: Path, width: int, height: int) -> float:
    """Scenes one after another as one video: each a picture held for its seconds, with its clip playing over it."""
    arguments = ["-y", "-loglevel", "error"]
    for picture, clip, seconds in scenes:
        arguments += ["-loop", "1", "-framerate", str(FILM_FPS), "-t", f"{seconds:.2f}", "-i", str(picture), "-i", str(clip)]
    pictures = [
        f"[{number * 2}:v]scale={width}:{height}:force_original_aspect_ratio=decrease,pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,setsar=1,format=yuv420p[v{number}]"
        for number in range(len(scenes))
    ]
    joined = "".join(f"[v{number}][a{number}]" for number in range(len(scenes)))
    graph = ";".join([*pictures, *sound_filters([(clip, seconds) for _, clip, seconds in scenes], 1, 2), f"{joined}concat=n={len(scenes)}:v=1:a=1[v][a]"])
    encoding = ["-r", str(FILM_FPS), "-c:v", "libx264", "-preset", "veryfast", "-tune", "stillimage", "-crf", "20", "-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart"]
    run(TOOLS["ffmpeg"], [*arguments, "-filter_complex", graph, "-map", "[v]", "-map", "[a]", *encoding, str(out)], FILM_SECONDS)
    return sum(seconds for _, _, seconds in scenes)
