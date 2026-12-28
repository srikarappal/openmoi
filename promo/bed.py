"""Cuts a piece of music you chose into a bed for the film.

The film is cut on a grid of 120 beats a minute. This finds the track's own beat grid, stretches the track by the
few percent that puts its beats on the film's, picks the phrase where it comes in strongest and writes the stretch
from there as the bed the score lays under the picture from the mark onward. Run:

    uv run --with librosa --with numpy --with soundfile python promo/bed.py track.mp3 plan.json bed.wav
"""

import json
import shutil
import subprocess
import sys

import librosa
import numpy as np
import soundfile
from scipy import signal

FILM_BPM = 120.0
RATE = 48_000
ANALYSIS_RATE = 22_050
HOP = 128
# A phrase is eight bars; music of this kind changes at phrase starts.
PHRASE_BEATS = 32
FFMPEG = shutil.which("ffmpeg") or "/opt/homebrew/bin/ffmpeg"


def onset_strength(sound: np.ndarray) -> np.ndarray:
    return librosa.onset.onset_strength(y=sound, sr=ANALYSIS_RATE, hop_length=HOP)


def kick_strength(sound: np.ndarray) -> np.ndarray:
    """Where the kick drum lands: rises in loudness below 150 Hz."""
    low = signal.sosfilt(signal.butter(4, 150, "lowpass", fs=ANALYSIS_RATE, output="sos"), sound)
    loud = np.sqrt(np.mean(librosa.util.frame(low, frame_length=HOP * 2, hop_length=HOP) ** 2, axis=0))
    return np.maximum(0.0, np.diff(loud, prepend=loud[0]))


def on_grid(strength: np.ndarray, bpm: float, first: float) -> float:
    """How much attack falls on a grid of beats."""
    frames_a_second = ANALYSIS_RATE / HOP
    period = 60.0 / bpm * frames_a_second
    steps = first * frames_a_second + period * np.arange(int(len(strength) / period) - 2)
    return float(strength[np.clip(steps.astype(int), 0, len(strength) - 1)].mean())


def fit_grid(strength: np.ndarray, guess_bpm: float) -> tuple[float, float]:
    """The tempo and the time of the first beat that put the most attack on the beats: a steady grid, as this music has."""
    frames_a_second = ANALYSIS_RATE / HOP
    best = (-1.0, guess_bpm, 0.0)
    for bpm in np.arange(guess_bpm - 3.0, guess_bpm + 3.0, 0.01):
        period = 60.0 / bpm * frames_a_second
        count = int(len(strength) / period) - 1
        steps = period * np.arange(count)
        for phase in np.linspace(0, period, 40, endpoint=False):
            score = float(strength[(phase + steps).astype(int)].mean())
            if score > best[0]:
                best = (score, float(bpm), float(phase / frames_a_second))
    return best[1], best[2]


def beat_levels(sound: np.ndarray, bpm: float, first: float) -> np.ndarray:
    """How loud each beat is."""
    period = 60.0 / bpm
    count = int((len(sound) / ANALYSIS_RATE - first) / period)
    edges = ((first + period * np.arange(count + 1)) * ANALYSIS_RATE).astype(int)
    return np.array([np.sqrt(np.mean(sound[start:stop] ** 2) + 1e-12) for start, stop in zip(edges[:-1], edges[1:])])


def phrase_offset(levels: np.ndarray) -> int:
    """Which beat phrases start on: the offset at which the big changes in loudness line up."""
    change = np.zeros(len(levels))
    for beat in range(8, len(levels) - 8):
        change[beat] = abs(levels[beat : beat + 8].mean() - levels[beat - 8 : beat].mean())
    return int(np.argmax([change[offset::PHRASE_BEATS].sum() for offset in range(PHRASE_BEATS)]))


def best_entry(levels: np.ndarray, offset: int, beats_needed: int) -> int:
    """The phrase start to come in on: loud for a long while after it and a step up from what came before."""
    starts = [beat for beat in range(offset, len(levels), PHRASE_BEATS) if beat + beats_needed <= len(levels)]
    if not starts:
        starts = [beat for beat in range(offset, len(levels), PHRASE_BEATS) if beat + PHRASE_BEATS * 2 <= len(levels)]
    top = np.percentile(levels, 95)
    scores = []
    for beat in starts:
        # The film runs flat out for 88 seconds after the mark: the quietest two bars in that stretch count most.
        flat_out = levels[beat : beat + 176]
        weakest = min(flat_out[index : index + 8].mean() for index in range(0, max(1, len(flat_out) - 8), 8)) / top
        after = levels[beat : beat + beats_needed].mean() / top
        before = levels[max(0, beat - 16) : beat].mean() / top if beat >= 16 else 0.0
        # The film ends on its biggest line: the track must still be at full strength there, not in its own fade.
        last = levels[beat + beats_needed - 26 : beat + beats_needed - 2]
        ending = last.mean() / top if len(last) else after
        scores.append(0.5 * weakest + 0.3 * after + 0.4 * ending + 0.25 * max(0.0, after - before))
    return starts[int(np.argmax(scores))]


