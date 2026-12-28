"""The film's music and sound, made from its plan.

Everything is synthesized here: drums, bass, pads, plucks, bells and every effect. The plan says where each section
starts and what should sound when (a slam on a cut, a tick per typed letter, a riser into a hit), so the score
follows any re-edit of the picture. Run:

    uv run --with numpy --with scipy python promo/score.py plan.json score.wav
    uv run --with numpy --with scipy python promo/score.py plan.json score.wav bed.wav

With a bed (a piece of music cut to the film's grid by bed.py) the synthesized band steps aside from the mark onward:
the first act keeps its own harsh sound, the bed comes in at the mark, is closed down to a murmur through the quiet
part and opens again for the ending. The effects tied to the picture stay on top.
"""

import json
import sys

import numpy as np
from scipy import signal
from scipy.io import wavfile

RATE = 48_000
BEAT = 0.5
RNG = np.random.default_rng(11)
# How loud a bed of music sits under the effects, as its average level.
BED_LEVEL = 0.2
# Chords by name: the notes a pad holds (as MIDI numbers) and the bass under them.
CHORDS = {
    "Dm": ([50, 53, 57, 64], 38),
    "Bb": ([46, 50, 53, 60], 34),
    "F": ([53, 57, 60, 67], 41),
    "C": ([48, 52, 55, 62], 36),
    "Fhigh": ([53, 57, 60, 64, 67], 41),
}


def hertz(midi: float) -> float:
    return 440.0 * 2 ** ((midi - 69) / 12)


def seconds(length: float) -> np.ndarray:
    return np.arange(int(length * RATE)) / RATE


def decay(length: float, tau: float) -> np.ndarray:
    return np.exp(-seconds(length) / tau)


def shaped(length: float, attack: float, release: float) -> np.ndarray:
    """An envelope that rises, holds and falls."""
    time = seconds(length)
    return np.clip(time / max(attack, 1e-4), 0, 1) * np.clip((length - time) / max(release, 1e-4), 0, 1)


def filtered(sound: np.ndarray, kind: str, cutoff: float | tuple[float, float], order: int = 2) -> np.ndarray:
    return signal.sosfilt(signal.butter(order, cutoff, kind, fs=RATE, output="sos"), sound)


def saw(frequency: float, length: float, phase: float = 0.0) -> np.ndarray:
    return 2 * ((frequency * seconds(length) + phase) % 1) - 1


def sine(frequency: float, length: float) -> np.ndarray:
    return np.sin(2 * np.pi * frequency * seconds(length))


def hiss(length: float) -> np.ndarray:
    return RNG.uniform(-1, 1, int(length * RATE))


def glide(start: float, end: float, length: float, tau: float) -> np.ndarray:
    """A tone that falls (or climbs) from start to end, as a phase to take the sine of."""
    pitch = end + (start - end) * np.exp(-seconds(length) / tau)
    return np.sin(2 * np.pi * np.cumsum(pitch) / RATE)


def put(bus: np.ndarray, sound: np.ndarray, at: float, gain: float = 1.0, pan: float = 0.0) -> None:
    """Add a sound to a stereo bus at a time; a mono sound is panned, a stereo one kept as it is."""
    start = int(round(at * RATE))
    if start >= len(bus) or start < 0:
        return
    sound = sound[: len(bus) - start]
    if sound.ndim == 1:
        angle = (pan + 1) * np.pi / 4
        sound = np.stack([sound * np.cos(angle), sound * np.sin(angle)], axis=1) * 1.414
    bus[start : start + len(sound)] += sound * gain


# ---------------------------------------------------------------------------------------------------------------
# Instruments


def kick(hard: bool = False) -> np.ndarray:
    body = glide(190, 50, 0.36, 0.03) * decay(0.36, 0.14 if hard else 0.11)
    knock = filtered(hiss(0.04), "bandpass", (1100, 4200)) * decay(0.04, 0.006)
    sound = np.tanh(body * (4.0 if hard else 2.0))
    sound[: len(knock)] += knock * (0.9 if hard else 0.6)
    return sound * 0.9


