"""Regenerate assets/app.png + app.ico from assets/app_brand_source.jpg."""
from __future__ import annotations

from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "assets"
SOURCE = ASSETS / "app_brand_source.jpg"


def main() -> None:
    if not SOURCE.is_file():
        raise SystemExit(f"Missing source image: {SOURCE}")
    src = Image.open(SOURCE).convert("RGBA")

    def save_png(size: int, name: str) -> None:
        img = src.resize((size, size), Image.Resampling.LANCZOS)
        img.save(ASSETS / name, format="PNG", optimize=True)

    for size, name in [(512, "app.png"), (256, "app_256.png"), (64, "app_64.png"), (32, "app_32.png")]:
        save_png(size, name)

    ico_sizes = [(256, 256), (64, 64), (48, 48), (32, 32), (16, 16)]
    ico_imgs = [src.resize(s, Image.Resampling.LANCZOS) for s in ico_sizes]
    ico_imgs[0].save(ASSETS / "app.ico", format="ICO", sizes=ico_sizes)
    print("OK:", ", ".join(p.name for p in sorted(ASSETS.glob("app*"))))


if __name__ == "__main__":
    main()
