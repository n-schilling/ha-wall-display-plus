"""The images of the repository: no metadata, every screenshot shown, the brand icons.

Shared: unchanged in every integration.
"""

from __future__ import annotations

from pathlib import Path
import re
import struct

from PIL import Image
import pytest

ROOT = Path(__file__).resolve().parent.parent
(PACKAGE,) = (p.parent for p in (ROOT / "custom_components").glob("*/manifest.json"))
SKIPPED_DIRS = {
    ".git",
    "__pycache__",
    ".pytest_cache",
    ".ruff_cache",
    ".mypy_cache",
    "node_modules",
}
# Chunks that hold the picture itself; everything else (text, time, EXIF,
# colour profile) can carry where and when an image was made
IMAGE_CHUNKS = {b"IHDR", b"PLTE", b"tRNS", b"IDAT", b"IEND"}
SCREENSHOT_LINK = re.compile(r"screenshots/([\w.-]+\.png)")


def _images() -> list[Path]:
    return [
        path
        for path in ROOT.rglob("*")
        if path.is_file()
        and path.suffix.lower() in {".png", ".jpg", ".jpeg", ".gif", ".webp"}
        and not any(
            part in SKIPPED_DIRS or part.startswith(".venv")
            for part in path.relative_to(ROOT).parts
        )
    ]


def png_problems(data: bytes) -> list[str]:
    """Chunks beyond the picture itself, or no PNG at all."""
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        return ["no PNG"]
    problems = []
    i = 8
    while i < len(data):
        length = struct.unpack(">I", data[i : i + 4])[0]
        kind = data[i + 4 : i + 8]
        if kind not in IMAGE_CHUNKS:
            problems.append(f"chunk {kind!r}")
        i += 12 + length
    return problems


def test_images_carry_no_metadata() -> None:
    """Every image is a PNG without metadata."""
    images = _images()
    assert images, "the images are found"
    for path in images:
        assert path.suffix == ".png", f"{path}: only PNG, so it can be checked"
        problems = png_problems(path.read_bytes())
        assert not problems, f"{path}: {problems}"


def test_metadata_check_catches_metadata() -> None:
    """The check above finds what it looks for."""
    png = b"\x89PNG\r\n\x1a\n" + struct.pack(">I", 0) + b"tEXt" + b"\0" * 4
    assert png_problems(png) == ["chunk b'tEXt'"]
    assert png_problems(b"nope") == ["no PNG"]


def test_every_screenshot_is_shown() -> None:
    """The documents show every screenshot, and none that is missing."""
    shots = ROOT / "docs" / "screenshots"
    if not shots.is_dir():
        pytest.skip("no screenshots yet (scripts/panel/check_panel.py --screenshots makes them)")
    on_disk = {p.name for p in shots.glob("*.png")}
    linked: set[str] = set()
    for doc in [ROOT / "README.md", *(ROOT / "docs").glob("**/*.md")]:
        if doc.is_file():
            linked |= set(SCREENSHOT_LINK.findall(doc.read_text(encoding="utf-8")))
    assert linked == on_disk


@pytest.mark.parametrize(("name", "size"), [("icon.png", 256), ("icon@2x.png", 512)])
def test_brand_icon(name: str, size: int) -> None:
    """Square, transparent, in the two sizes Home Assistant asks for."""
    with Image.open(PACKAGE / "brand" / name) as image:
        assert image.format == "PNG"
        assert image.mode == "RGBA"
        assert image.size == (size, size)
        alpha = image.getchannel("A")
        assert alpha.getpixel((0, 0)) == 0, "transparent corner"
        assert alpha.getextrema()[1] == 255, "something drawn opaque"