def clap() -> np.ndarray:
    sound = np.zeros(int(0.32 * RATE))
    for offset, level in ((0.0, 0.8), (0.011, 0.7), (0.023, 1.0)):
        burst = filtered(hiss(0.28), "bandpass", (900, 3600)) * decay(0.28, 0.008 if offset < 0.02 else 0.085)
        start = int(offset * RATE)
        sound[start : start + len(burst)] += burst[: len(sound) - start] * level
    return sound


def hat(open_hat: bool = False) -> np.ndarray:
    length = 0.3 if open_hat else 0.07
    return filtered(hiss(length), "highpass", 7500) * decay(length, 0.09 if open_hat else 0.018)


def shaker() -> np.ndarray:
    return filtered(hiss(0.06), "bandpass", (4000, 9000)) * shaped(0.06, 0.012, 0.04)


def bass_note(midi: int, length: float) -> np.ndarray:
    frequency = hertz(midi)
    tone = sine(frequency, length) * 0.5 + filtered(saw(frequency, length) + saw(frequency * 2.005, length) * 0.7, "lowpass", 1200) * 0.6
    return np.tanh(tone * 1.3) * shaped(length, 0.006, 0.05)


def pad(notes: list[int], length: float, bright: float = 1600) -> np.ndarray:
    """Detuned saws on every note, opened slowly; left and right hold different detunings for width."""
    sides = []
    for cents in ((-13, -5, 4, 11), (-9, -2, 7, 14)):
        side = np.zeros(int(length * RATE))
        for midi in notes:
            for cent in cents:
                side += saw(hertz(midi + cent / 100), length, RNG.uniform())
        sides.append(filtered(side / (len(notes) * 4), "lowpass", bright * 1.5))
    return np.stack(sides, axis=1) * shaped(length, min(0.5, length / 3), min(0.9, length / 3))[:, None]


def pluck(midi: float, length: float = 0.32, bright: float = 1.0) -> np.ndarray:
    frequency = hertz(midi)
    raw = saw(frequency, length) * 0.6 + np.sign(sine(frequency * 1.003, length)) * 0.3
    envelope = decay(length, 0.085)
    sound = filtered(raw, "lowpass", 900) * (1 - envelope * bright) + filtered(raw, "lowpass", 5200) * envelope * bright
    return sound * envelope


def bell(midi: float, length: float = 1.6) -> np.ndarray:
    frequency = hertz(midi)
    time = seconds(length)
    wobble = 3.6 * np.exp(-time / 0.16) * np.sin(2 * np.pi * frequency * 3.51 * time)
    return np.sin(2 * np.pi * frequency * time + wobble) * np.exp(-time / 0.55)


def soft_key(midi: float, length: float = 1.4) -> np.ndarray:
    frequency = hertz(midi)
    return (sine(frequency, length) + 0.32 * sine(frequency * 2, length) + 0.1 * sine(frequency * 3, length)) * decay(length, 0.5) * shaped(length, 0.004, 0.2)


# ---------------------------------------------------------------------------------------------------------------
# Effects, one per kind of cue in the plan


def fx_boom(power: float) -> tuple[np.ndarray, float]:
    low = glide(125, 47, 1.6, 0.09) * decay(1.6, 0.3)
    crack = filtered(hiss(1.6), "bandpass", (150, 5000)) * decay(1.6, 0.22)
    return np.tanh((low * 0.8 + crack * 0.8) * power * 1.5), 0.85


def fx_slam(power: float) -> tuple[np.ndarray, float]:
    low = glide(140, 52, 0.3, 0.05) * decay(0.3, 0.085)
    crack = filtered(hiss(0.3), "bandpass", (1000, 6500)) * decay(0.3, 0.024)
    return np.tanh((low * 1.2 + crack * 0.55) * (0.6 + power)), 0.62


