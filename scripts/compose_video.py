#!/usr/bin/env python3
"""Turns a recording made by shell/tests/e2e/recorder.ts into an mp4.

    python3 scripts/compose_video.py <recording folder> <out.mp4>

The folder holds manifest.json and each captured layer as a JPEG. A capture is the app's window put together from its
parts: the chrome page, then each visible view at its place, at the screen's own sharpness. Marks say what the film
does over it: a caption under the window, a camera that moves in on a part of the window and back out, a pointer that
glides to where a click lands with a ring when it does, and waits nobody needs to watch in full, which play fast.
A still mark writes the frame at that moment as a PNG next to the video, for looking at closely.
"""

import bisect
import json
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

FPS = 30
OUT_WIDTH = 1920
CAPTION_HEIGHT = 96
FAST = 10.0
# A fast stretch plays at most this long, however long the wait was.
FAST_MAX_SECONDS = 4.0
ZOOM_SECONDS = 0.8
MOVE_SECONDS = 0.5
CLICK_SECONDS = 0.5
MAX_ZOOM = 2.4
END_SECONDS = 2.0
BACKGROUND = (24, 24, 27)
FONT_PATHS = ("/System/Library/Fonts/SFNS.ttf", "/System/Library/Fonts/Helvetica.ttc", "/Library/Fonts/Arial.ttf")
# The pointer's outline, with its tip at 0, 0.
POINTER = [(0, 0), (0, 26), (6, 20), (11, 31), (15, 29), (10, 19), (19, 19)]


def font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for path in FONT_PATHS:
        if Path(path).exists():
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def ease(share: float) -> float:
    """Slow, fast, slow: how a camera or a hand moves."""
    share = min(max(share, 0.0), 1.0)
    return share * share * (3 - 2 * share)


def blend(start: tuple[float, ...], end: tuple[float, ...], share: float) -> tuple[float, ...]:
    return tuple(a + (b - a) * share for a, b in zip(start, end, strict=True))


class Clock:
    """Film time for a moment of the recording: waits marked fast pass quickly."""

    def __init__(self, marks: list[dict], end: float):
        self.spans: list[tuple[float, float, float, float]] = []
        edges = [(mark["at"], mark["on"]) for mark in marks if mark["kind"] == "fast"]
        moment, film, fast = 0.0, 0.0, False
        for at, on in [*edges, (end, False)]:
            at = min(max(at, moment), end)
            if at > moment:
                speed = max(FAST, (at - moment) / FAST_MAX_SECONDS) if fast else 1.0
                self.spans.append((moment, at, speed, film))
                film += (at - moment) / speed
                moment = at
            fast = on
        self.length = film

    def film(self, moment: float) -> float:
        for start, end, speed, film in self.spans:
            if moment <= end:
                return film + (max(moment, start) - start) / speed
        return self.length

    def moment(self, film: float) -> tuple[float, bool]:
        """The moment of the recording a film time shows, and whether it is in a fast stretch."""
        for start, end, speed, begins in self.spans:
            if film <= begins + (end - start) / speed:
                return start + (film - begins) * speed, speed > 1.0
        return self.spans[-1][1] if self.spans else 0.0, False


def framed(rect: dict | None, width: int, height: int) -> tuple[float, float, float, float]:
    """The part of the window the camera shows for a place to look at: that place with room around it, in the
    window's own shape, never closer than MAX_ZOOM and never outside the window."""
    if rect is None:
        return (0.0, 0.0, float(width), float(height))
    pad = rect.get("pad", 48)
    wide, tall = rect["width"] + 2 * pad, rect["height"] + 2 * pad
    shape = width / height
    wide = max(wide, tall * shape, width / MAX_ZOOM)
    wide = min(wide, width)
    tall = wide / shape
    left = rect["x"] + rect["width"] / 2 - wide / 2
    top = rect["y"] + rect["height"] / 2 - tall / 2
    return (min(max(left, 0.0), width - wide), min(max(top, 0.0), height - tall), wide, tall)


class Motion:
    """A value that glides to each new target in a set time, starting from wherever it was."""

    def __init__(self, start: tuple[float, ...], seconds: float):
        self.origin, self.target, self.since, self.seconds = start, start, 0.0, seconds

    def aim(self, target: tuple[float, ...], at: float) -> None:
        self.origin, self.target, self.since = self.at(at), target, at

    def at(self, moment: float) -> tuple[float, ...]:
        return blend(self.origin, self.target, ease((moment - self.since) / self.seconds))

    def moving(self, moment: float) -> bool:
        return moment - self.since < self.seconds and self.origin != self.target


class Window:
    """The window as it looked at each capture, put together from its layers and kept until the next one."""

    def __init__(self, folder: Path, captures: list[dict], width: int, height: int):
        self.folder, self.captures, self.width, self.height = folder, captures, width, height
        self.times = [capture["at"] for capture in captures]
        first = captures[0]["layers"][0]
        self.scale = first.get("pixel_width", first["width"]) / first["width"]
        self.index = -1
        self.image = Image.new("RGB", (round(width * self.scale), round(height * self.scale)), BACKGROUND)

    def at(self, moment: float) -> tuple[int, Image.Image]:
        index = max(bisect.bisect_right(self.times, moment) - 1, 0)
        if index != self.index:
            canvas = Image.new("RGB", self.image.size, BACKGROUND)
            for layer in self.captures[index]["layers"]:
                picture = Image.open(self.folder / layer["file"]).convert("RGB")
                size = (round(layer["width"] * self.scale), round(layer["height"] * self.scale))
                if picture.size != size:
                    picture = picture.resize(size, Image.BILINEAR)
                canvas.paste(picture, (round(layer["x"] * self.scale), round(layer["y"] * self.scale)))
            self.index, self.image = index, canvas
        return self.index, self.image