def stretched(track: str, start: float, length: float, bpm: float) -> np.ndarray:
    """The track from start for length seconds of its own time, slowed or sped to the film's tempo."""
    tempo = FILM_BPM / bpm
    command = [FFMPEG, "-loglevel", "error", "-ss", f"{start:.4f}", "-t", f"{length:.4f}", "-i", track, "-af", f"rubberband=tempo={tempo:.6f}:pitch=1:transients=crisp", "-ar", str(RATE), "-ac", "2", "-f", "f32le", "-"]
    raw = subprocess.run(command, capture_output=True, check=True).stdout
    return np.frombuffer(raw, dtype=np.float32).reshape(-1, 2).astype(np.float64)


def grid_error(bed: np.ndarray) -> float:
    """How far, in seconds, the bed's beats sit from the film's half second grid (positive: late)."""
    mono = librosa.resample(bed.mean(axis=1), orig_sr=RATE, target_sr=ANALYSIS_RATE)
    strength = onset_strength(mono)
    frames_a_second = ANALYSIS_RATE / HOP
    period = 0.5 * frames_a_second
    steps = period * np.arange(int(len(strength) / period) - 1)
    shifts = np.arange(-int(0.06 * frames_a_second), int(0.06 * frames_a_second) + 1)
    scores = [strength[np.clip((shift + steps).astype(int), 0, len(strength) - 1)].mean() for shift in shifts]
    return float(shifts[int(np.argmax(scores))] / frames_a_second)


def main() -> None:
    track, plan_path, out = sys.argv[1], sys.argv[2], sys.argv[3]
    with open(plan_path) as handle:
        plan = json.load(handle)
    sections = {event["name"]: event["time"] for event in plan["events"] if event["kind"] == "section"}
    seconds_needed = plan["seconds"] - sections["groove"] + 1.0
    sound, _ = librosa.load(track, sr=ANALYSIS_RATE, mono=True)
    strength = onset_strength(sound)
    guess = float(np.atleast_1d(librosa.beat.beat_track(onset_envelope=strength, sr=ANALYSIS_RATE, hop_length=HOP)[0])[0])
    bpm, first = fit_grid(strength, guess)
    # The whole band follows the hats as readily as the kick. The hats sit between the beats: of the two grids
    # half a beat apart, the kick says which one the beat is on.
    kicks = kick_strength(sound)
    half = 30.0 / bpm
    if on_grid(kicks, bpm, first + half) > 1.15 * on_grid(kicks, bpm, first):
        first = (first + half) % (60.0 / bpm)
    levels = beat_levels(sound, bpm, first)
    offset = phrase_offset(levels)
    beats_needed = int(np.ceil(seconds_needed * FILM_BPM / 60))
    entry = best_entry(levels, offset, beats_needed)
    start = first + entry * 60.0 / bpm
    have = len(sound) / ANALYSIS_RATE - start
    bed = stretched(track, start, min(have, seconds_needed * FILM_BPM / bpm), bpm)
    # A track too short for the film goes round again from its entry, joined on a phrase.
    phrase = int(PHRASE_BEATS * 0.5 * RATE)
    wanted = int(seconds_needed * RATE)
    if len(bed) < wanted:
        loud = [np.sqrt(np.mean(bed[index : index + phrase] ** 2)) for index in range(0, len(bed) - phrase + 1, phrase)]
        # The last phrases of a track fade out: the round is closed before them.
        while len(loud) > 2 and loud[-1] < 0.8 * np.median(loud):
            loud.pop()
        once = bed[: len(loud) * phrase]
        bed = np.concatenate([once] * (wanted // len(once) + 1))
    bed = bed[:wanted]
    late = grid_error(bed)
    if abs(late) > 0.004:
        shift = int(round(late * RATE))
        bed = bed[shift:] if shift > 0 else np.concatenate([np.zeros((-shift, 2)), bed])
    soundfile.write(out, bed.astype(np.float32), RATE)
    print(f"{out}: {track} at {bpm:.2f} beats a minute, stretched {(FILM_BPM / bpm - 1) * 100:+.1f}%, enters at {start:.1f} s of the track (beat {entry}, phrases start on beat {offset}), {have:.0f} s of track from there, {len(bed) / RATE:.0f} s of bed, beats were {late * 1000:+.0f} ms off the grid, now {grid_error(bed) * 1000:+.0f} ms")


if __name__ == "__main__":
    main()
