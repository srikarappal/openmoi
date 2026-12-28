"""Builds the film: the plan, the score, the picture in parallel parts, then one file.

    python3 promo/build.py                 the film at 3840x2160, 60 frames a second
    python3 promo/build.py --rough         a quick small cut for looking at pacing
    python3 promo/build.py --bed track.mp3 a track of yours cut to the film's beats, with the film's own effects on top
    python3 promo/build.py --music my.wav  the same picture with your file as the whole sound, untouched

The picture is drawn in fifteen second parts, two at a time by default (a 4K frame is large: more at once needs more
memory than most laptops have spare). Finished parts are kept, so a build that was stopped carries on.

Needs ffmpeg, the shell's Electron (shell/node_modules) and uv for the score's Python.
"""

import argparse
import hashlib
import json
import shutil
import subprocess
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
PROMO = REPO / "promo"
OUT = REPO / "recordings" / "promo"
WORK = OUT / "work"
ELECTRON = REPO / "shell" / "node_modules" / ".bin" / "electron"
FFMPEG = shutil.which("ffmpeg") or "/opt/homebrew/bin/ffmpeg"
FPS = 60
# Frames in one part of the picture: fifteen seconds.
PART_FRAMES = 900
LOUDNESS = -14.0
# The limiter's ceiling, with room for what the audio codec adds back on top.
PEAK = 0.68


def run(command: list[str]) -> str:
    done = subprocess.run(command, capture_output=True, text=True)
    if done.returncode:
        raise SystemExit(f"{' '.join(command[:4])} failed:\n{done.stdout[-2000:]}\n{done.stderr[-2000:]}")
    return done.stdout + done.stderr


def make_plan() -> dict:
    plan_path = WORK / "plan.json"
    run([str(ELECTRON), str(PROMO / "render.js"), "--page=film.html", f"--plan={plan_path}"])
    return json.loads(plan_path.read_text())


def make_score(music: str, bed: str) -> Path:
    """The score from the plan, brought to the loudness films are played at. With bed, a track of yours is cut to the
    film's beat grid and laid under the effects from the mark onward; with music, your file replaces everything."""
    raw, level = Path(music) if music else WORK / "score.wav", WORK / "score_level.wav"
    cut = []
    if bed:
        cut = [str(WORK / "bed.wav")]
        print(run(["uv", "run", "--quiet", "--with", "librosa", "--with", "numpy", "--with", "scipy", "--with", "soundfile", "python", str(PROMO / "bed.py"), bed, str(WORK / "plan.json"), cut[0]]).strip().splitlines()[-1], flush=True)
    if not music:
        run(["uv", "run", "--quiet", "--with", "numpy", "--with", "scipy", "python", str(PROMO / "score.py"), str(WORK / "plan.json"), str(raw), *cut])
    measured = run([FFMPEG, "-hide_banner", "-nostats", "-i", str(raw), "-af", "ebur128", "-f", "null", "-"])
    loud = float(measured.rsplit("I:", 1)[1].split("LUFS")[0])
    run([FFMPEG, "-loglevel", "error", "-y", "-i", str(raw), "-af", f"volume={LOUDNESS - loud:.2f}dB,alimiter=limit={PEAK}:level=false:attack=3:release=60", str(level)])
    return level


def stamp_of(settings: str) -> str:
    """What the picture was drawn from: the film's own files and how it was asked for."""
    digest = hashlib.sha1(settings.encode())
    for source in sorted([*PROMO.glob("*.js"), *PROMO.glob("*.css"), *PROMO.glob("*.html"), *PROMO.glob("fonts/*.css")]):
        digest.update(source.read_bytes())
    return digest.hexdigest()


def start_part(first: int, last: int, part: Path, scale: float, step: int, crf: int, preset: str) -> subprocess.Popen:
    command = [str(ELECTRON), str(PROMO / "render.js"), "--page=film.html", f"--fps={FPS}", f"--scale={scale}", f"--step={step}", f"--from={first}", f"--to={last}", f"--crf={crf}", f"--preset={preset}", f"--out={part.with_suffix('.partial.mp4')}"]
    return subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env={"MOI_FFMPEG": FFMPEG, "PATH": "/usr/bin:/bin:/usr/sbin:/sbin:/opt/homebrew/bin"})


def make_picture(frames: int, scale: float, step: int, workers: int, crf: int, preset: str) -> list[Path]:
    """The picture in parts of fifteen seconds, a few drawn at a time. A part that is finished is kept, so a build that
    was stopped carries on where it was; parts drawn from an older version of the film are thrown away."""
    stamp, stamp_file = stamp_of(f"{scale} {step} {crf} {preset}"), WORK / "parts.stamp"
    if not stamp_file.exists() or stamp_file.read_text() != stamp:
        for old in WORK.glob("part_*.mp4"):
            old.unlink()
        stamp_file.write_text(stamp)
    parts = [(first, min(frames, first + PART_FRAMES), WORK / f"part_{index:02d}.mp4") for index, first in enumerate(range(0, frames, PART_FRAMES))]
    waiting = [one for one in parts if not one[2].exists()]
    running: list[tuple[subprocess.Popen, Path]] = []
    while waiting or running:
        while waiting and len(running) < workers:
            first, last, part = waiting.pop(0)
            running.append((start_part(first, last, part, scale, step, crf, preset), part))
        process, part = running.pop(0)
        output = process.communicate()[0]
        if process.returncode:
            raise SystemExit(f"{part.name} failed:\n{output[-3000:]}")
        part.with_suffix(".partial.mp4").rename(part)
        print(f"{part.name} done ({len(waiting) + len(running)} to go)", flush=True)
    return [part for _, _, part in parts]


def join(parts: list[Path], score: Path, out: Path) -> None:
    listing = WORK / "parts.txt"
    listing.write_text("".join(f"file '{part}'\n" for part in parts))
    run([FFMPEG, "-loglevel", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(listing), "-i", str(score), "-c:v", "copy", "-c:a", "aac", "-b:a", "320k", "-shortest", "-movflags", "+faststart", str(out)])


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--rough", action="store_true")
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--out", default="")
    parser.add_argument("--music", default="", help="a sound file to use in place of the synthesized score")
    parser.add_argument("--bed", default="", help="a track to cut to the film's beats and lay under the effects from the mark onward")
    args = parser.parse_args()
    WORK.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    plan = make_plan()
    score = make_score(args.music, args.bed)
    frames = round(plan["seconds"] * FPS)
    scale, step, crf, preset = (0.5, 2, 20, "veryfast") if args.rough else (2, 1, 18, "medium")
    parts = make_picture(frames, scale, step, args.workers, crf, preset)
    out = Path(args.out) if args.out else OUT / ("openmoi_rough.mp4" if args.rough else "openmoi_launch_4k.mp4")
    join(parts, score, out)
    print(f"{out}: {plan['seconds']:.0f} s in {time.monotonic() - started:.0f} s")


if __name__ == "__main__":
    main()
