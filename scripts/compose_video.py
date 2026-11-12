#!/usr/bin/env python3
"""Turns a recording made by shell/tests/e2e/recorder.ts into an mp4.

    python3 scripts/compose_video.py <recording folder> <out.mp4>
    python3 scripts/compose_video.py <recording folder> <out.png> --still     (the first capture as one picture)

The folder holds manifest.json (the window size and, per capture, its time, caption and layers) and each layer as a
JPEG. Every capture is the app's window put together from its parts: the chrome page, then each visible view at its
place. A caption band under the window says what is happening. Waits the recording marked fast play ten times faster.
"""

import json
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

FPS = 10
CAPTION_HEIGHT = 64
FAST = 10.0
LAST_SECONDS = 2.0
FONT_PATHS = ("/System/Library/Fonts/SFNS.ttf", "/System/Library/Fonts/Helvetica.ttc", "/Library/Fonts/Arial.ttf")


def font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for path in FONT_PATHS:
        if Path(path).exists():
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def composed(folder: Path, capture: dict, width: int, height: int, title: str, text_font, small_font) -> Image.Image:
    frame = Image.new("RGB", (width, height + CAPTION_HEIGHT), (24, 24, 27))
    for layer in capture["layers"]:
        image = Image.open(folder / layer["file"]).convert("RGB")
        if image.size != (layer["width"], layer["height"]):
            image = image.resize((layer["width"], layer["height"]), Image.LANCZOS)
        frame.paste(image, (layer["x"], layer["y"]))
    draw = ImageDraw.Draw(frame)
    draw.text((20, height + 10), title, font=small_font, fill=(161, 161, 170))
    if capture.get("fast"):
        draw.text((width - 150, height + 10), "fast forward x10", font=small_font, fill=(250, 204, 21))
    draw.text((20, height + 30), capture.get("caption", ""), font=text_font, fill=(250, 250, 250))
    return frame


def main(folder: Path, target: Path, still_only: bool = False) -> None:
    manifest = json.loads((folder / "manifest.json").read_text())
    width, height = manifest["width"], manifest["height"]
    captures = manifest["captures"]
    if not captures:
        sys.exit("nothing was captured")
    text_font, small_font = font(20), font(13)
    if still_only:
        target.parent.mkdir(parents=True, exist_ok=True)
        composed(folder, captures[0], width, height, manifest["title"], text_font, small_font).save(target)
        return
    with tempfile.TemporaryDirectory() as scratch:
        written = 0
        owed = 0.0
        for index, capture in enumerate(captures):
            lasts = captures[index + 1]["at"] - capture["at"] if index + 1 < len(captures) else LAST_SECONDS
            owed += lasts * FPS / (FAST if capture.get("fast") else 1.0)
            if owed < 1:
                continue
            frame = composed(folder, capture, width, height, manifest["title"], text_font, small_font)
            while owed >= 1:
                frame.save(Path(scratch) / f"frame_{written:05d}.png")
                written += 1
                owed -= 1
        target.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            ["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(FPS), "-i", str(Path(scratch) / "frame_%05d.png"),
             "-vf", "pad=ceil(iw/2)*2:ceil(ih/2)*2", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(target)],
            check=True,
        )
    print(f"{target} ({written / FPS:.1f} s)")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]), "--still" in sys.argv)
