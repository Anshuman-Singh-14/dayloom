"""Dayloom's icon: a fleur-de-lis inside a ring for the sun. Drawn here, so there is no file to ship."""

import re
from pathlib import Path

from PIL import Image, ImageDraw

# The flower as SVG paths in a square of 100 by 100. frontend/src/Lily.tsx has the same ones.
MIDDLE = (
    "M50 .5C52.8 9 61.2 19 61.2 29.5C61.2 41 53.8 48 52.7 66L47.3 66C46.2 48 38.8 41 38.8 29.5C38.8 19 47.2 9 50 .5Z",
    "M43 67.6C47.7 68.5 52.3 68.5 57 67.6C58.2 69.9 58.2 72.1 57 74.4C52.3 73.6 47.7 73.6 43 74.4C41.8 72.1 41.8 69.9 43 67.6Z",
    "M48 76L52 76C52 83 53 88 57 91.3C53.5 92.3 51.3 95 50 99.5C48.7 95 46.5 92.3 43 91.3C47 88 48 83 48 76Z",
)
RIGHT = (  # the left side is its mirror image
    "M54.2 66C55.3 51 64 39.5 75.5 39.5C86 39.5 91.5 46.5 91 54.5C90.5 62.5 85 69.5 76.5 71C79.5 64 80 54.5 72.5 53C64.5 51.5 58.8 58.5 57.4 66Z",
    "M54 76.3C55 84.5 61 88 66 85C71.5 81.5 71 74 64.5 71C66 77 62.5 81.5 57.5 76.3Z",
)

BACKGROUND, RING = "#2a1248", "#ff5fa8"
TOP, BOTTOM = "#ff86bf", "#b26bff"  # the flower's colours
LARGE = 1024  # everything is drawn this big and then shrunk, which makes the edges smooth
SMALL_SIZES = (16, 24, 32)


def draw_icon(small: bool = False) -> Image.Image:
    """256 pixels is the largest size Windows uses. Small icons have a bolder flower and no ring."""
    icon = Image.new("RGBA", (LARGE, LARGE))
    draw = ImageDraw.Draw(icon)
    draw.rounded_rectangle((0, 0, LARGE - 1, LARGE - 1), radius=LARGE * 0.22, fill=BACKGROUND)
    if not small:
        draw.circle((LARGE / 2, LARGE / 2), LARGE * 0.41, outline=RING, width=LARGE // 50)

    size = int(LARGE * (0.92 if small else 0.63))
    flower = Image.new("L", (size, size))  # white where the flower is
    brush = ImageDraw.Draw(flower)
    shapes = [outline(path) for path in (*MIDDLE, *RIGHT)]
    shapes += [[(100 - x, y) for x, y in outline(path)] for path in RIGHT]
    for shape in shapes:
        points = [(x * size / 100, y * size / 100) for x, y in shape]
        brush.polygon(points, fill=255)
        if small:
            brush.line([*points, points[0]], fill=255, width=size // 50, joint="curve")

    down = Image.linear_gradient("L").resize((size, size))  # black at the top, white at the bottom
    colours = Image.composite(
        Image.new("RGB", (size, size), BOTTOM), Image.new("RGB", (size, size), TOP), down
    )
    corner = (LARGE - size) // 2
    icon.paste(colours, (corner, corner), flower)
    return icon.resize((256, 256), Image.Resampling.LANCZOS)


def save_icon(path: Path) -> None:
    """Every size from 16 to 256 pixels in one file."""
    small = [draw_icon(small=True).resize((n, n), Image.Resampling.LANCZOS) for n in SMALL_SIZES]
    draw_icon().save(path, append_images=small)


def outline(path: str) -> list[tuple[float, float]]:
    """The points along an SVG path made of lines (L) and Bézier curves (C)."""
    points = []
    for command, text in re.findall(r"([MLC])([^A-Z]+)", path):
        numbers = [float(number) for number in text.split()]
        pairs = list(zip(numbers[::2], numbers[1::2], strict=True))
        if command == "C":
            a, (b, c, d) = points[-1], pairs
            for t in (step / 24 for step in range(1, 25)):
                weights = (1 - t) ** 3, 3 * t * (1 - t) ** 2, 3 * t**2 * (1 - t), t**3
                points.append(
                    tuple(sum(w * p[i] for w, p in zip(weights, (a, b, c, d))) for i in (0, 1))
                )
        else:
            points += pairs
    return points