def fx_thud(power: float) -> tuple[np.ndarray, float]:
    return (filtered(glide(96, 48, 0.6, 0.1) * decay(0.6, 0.15), "lowpass", 400) + filtered(hiss(0.6), "bandpass", (300, 1500)) * decay(0.6, 0.02) * 0.3) * power, 0.62


def fx_whoosh(power: float) -> tuple[np.ndarray, float]:
    length = 0.62
    swell = np.sin(np.pi * seconds(length) / length) ** 2
    along = seconds(length) / length
    air = hiss(length)
    sound = (filtered(air, "bandpass", (300, 1400)) * (1 - along) + filtered(air, "bandpass", (1800, 8000)) * along) * swell
    angle = along * np.pi / 2
    return np.stack([sound * np.cos(angle), sound * np.sin(angle)], axis=1) * 1.3 * power, 0.5


def fx_strike(power: float) -> tuple[np.ndarray, float]:
    scratch = filtered(hiss(0.2), "highpass", 2800) * shaped(0.2, 0.004, 0.16) ** 2
    zip_down = glide(3200, 700, 0.2, 0.04) * decay(0.2, 0.05) * 0.25
    return (scratch + zip_down) * power, 0.5


def fx_key(power: float) -> tuple[np.ndarray, float]:
    click = filtered(hiss(0.03), "bandpass", (1700, 5200)) * decay(0.03, 0.0035)
    thock = sine(RNG.uniform(150, 210), 0.03) * decay(0.03, 0.011)
    return (click * 0.8 + thock) * RNG.uniform(0.75, 1.1) * power, 0.34


def fx_enter(power: float) -> tuple[np.ndarray, float]:
    thock = sine(120, 0.5) * decay(0.5, 0.03) + filtered(hiss(0.5), "bandpass", (900, 3000)) * decay(0.5, 0.006) * 0.6
    return thock + bell(81, 0.5) * 0.16, 0.5


def fx_glitch(power: float) -> tuple[np.ndarray, float]:
    length = 0.22
    steps = RNG.uniform(-1, 1, int(length * RATE / 40) + 1)
    crushed = np.repeat(steps, 40)[: int(length * RATE)]
    gate = (np.sin(2 * np.pi * 37 * seconds(length)) > -0.2).astype(float)
    return filtered(crushed * gate, "highpass", 500) * power, 0.4


def fx_pop(power: float) -> tuple[np.ndarray, float]:
    return glide(520, 1250, 0.09, 0.03) * shaped(0.09, 0.003, 0.06) * power, 0.5


def fx_tap(power: float) -> tuple[np.ndarray, float]:
    return (sine(RNG.uniform(900, 1300), 0.03) * decay(0.03, 0.006) + filtered(hiss(0.03), "highpass", 5000) * decay(0.03, 0.003) * 0.5) * power, 0.3


def fx_tick(power: float) -> tuple[np.ndarray, float]:
    return (sine(2400, 0.05) * decay(0.05, 0.004) + sine(1150, 0.05) * decay(0.05, 0.008) * 0.5) * power, 0.45


def fx_chime(power: float) -> tuple[np.ndarray, float]:
    sound = np.zeros(int(1.5 * RATE))
    for offset, midi in ((0.0, 81), (0.09, 86)):
        note = bell(midi, 1.3)
        start = int(offset * RATE)
        sound[start : start + len(note)] += note
    return sound * power, 0.2


def fx_soft(power: float) -> tuple[np.ndarray, float]:
    return glide(420, 190, 0.4, 0.12) * decay(0.4, 0.12) * power, 0.2


