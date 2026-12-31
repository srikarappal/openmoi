"""Makes the sound of a calm shore for the day film: noise shaped into slow waves that rise fast and fall slowly.

    uv run --with numpy python tools/surf.py assets/audio/surf.m4a 20
"""

import subprocess
import sys

import numpy as np

RATE = 48_000


def main() -> None:
    target, seconds = sys.argv[1], float(sys.argv[2])
    count = int(seconds * RATE)
    noise = np.random.default_rng(7).standard_normal((count, 2))
    # Pink-ish noise: a running mean takes the hiss out and leaves the wash.
    wash = np.cumsum(noise, axis=0)
    wash = wash[240:] - wash[:-240]
    wash = np.vstack([wash, wash[:240]]) / np.abs(wash).max()
    clock = np.arange(count) / RATE
    swell = np.zeros(count)
    for start, length in ((0.0, 6.4), (2.9, 7.1), (5.8, 6.2), (9.3, 7.4), (12.6, 6.6), (15.9, 7.0), (19.1, 6.3)):
        phase = np.clip((clock - start) / length, 0, 1)
        swell += np.where(phase < 0.22, phase / 0.22, np.exp(-3.2 * (phase - 0.22))) * (phase < 1)
    sound = wash * (0.25 + 0.75 * swell / swell.max())[:, None]
    sound = (sound / np.abs(sound).max() * 0.5).astype(np.float32)
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "f32le", "-ar", str(RATE), "-ac", "2", "-i", "-", "-af", "highpass=f=120,lowpass=f=4200,afade=t=in:d=0.6", "-c:a", "aac", "-b:a", "128k", target], input=sound.tobytes(), check=True)
    print(f"{target}: {seconds:g} s of surf")


if __name__ == "__main__":
    main()
