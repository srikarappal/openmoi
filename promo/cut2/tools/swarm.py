"""Mixes the opening's swarm of alerts: a few at first, then more and closer together, cut off at once when the
last line of the act arrives. Made from the sound effects bundled with HyperFrames.

    uv run --with numpy --with soundfile python tools/swarm.py assets/audio/sfx assets/audio/opening/swarm.wav
"""

import subprocess
import sys
from pathlib import Path

import numpy as np
import soundfile

RATE = 48_000
SECONDS = 17.8
SOUNDS = ("notification", "ping", "pop", "click-soft")


def decoded(path: Path) -> np.ndarray:
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(path), "-ac", "2", "-ar", str(RATE), "-f", "f32le", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, dtype=np.float32).reshape(-1, 2).astype(np.float64)


def main() -> None:
    folder, target = Path(sys.argv[1]), sys.argv[2]
    sounds = [decoded(folder / f"{name}.mp3") for name in SOUNDS]
    mix = np.zeros((int(SECONDS * RATE), 2))
    at, gap, count = 0.0, 1.7, 0
    while at < SECONDS - 0.2:
        progress = at / SECONDS
        sound = sounds[count % len(sounds)][: int(1.2 * RATE)]
        level = 0.16 + 0.42 * progress**1.4
        left = 0.5 + 0.38 * (1 if count % 2 else -1) * min(1.0, 0.3 + progress)
        start = int(at * RATE)
        piece = sound[: len(mix) - start] * level * np.array([1 - left + 0.5, left + 0.5]) / 1.5
        mix[start : start + len(piece)] += piece
        at += gap
        gap = max(0.11, gap * 0.9)
        count += 1
    fade = int(0.03 * RATE)
    mix[-fade:] *= np.linspace(1, 0, fade)[:, None]
    mix *= 0.7 / max(0.7, np.abs(mix).max())
    soundfile.write(target, mix.astype(np.float32), RATE)
    print(f"{target}: {count} alerts in {SECONDS} s, peak {np.abs(mix).max():.2f}")


if __name__ == "__main__":
    main()