# Effects with a pitch of their own, which would argue with a bed in another key.
PITCHED = ("chord", "chime", "soft")
EFFECTS = {"boom": fx_boom, "slam": fx_slam, "thud": fx_thud, "whoosh": fx_whoosh, "strike": fx_strike, "key": fx_key, "enter": fx_enter, "glitch": fx_glitch, "pop": fx_pop, "tap": fx_tap, "tick": fx_tick, "chime": fx_chime, "soft": fx_soft}
# How much of each effect goes to the room.
ROOM = {"boom": 0.5, "slam": 0.2, "thud": 0.25, "whoosh": 0.3, "strike": 0.2, "key": 0.08, "enter": 0.3, "glitch": 0.15, "pop": 0.3, "tap": 0.15, "tick": 0.5, "chime": 0.5, "soft": 0.4}


def riser(length: float) -> np.ndarray:
    """Air and three climbing tones that end where a hit lands."""
    along = seconds(length) / length
    air = filtered(hiss(length), "highpass", 700) * along**2.2 * 0.5
    tones = np.zeros(int(length * RATE))
    for start in (110.0, 164.8, 220.5):
        pitch = start * 2 ** (2.2 * along**1.6)
        tones += np.sin(2 * np.pi * np.cumsum(pitch) / RATE)
    return air + filtered(tones, "lowpass", 5000) * along**1.8 * 0.14


# ---------------------------------------------------------------------------------------------------------------
# The arrangement


def bar_chords(plan_sections: dict[str, float]) -> list[tuple[float, str, str]]:
    """Every bar of the film that has harmony: when it starts, its chord and how full the band is."""
    found: list[tuple[float, str, str]] = []
    layout = [
        ("groove", ["Dm", "Dm"], ["lift", "lift"]),
        ("words", ["Dm", "Bb", "F", "C"] * 4, ["drive"] * 8 + ["full"] * 8),
        ("sites", ["Dm", "Bb", "F", "C"] * 2, ["full"] * 8),
        ("forms", ["F", "C", "Dm", "Bb"] * 4 + ["Bb", "C"], ["lift"] * 2 + ["peak"] * 10 + ["full"] * 2 + ["build"] + ["peak"] * 3),
        ("yours", ["Dm", "Bb", "F", "C", "Dm", "Bb", "F", "C", "C"], ["calm"] * 8 + ["swell"]),
        ("finale", ["C", "C"], ["roll", "roll"]),
        ("resolve", ["Fhigh", "Bb", "Fhigh", "Bb", "Fhigh", "Fhigh"], ["grand"] * 4 + ["last"] * 2),
    ]
    for name, chords, levels in layout:
        for index, (chord, level) in enumerate(zip(chords, levels)):
            found.append((plan_sections[name] + index * 4 * BEAT, chord, level))
    return found


