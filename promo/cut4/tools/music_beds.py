"""Cuts the film's music to the marks in timeline.json, from the Musopen Symphony's public domain recordings of
Grieg's Peer Gynt Suite No. 1 (Morning Mood, Anitra's Dance and In the Hall of the Mountain King):

    python3 tools/make_scenes.py . && python3 tools/music_beds.py .

Each bed is one file with its fades and its level under the voices already in it, so the film only places it."""

import json
import subprocess
import sys
from pathlib import Path

PROJECT = Path(sys.argv[1])
MUSIC = PROJECT / "assets/audio/music"
MORNING, MOUNTAIN, ANITRA = MUSIC / "morning.flac", MUSIC / "mountain_king.flac", MUSIC / "anitra.flac"
# Where things happen in the recordings: Morning Mood's sunrise is whole at 49.2 s;
# the Mountain King is at full cry from 101.3 s; Anitra's Dance has its longest unbroken stretch from 97 s.
SUNRISE, BREAKS_LOOSE, DANCE = 49.2, 101.3, 97.0
RAMP = 0.3


def dip(start: float, end: float, level: float) -> str:
    """A gain that is 1 outside the stretch and level inside it, eased in and out, as an ffmpeg expression."""
    return f"(1-{1 - level:g}*min(1\\,max(0\\,(t-{start - RAMP:g})/{RAMP}))*min(1\\,max(0\\,({end + RAMP:g}-t)/{RAMP})))"


def cut(source: Path, name: str, starts: float, seconds: float, filters: str) -> None:
    target = MUSIC / f"{name}.m4a"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-ss", f"{starts:g}", "-t", f"{seconds:g}", "-i", str(source), "-af", filters, "-ar", "48000", "-c:a", "aac", "-b:a", "192k", str(target)], check=True)
    print(f"{target.name}: {seconds:g} s from {starts:g} s of {source.stem}")


def main() -> None:
    beds = json.loads((PROJECT / "timeline.json").read_text())["beds"]
    nature = beds["mm_nature"]
    cut(MORNING, "mm_nature", 0, nature["seconds"], f"volume=5dB,afade=t=in:d=0.4,afade=t=out:st={nature['seconds'] - 1.2:g}:d=1.2")
    # The Mountain King is placed so that it breaks loose as the last voice ends, and sits under each voice before.
    takeover = beds["mk_takeover"]
    lead = takeover["explodes"] - takeover["start"]
    under = "*".join(dip(start - takeover["start"], end - takeover["start"], 0.5) for start, end in takeover["voices"] if end > takeover["start"])
    cut(MOUNTAIN, "mk_takeover", BREAKS_LOOSE - lead, takeover["seconds"], f"afade=t=in:d=1.5,volume='{under}':eval=frame,alimiter=limit=0.8:level=false")
    # Morning Mood's sunrise is whole as the name is: quiet under the last words before it, a bed after it.
    reveal = beds["mm_reveal"]
    whole = reveal["name_whole"] - reveal["start"]
    spoken = dip(-1, reveal["voice_ends"] - reveal["start"] - 0.4, 0.5)
    bed = dip(whole + 2.6, reveal["seconds"] + 1, 0.8)
    cut(MORNING, "mm_reveal", SUNRISE - whole, reveal["seconds"], f"volume=-1.5dB,afade=t=in:d=1.2,volume='{spoken}*{bed}':eval=frame,afade=t=out:st={reveal['seconds'] - 1.6:g}:d=1.6")
    # The tour gets the suite's light, quick dance. Its loudness range is narrowed so its soft passages are heard.
    tour = beds["anitra_tour"]
    cut(ANITRA, "anitra_tour", DANCE, tour["seconds"], f"loudnorm=I=-19:LRA=6:TP=-3,volume=-2dB,afade=t=in:d=1.2,afade=t=out:st={tour['seconds'] - 2.2:g}:d=2.2")
    ending = beds["mm_ending"]
    # At the end the sunrise is whole as the tagline arrives on the real mountains.
    cut(MORNING, "mm_ending", SUNRISE - ending["sunrise_at"], ending["seconds"], f"volume=-1.5dB,afade=t=in:d=1.0,afade=t=out:st={ending['seconds'] - 3:g}:d=3")


if __name__ == "__main__":
    main()
