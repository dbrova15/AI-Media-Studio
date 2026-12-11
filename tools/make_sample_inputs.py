"""Створює вхідні приклади з нового тестового PNG студії."""

import argparse
import shutil
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("png", type=Path)
    args = parser.parse_args()
    destination = ROOT / "media" / "input"
    destination.mkdir(parents=True, exist_ok=True)
    source = args.png.resolve(strict=True)
    if not source.is_relative_to((ROOT / "runs" / "benchmarks").resolve()):
        raise ValueError("Потрібен PNG зі збереженого бенчмарка студії.")
    sample_file = destination / "studio-sample.png"
    mask_file = destination / "studio-mask.png"
    if sample_file.exists() or mask_file.exists():
        raise FileExistsError("Один із демонстраційних файлів уже існує.")
    with Image.open(source) as original:
        if original.format != "PNG":
            raise ValueError("Потрібен тестовий PNG.")
        masked = original.convert("RGBA")
        width, height = masked.size
        mask = Image.new("L", masked.size, 255)
        shape = (int(width * 0.36), int(height * 0.46), int(width * 0.63), int(height * 0.69))
        ImageDraw.Draw(mask).ellipse(shape, fill=0)
        masked.putalpha(mask)
    with source.open("rb") as image_input, sample_file.open("xb") as sample:
        shutil.copyfileobj(image_input, sample)
    with mask_file.open("xb") as output:
        masked.save(output, format="PNG")
    print(f"Приклади {sample_file.name}, {mask_file.name} ({width} × {height}).")


if __name__ == "__main__":
    main()
