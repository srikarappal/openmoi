#!/usr/bin/env python3
"""Pictures for the fake social posts (fixtures/pages/social_data): one PNG per picture name, a soft gradient with
the name on it, so recordings of the test sites show what each photo stands for. Needs Pillow; run after adding posts.

    python3 scripts/make_fixture_art.py
"""

import hashlib
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

REPO = Path(__file__).resolve().parents[1]
DATA = REPO / "fixtures" / "pages" / "social_data"
ART = REPO / "fixtures" / "images" / "art"
SIZE = (640, 360)
FONT_PATHS = ("/System/Library/Fonts/SFNS.ttf", "/System/Library/Fonts/Helvetica.ttc", "/Library/Fonts/Arial.ttf")


def font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for path in FONT_PATHS:
        if Path(path).exists():
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def picture(name: str) -> Image.Image:
    digest = hashlib.sha256(name.encode()).digest()
    top = tuple(90 + digest[index] // 3 for index in range(3))
    bottom = tuple(60 + digest[index + 3] // 3 for index in range(3))
    image = Image.new("RGB", SIZE)
    draw = ImageDraw.Draw(image)
    for row in range(SIZE[1]):
        share = row / (SIZE[1] - 1)
        draw.line([(0, row), (SIZE[0], row)], fill=tuple(int(top[index] * (1 - share) + bottom[index] * share) for index in range(3)))
    draw.ellipse([SIZE[0] - 220, -80, SIZE[0] + 60, 200], fill=tuple(min(255, value + 40) for value in top))
    label = name.replace("_", " ")
    text_font = font(44)
    box = draw.textbbox((0, 0), label, font=text_font)
    draw.text(((SIZE[0] - box[2]) / 2, (SIZE[1] - box[3]) / 2), label, font=text_font, fill=(255, 255, 255))
    draw.text((20, SIZE[1] - 34), "photo", font=font(16), fill=(235, 235, 235))
    return image


def main() -> None:
    names = sorted({post["image"] for file in DATA.rglob("*.json") for post in json.loads(file.read_text())["posts"] if post.get("image")})
    ART.mkdir(parents=True, exist_ok=True)
    for name in names:
        picture(name).save(ART / f"{name}.png", optimize=True)
    print(f"{len(names)} pictures in {ART}")


if __name__ == "__main__":
    main()