def play_bar(buses: dict[str, np.ndarray], at: float, chord: str, level: str, kicks: list[float]) -> None:
    notes, root = CHORDS[chord]
    bar = 4 * BEAT
    drums, music, room = buses["drums"], buses["music"], buses["room"]
    calm = level in ("calm", "swell", "last")
    # Pad: always there, brighter as the band fills.
    bright = {"lift": 1500, "drive": 1700, "full": 2200, "peak": 2900, "build": 3400, "calm": 1300, "swell": 2400, "roll": 3200, "grand": 3400, "last": 2000}[level]
    held = pad(notes, bar + 0.6, bright)
    put(music, held, at, 0.42 if not calm else 0.46)
    put(room, held, at, 0.12)
    # Bass.
    if calm:
        put(music, bass_note(root, bar), at, 0.26)
    elif level in ("grand",):
        put(music, bass_note(root, bar), at, 0.38)
    else:
        for eighth in range(8):
            jump = 12 if eighth in (3, 7) and level in ("full", "peak", "build") else 0
            put(music, bass_note(root + jump, BEAT / 2 * 0.92), at + eighth * BEAT / 2, 0.34 if eighth % 2 == 0 else 0.28)
    # Drums.
    if level in ("lift", "drive", "full", "peak", "build"):
        for beat in range(4):
            kicks.append(at + beat * BEAT)
            put(drums, kick(), at + beat * BEAT, 0.6)
        for beat in (1, 3):
            put(drums, clap(), at + beat * BEAT, 0.66)
            put(room, clap(), at + beat * BEAT, 0.16)
    if level in ("drive", "full", "peak", "build"):
        for beat in range(4):
            put(drums, hat(level != "drive" and beat == 3), at + beat * BEAT + BEAT / 2, 0.36, 0.25)
    if level in ("full", "peak", "build"):
        for sixteenth in range(16):
            put(drums, shaker(), at + sixteenth * BEAT / 4, 0.19 if sixteenth % 2 else 0.1, -0.3)
    if level == "grand":
        kicks.append(at)
        put(drums, kick(), at, 0.7)
        put(drums, clap(), at + 2 * BEAT, 0.75)
        put(room, clap(), at + 2 * BEAT, 0.35)
        put(drums, kick(), at + 2.5 * BEAT, 0.5)
        for beat in range(4):
            put(drums, hat(beat == 3), at + beat * BEAT + BEAT / 2, 0.3, 0.25)
    if level == "roll":
        for beat in range(4):
            kicks.append(at + beat * BEAT)
            put(drums, kick(), at + beat * BEAT, 0.6)
    # Plucks: an arpeggio over the chord, busier as the band fills.
    order = [0, 2, 1, 3, 2, 1, 3, 2]
    if level in ("drive", "full", "peak", "build"):
        steps = 8 if level == "drive" else 16
        for step in range(steps):
            midi = notes[order[step % 8] % len(notes)] + (24 if step % 8 in (3, 6) else 12)
            played = pluck(midi, 0.3, 1.0 if level in ("peak", "build") else 0.7)
            when = at + step * bar / steps
            put(music, played, when, 0.44 if step % 4 == 0 else 0.32, 0.35 if step % 2 else -0.35)
            put(buses["echo"], played, when, 0.24, 0.35 if step % 2 else -0.35)
    if level in ("peak", "grand"):
        for beat, index in ((0, 0), (1.5, 2), (2.5, 3 if len(notes) > 3 else 1)):
            rung = bell(notes[index % len(notes)] + 24, 1.4)
            put(music, rung, at + beat * BEAT, 0.17)
            put(room, rung, at + beat * BEAT, 0.12)
    if calm:
        for beat, index in ((0, 0), (1, 2), (2, 1), (3, 3)):
            key = soft_key(notes[index % len(notes)] + 12)
            put(music, key, at + beat * BEAT, 0.3, 0.3 if beat % 2 else -0.3)
            put(room, key, at + beat * BEAT, 0.2)


def the_feed(buses: dict[str, np.ndarray], start: float, kicks: list[float]) -> None:
    """The feed that is not yours: a drone, a hard kick, something high that will not resolve."""
    length = 40 * BEAT
    drone = (sine(hertz(26), length + 4.5) * 0.3 + filtered(saw(hertz(38), length + 4.5) + saw(hertz(38.08), length + 4.5) + saw(hertz(50.05), length + 4.5) * 0.6, "lowpass", 520) * 0.5) * shaped(length + 4.5, 3.0, 0.05)
    put(buses["fx"], drone, start - 4.0, 0.3)
    time = seconds(length)
    nag = (sine(hertz(86), length) + sine(hertz(87), length)) * (0.5 + 0.5 * np.sin(2 * np.pi * 6 * time)) * (time / length) ** 2.5
    put(buses["fx"], filtered(nag, "lowpass", 3800), start, 0.045)
    put(buses["room"], filtered(nag, "lowpass", 3800), start, 0.08)
    beats: list[float] = [float(beat) for beat in range(0, 8)] + [float(beat) for beat in range(20, 28)] + [float(beat) for beat in range(32, 36)]
    beats += [36 + half / 2 for half in range(4)] + [38 + quarter / 4 for quarter in range(6)]
    for beat in beats:
        kicks.append(start + beat * BEAT)
        put(buses["drums"], kick(True), start + beat * BEAT, 0.62)
        for sixteenth in range(4):
            if beat < 36:
                put(buses["drums"], filtered(hat(), "lowpass", 9000), start + (beat + sixteenth / 4) * BEAT, 0.16, 0.4)
    # A heartbeat under the quiet lines.
    for beat in range(12, 20, 2):
        for offset, level in ((0.0, 0.7), (0.56, 0.45)):
            put(buses["fx"], fx_thud(level)[0], start + (beat + offset) * BEAT, 0.8)


