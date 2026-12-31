"""Makes one sound for each early year of the opening, from the bundled effects and the public domain modem recording:

    python3 tools/era_sounds.py assets/audio

Each is the thing in the picture being used (a scope pinging, a mouse clicking, keys, a modem, a search typed), with a
short room echo so it does not sit dry on black, brought to a set peak so the mix is known before it is heard."""

import re
import subprocess
import sys
from pathlib import Path

AUDIO = Path(sys.argv[1])
ECHO = "aecho=0.9:0.9:110|230:0.22|0.1"
# year: (seconds, peak in dBFS, [(file, starts at, gain)]). 1958 and 1991 sit under a voice, so they are short and low.
ERAS = {
    "1958": (1.4, -9.0, [("sfx/ping.mp3", 0.0, 1.0)]),
    "1964": (1.3, -3.0, [("sfx/click.mp3", 0.12, 1.0), ("sfx/click-soft.mp3", 0.5, 0.8)]),
    "1984": (1.3, -3.0, [("sfx/key-press.mp3", 0.08, 1.0), ("sfx/key-press.mp3", 0.27, 0.8), ("sfx/key-press.mp3", 0.45, 0.9), ("sfx/key-press.mp3", 0.66, 0.85), ("sfx/key-press.mp3", 0.84, 1.0)]),
    "1991": (1.1, -15.0, [("opening/modem.m4a", 0.0, 1.0)]),
    "1998": (2.2, -4.0, [("sfx/typing.mp3", 0.05, 1.0), ("sfx/click.mp3", 1.5, 0.5)]),
    # One alert as the phone arrives, short enough to be over before the voice begins.
    "alert": (0.5, -8.0, [("sfx/notification.mp3", 0.0, 1.0)]),
}


def peak_of(path: Path) -> float:
    """The file's highest sample in dBFS, as ffmpeg measures it."""
    report = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-af", "volumedetect", "-f", "null", "-"], capture_output=True, text=True).stderr
    return float(re.search(r"max_volume: (-?[0-9.]+) dB", report).group(1))


def make(year: str, seconds: float, peak: float, parts: list[tuple[str, float, float]]) -> Path:
    rough, out = AUDIO / "opening" / f"era_{year}.wav", AUDIO / "opening" / f"era_{year}.m4a"
    inputs = [argument for name, _, _ in parts for argument in ("-i", str(AUDIO / name))]
    delayed = ";".join(f"[{index}:a]aresample=48000,aformat=channel_layouts=stereo,adelay={int(start * 1000)}:all=1,volume={gain}[p{index}]" for index, (_, start, gain) in enumerate(parts))
    mixed = "".join(f"[p{index}]" for index in range(len(parts)))
    graph = f"{delayed};{mixed}amix=inputs={len(parts)}:normalize=0,{ECHO},apad,atrim=0:{seconds},afade=t=in:d=0.02,afade=t=out:st={seconds - 0.25}:d=0.25[out]"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", *inputs, "-filter_complex", graph, "-map", "[out]", str(rough)], check=True)
    lift = peak - peak_of(rough)
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(rough), "-af", f"volume={lift:.2f}dB", "-c:a", "aac", "-b:a", "192k", str(out)], check=True)
    rough.unlink()
    return out


def main() -> None:
    for year, (seconds, peak, parts) in ERAS.items():
        out = make(year, seconds, peak, parts)
        print(f"{out}: {seconds} s, peak {peak_of(out):.1f} dBFS")


if __name__ == "__main__":
    main()
