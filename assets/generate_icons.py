"""Utility script to render ArloEQ SVG logo into PNG and multi-size ICO icons."""

from __future__ import annotations

import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PIL import Image
from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication, QImage, QPainter
from PySide6.QtSvg import QSvgRenderer

ASSETS_DIR = Path(__file__).resolve().parent
SVG_PATH = ASSETS_DIR / "arloeq_logo.svg"
PNG_PATH = ASSETS_DIR / "arloeq_logo.png"
ICO_PATH = ASSETS_DIR / "arloeq_logo.ico"
ICO_SIZES = (16, 24, 32, 48, 64, 128, 256)


def render_svg_to_image(svg_path: Path, size: int) -> Image.Image:
    """Render an SVG file into a transparent RGBA Pillow Image of the given square size."""
    renderer = QSvgRenderer(str(svg_path))
    if not renderer.isValid():
        raise ValueError(f"Invalid SVG file: {svg_path}")

    qimage = QImage(size, size, QImage.Format.Format_RGBA8888)
    qimage.fill(Qt.GlobalColor.transparent)

    painter = QPainter(qimage)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
    renderer.render(painter)
    painter.end()

    raw_bytes = bytes(qimage.constBits())
    return Image.frombuffer("RGBA", (size, size), raw_bytes, "raw", "RGBA", 0, 1).copy()


def generate_icons(svg_path: Path = SVG_PATH, png_path: Path = PNG_PATH, ico_path: Path = ICO_PATH) -> None:
    """Generate arloeq_logo.png (256x256) and multi-size arloeq_logo.ico from SVG."""
    app = QGuiApplication.instance()
    if app is None:
        app = QGuiApplication(["generate_icons"])

    largest = render_svg_to_image(svg_path, 256)
    largest.save(png_path, format="PNG")

    rendered_sizes = [render_svg_to_image(svg_path, s) for s in ICO_SIZES]
    rendered_sizes[-1].save(
        ico_path,
        format="ICO",
        sizes=[(s, s) for s in ICO_SIZES],
        append_images=rendered_sizes[:-1],
    )


if __name__ == "__main__":
    generate_icons()
    print(f"Generated: {PNG_PATH}")
    print(f"Generated: {ICO_PATH}")