def draw_pointer(frame: Image.Image, x: float, y: float, size: float) -> None:
    draw = ImageDraw.Draw(frame)
    shape = [(x + px * size, y + py * size) for px, py in POINTER]
    draw.polygon(shape, fill=(20, 20, 24), outline=(255, 255, 255))
    draw.line([*shape, shape[0]], fill=(255, 255, 255), width=max(2, round(2 * size)))


def draw_ring(frame: Image.Image, x: float, y: float, share: float, size: float) -> None:
    """A ring that grows and fades where a click landed."""
    radius = (10 + 34 * share) * size
    layer = Image.new("RGBA", frame.size, (0, 0, 0, 0))
    ImageDraw.Draw(layer).ellipse([x - radius, y - radius, x + radius, y + radius], outline=(96, 130, 255, round(255 * (1 - share))), width=max(3, round(5 * size)))
    frame.paste(layer, (0, 0), layer)


def caption_band(width: int, title: str, caption: str, fast: bool, fonts: tuple) -> Image.Image:
    band = Image.new("RGB", (width, CAPTION_HEIGHT), BACKGROUND)
    draw = ImageDraw.Draw(band)
    draw.text((32, 14), title, font=fonts[1], fill=(161, 161, 170))
    draw.text((32, 42), caption, font=fonts[0], fill=(250, 250, 250))
    if fast:
        draw.text((width - 210, 14), "fast forward", font=fonts[1], fill=(250, 204, 21))
    return band


def main(folder: Path, target: Path) -> None:
    manifest = json.loads((folder / "manifest.json").read_text())
    width, height = manifest["width"], manifest["height"]
    captures, marks = manifest["captures"], sorted(manifest["marks"], key=lambda mark: mark["at"])
    if not captures:
        sys.exit("nothing was captured")
    end = captures[-1]["at"] + END_SECONDS
    clock = Clock(marks, end)
    window = Window(folder, captures, width, height)
    out_height = round(OUT_WIDTH * height / width / 2) * 2
    fonts = (font(32), font(20))
    for mark in marks:
        mark["film"] = clock.film(mark["at"])
    camera = Motion(framed(None, width, height), ZOOM_SECONDS)
    pointer = Motion((width / 2, height / 2), MOVE_SECONDS)
    pointer_shown, caption, clicks = False, "", []
    stills = [mark for mark in marks if mark["kind"] == "still"]
    waiting = [mark for mark in marks if mark["kind"] != "fast"]
    target.parent.mkdir(parents=True, exist_ok=True)
    encoder = subprocess.Popen(
        ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{OUT_WIDTH}x{out_height + CAPTION_HEIGHT}", "-r", str(FPS), "-i", "-",
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(target)],
        stdin=subprocess.PIPE,
    )
    previous_key, previous_bytes = None, b""
    band_key, band = None, None
    frames = round(clock.length * FPS)
    for number in range(frames):
        film = number / FPS
        while waiting and waiting[0]["film"] <= film:
            mark = waiting.pop(0)
            if mark["kind"] == "caption":
                caption = mark["text"]
            elif mark["kind"] == "zoom":
                camera.aim(framed(mark.get("rect"), width, height), mark["film"])
            elif mark["kind"] == "cursor":
                pointer.aim((mark["x"], mark["y"]), mark["film"])
                pointer_shown = True
            elif mark["kind"] == "click":
                clicks.append(mark)
        moment, fast = clock.moment(film)
        index, picture = window.at(moment)
        view = camera.at(film)
        place = pointer.at(film)
        clicks = [click for click in clicks if film - click["film"] < CLICK_SECONDS]
        still = bool(stills) and stills[0]["film"] <= film
        moving = camera.moving(film) or (pointer_shown and pointer.moving(film)) or bool(clicks)
        key = (index, caption, fast, None if moving else (view, place, pointer_shown))
        if moving or still or key != previous_key:
            scale = window.scale
            box = (view[0] * scale, view[1] * scale, (view[0] + view[2]) * scale, (view[1] + view[3]) * scale)
            shot = picture.resize((OUT_WIDTH, out_height), Image.BICUBIC, box=box, reducing_gap=2.0)
            grow = OUT_WIDTH / view[2]
            for click in clicks:
                draw_ring(shot, (click["x"] - view[0]) * grow, (click["y"] - view[1]) * grow, (film - click["film"]) / CLICK_SECONDS, grow / 1.5)
            if pointer_shown:
                draw_pointer(shot, (place[0] - view[0]) * grow, (place[1] - view[1]) * grow, max(grow / 1.5, 1.0))
            if band_key != (caption, fast):
                band_key, band = (caption, fast), caption_band(OUT_WIDTH, manifest["title"], caption, fast, fonts)
            frame = Image.new("RGB", (OUT_WIDTH, out_height + CAPTION_HEIGHT), BACKGROUND)
            frame.paste(shot, (0, 0))
            frame.paste(band, (0, out_height))
            previous_key, previous_bytes = key, frame.tobytes()
            while stills and stills[0]["film"] <= film:
                frame.save(target.parent / "stills" / stills.pop(0)["file"])
        encoder.stdin.write(previous_bytes)
    encoder.stdin.close()
    if encoder.wait() != 0:
        sys.exit("ffmpeg could not write the video")
    print(f"{target} ({clock.length:.1f} s)")


if __name__ == "__main__":
    (Path(sys.argv[2]).parent / "stills").mkdir(parents=True, exist_ok=True)
    main(Path(sys.argv[1]), Path(sys.argv[2]))