def room_sound(dry: np.ndarray) -> np.ndarray:
    """The room every sound sent to it is heard in: a long soft tail, different in each ear."""
    wet = np.zeros_like(dry)
    for side in range(2):
        tail = filtered(filtered(hiss(2.6) * decay(2.6, 0.75), "lowpass", 6200), "highpass", 240)
        wet[:, side] = signal.fftconvolve(dry[:, side], tail / np.sqrt(np.sum(tail**2)), mode="full")[: len(dry)]
    return wet


def echoes(dry: np.ndarray) -> np.ndarray:
    """A dotted eighth echo that crosses from ear to ear."""
    wet = np.zeros_like(dry)
    step = int(0.375 * RATE)
    for tap in range(1, 6):
        moved = np.roll(dry, tap * step, axis=0)
        moved[: tap * step] = 0
        wet += (moved[:, ::-1] if tap % 2 else moved) * 0.5**tap
    return filtered(wet.T, "lowpass", 3800).T


def lay_bed(bed: np.ndarray, sections: dict[str, float], count: int) -> np.ndarray:
    """The bed from the mark to the end: wide open while the film runs flat out, closed to a murmur through the quiet
    part, opening over the build so that it is all there again on the last line."""
    time = np.arange(count) / RATE
    placed = np.zeros((count, 2))
    start = int(sections["groove"] * RATE)
    bed = bed[: count - start] * (BED_LEVEL / (np.sqrt(np.mean(bed**2)) + 1e-9))
    placed[start : start + len(bed)] = bed
    murmur = filtered(placed.T, "lowpass", 520, 4).T
    closing = np.clip((time - sections["yours"]) / 1.2, 0, 1)
    opening = np.clip((time - sections["finale"]) / (sections["resolve"] - sections["finale"]), 0, 1) ** 2.2
    closed = (closing * (1 - opening))[:, None]
    return placed * (1 - closed) + murmur * closed * 1.25


