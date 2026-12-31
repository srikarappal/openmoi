"""Speaks a text in a human voice (Orpheus) with MLX, on this Mac and nowhere else.

openMoi runs this file through uv with the mlx-audio package, never inside the brain's own process:

    voice_orpheus.py --text-file words.txt --out clip.wav     one clip, as a 16 bit WAV
    voice_orpheus.py --prepare                                fetches the model once and says a line, to see it works

The model (about 2.5 GB) is kept in the usual Hugging Face cache of this Mac. Whatever files the generator writes
are joined into the one file asked for, so this does not depend on how it names them.
"""

import argparse
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

MODEL = "mlx-community/orpheus-3b-0.1-ft-4bit"
VOICE = "tara"
TEST_LINE = "Good morning. This is the voice openMoi will read to you with."


def generate(text: str, folder: Path, voice: str) -> list[Path]:
    """Runs the generator for one text; the WAV files it wrote, in order."""
    asked = [sys.executable, "-m", "mlx_audio.tts.generate", "--model", MODEL, "--voice", voice, "--text", text, "--output_path", str(folder), "--file_prefix", "clip", "--audio_format", "wav"]
    done = subprocess.run(asked, capture_output=True, text=True, check=False)
    clips = sorted(folder.glob("*.wav"))
    if done.returncode != 0 or not clips:
        sys.exit((done.stderr or done.stdout or "the voice wrote no sound").strip()[-600:])
    return clips


def joined(clips: list[Path], out: Path) -> None:
    """Every clip one after another in one WAV file, with the first one's rate and width."""
    with wave.open(str(clips[0]), "rb") as first:
        params = first.getparams()
    with wave.open(str(out), "wb") as whole:
        whole.setparams(params)
        for clip in clips:
            with wave.open(str(clip), "rb") as part:
                whole.writeframes(part.readframes(part.getnframes()))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--text-file")
    parser.add_argument("--out")
    parser.add_argument("--voice", default=VOICE)
    parser.add_argument("--prepare", action="store_true")
    asked = parser.parse_args()
    with tempfile.TemporaryDirectory() as folder:
        if asked.prepare:
            generate(TEST_LINE, Path(folder), asked.voice)
            return
        if not asked.text_file or not asked.out:
            sys.exit("voice_orpheus.py needs --text-file and --out, or --prepare")
        joined(generate(Path(asked.text_file).read_text(encoding="utf-8"), Path(folder), asked.voice), Path(asked.out))


if __name__ == "__main__":
    main()
