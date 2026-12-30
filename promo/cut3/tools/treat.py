"""Grades the opening's photographs like the reference film's pictures: natural colour, a filmic curve with slightly
lifted blacks, a warm cast, grain and a soft fall of light toward the rim of the disc.

    uv run --with pillow --with numpy python tools/treat.py <folder of downloads> assets/img/opening

Each crop names the square of the photograph that the disc shows. Round things (a screen, a globe, a lens, a
button, an iris) are cropped so that their own edge is the edge of the disc. SOURCES.md says where each file comes
from and under what license.
"""

import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

SIZE = 1500
# name in the film -> (downloaded file, left, top, side of the square in the original, lift: under 1 brightens)
CROPS = {
    "1958": ("sage.jpg", 1008, 192, 1700, 0.95),
    "1964": ("mouse.jpg", 560, 900, 2500, 0.9),
    "1984": ("mac.jpg", 330, 0, 2106, 1.0),
    "1991": ("globe_a.jpg", 453, 162, 1760, 0.95),
    # The whole glass with its rim, so the picture reads as looking for something and not as a stamp.
    "1998": ("lens.jpg", 576, 0, 2304, 1.0),
    "2009": ("iphone.jpg", 0, 800, 1584, 1.0),
}
WARM = np.array([1.035, 1.0, 0.94])


def graded(picture: Image.Image, seed: int, lift: float) -> Image.Image:
    sharp = picture.filter(ImageFilter.UnsharpMask(radius=2, percent=50))
    tone = (np.asarray(sharp, dtype=np.float64) / 255.0) ** lift
    # A filmic curve: more contrast in the middle, blacks that never quite reach black.
    tone = 0.5 + (tone - 0.5) * 1.16
    tone = 0.035 + np.clip(tone, 0, 1) * 0.945
    grey = tone.mean(axis=2, keepdims=True)
    tone = (grey + (tone - grey) * 0.9) * WARM
    tone = tone + np.random.default_rng(seed).normal(0, 0.03, (SIZE, SIZE, 1))
    rows, columns = np.mgrid[0:SIZE, 0:SIZE]
    radius = np.hypot(rows - SIZE / 2, columns - SIZE / 2) / (SIZE / 2)
    tone = tone * np.clip(1.1 - 0.42 * radius**3, 0, 1)[..., None]
    return Image.fromarray((np.clip(tone, 0, 1) * 255).astype(np.uint8))


def main() -> None:
    downloads, target = Path(sys.argv[1]), Path(sys.argv[2])
    target.mkdir(parents=True, exist_ok=True)
    for seed, (name, (file_name, left, top, side, lift)) in enumerate(CROPS.items()):
        picture = Image.open(downloads / file_name).convert("RGB").crop((left, top, left + side, top + side)).resize((SIZE, SIZE), Image.LANCZOS)
        graded(picture, seed, lift).save(target / f"{name}.jpg", quality=93)
        print(f"{name}: {file_name} {side} px square -> {SIZE} px")


if __name__ == "__main__":
    main()