def make_score(plan: dict, bed: np.ndarray | None = None) -> np.ndarray:
    total = plan["seconds"] + 0.5
    count = int(total * RATE)
    buses = {name: np.zeros((count, 2)) for name in ("drums", "music", "fx", "room", "echo")}
    sections = {event["name"]: event["time"] for event in plan["events"] if event["kind"] == "section"}
    kicks: list[float] = []
    booms = [event["time"] for event in plan["events"] if event["kind"] == "boom"]
    # Open: a low hum under the first two lines.
    hum = sine(hertz(26), 4.4) * shaped(4.4, 2.5, 0.3)
    put(buses["fx"], hum + filtered(saw(hertz(38), 4.4), "lowpass", 400) * shaped(4.4, 2.5, 0.3) * 0.4, 0, 0.2)
    the_feed(buses, sections["feed"], kicks)
    if bed is None:
        for at, chord, level in bar_chords(sections):
            play_bar(buses, at, chord, level, kicks)
    # A snare roll that tightens into the last hit.
    roll_start = sections["finale"]
    for step, gap in enumerate([0.25] * 8 + [0.125] * 8 + [0.0625] * 16):
        offset = sum(([0.25] * 8 + [0.125] * 8 + [0.0625] * 16)[:step])
        put(buses["drums"], clap(), roll_start + offset * 2, 0.22 + 0.4 * (offset / 4))
    # Cues from the picture.
    for event in plan["events"]:
        kind, at, power = event["kind"], event["time"], event.get("power", 1)
        if bed is not None and kind in PITCHED:
            continue
        if kind in EFFECTS:
            sound, gain = EFFECTS[kind](power)
            pan = RNG.uniform(-0.25, 0.25) if kind in ("key", "tap") else 0.0
            put(buses["fx"], sound, at, gain, pan)
            put(buses["room"], sound, at, gain * ROOM[kind], pan)
        elif kind == "rise" and power > 0:
            climb = riser(power * BEAT)
            put(buses["fx"], climb, at - power * BEAT, 0.5)
            put(buses["room"], climb, at - power * BEAT, 0.2)
        elif kind == "chord":
            chord = next((name for start, name, _ in reversed(bar_chords(sections)) if start <= at + 0.01), "Dm")
            stab = pad([note + 12 for note in CHORDS[chord][0]], 2.4, 5200) * decay(2.4, 0.7)[:, None]
            put(buses["fx"], stab, at, 0.5)
            put(buses["room"], stab, at, 0.3)
            for index, note in enumerate(CHORDS[chord][0][:3]):
                put(buses["room"], bell(note + 24, 1.6), at + index * 0.07, 0.1)
    # The band breathes with the kick and steps back for a beat before every big hit.
    time = np.arange(count) / RATE
    duck = np.ones(count)
    for at in kicks:
        start = int(at * RATE)
        stop = min(count, start + int(0.4 * RATE))
        duck[start:stop] = np.minimum(duck[start:stop], 1 - 0.55 * np.exp(-(time[start:stop] - at) / 0.13))
    gap = np.ones(count)
    for at in booms:
        if at > sections["groove"] + 1:
            # A bed is cut for half a beat only, except before the last line, where everything stops to breathe.
            held = BEAT if bed is None or abs(at - sections["resolve"]) < 0.01 else BEAT / 2
            start, stop = int((at - held) * RATE), int(at * RATE)
            gap[start:stop] = np.linspace(1, 0.0, stop - start) ** 0.5
            lift = filtered(hiss(BEAT)[::-1] * decay(BEAT, 0.16), "highpass", 3000)[::-1]
            put(buses["fx"], lift, at - BEAT, 0.3)
    # Silence where the picture asks for it, then the fade at the very end.
    hush = np.ones(count)
    for event in plan["events"]:
        if event["kind"] == "silence":
            start, stop = int(event["time"] * RATE), int((event["time"] + event["power"] * BEAT) * RATE)
            hush[start:stop] = 0
    fade = np.clip((plan["seconds"] - 0.15 - time) / 1.6, 0, 1) ** 1.5
    music = buses["music"] * (duck * gap * hush)[:, None]
    drums = buses["drums"] * (gap * hush)[:, None]
    echo = echoes(buses["echo"] * (gap * hush)[:, None])
    wet = room_sound(buses["room"])
    if bed is not None:
        music = music + lay_bed(bed, sections, count) * (gap * hush)[:, None]
    whole = drums + music + buses["fx"] + echo * 0.9 + wet * 0.55
    whole = filtered(whole.T, "highpass", 28).T * fade[:, None]
    whole = np.tanh(whole * 0.8)
    return whole / np.max(np.abs(whole)) * 0.92


def main() -> None:
    plan_path, out_path = sys.argv[1], sys.argv[2]
    with open(plan_path) as handle:
        plan = json.load(handle)
    bed = None
    if len(sys.argv) > 3:
        bed_rate, bed = wavfile.read(sys.argv[3])
        if bed_rate != RATE:
            raise SystemExit(f"{sys.argv[3]} is at {bed_rate} Hz: cut it with bed.py, which writes {RATE}")
        bed = bed.astype(np.float64)
    score = make_score(plan, bed)
    wavfile.write(out_path, RATE, score.astype(np.float32))
    print(f"{out_path}: {len(score) / RATE:.1f} s, peak {np.max(np.abs(score)):.2f}, rms {np.sqrt(np.mean(score**2)):.3f}")


if __name__ == "__main__":
    main()
