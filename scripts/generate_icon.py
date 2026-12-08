"""Gera backend/assets/icon.ico a partir do mascote em SVG (fonte única do desenho).

Renderiza o SVG com o Microsoft Edge em modo headless (fundo transparente) e
converte para .ico com vários tamanhos. Uso: python scripts/generate_icon.py
"""

import os
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
SVG = ROOT / "frontend" / "src" / "assets" / "mascot.svg"
OUTPUT = ROOT / "backend" / "assets" / "icon.ico"
RENDER_SIZE = 512
ICO_SIZES = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]

EDGE_CANDIDATES = [
    Path(os.environ.get("ProgramFiles(x86)", "")) / "Microsoft/Edge/Application/msedge.exe",
    Path(os.environ.get("ProgramFiles", "")) / "Microsoft/Edge/Application/msedge.exe",
]


def render_png(svg: Path, target: Path) -> None:
    edge = next((path for path in EDGE_CANDIDATES if path.exists()), None)
    if edge is None:
        sys.exit("Microsoft Edge não encontrado para renderizar o SVG.")
    page = target.with_suffix(".html")
    page.write_text(
        f'<html><body style="margin:0;background:transparent">'
        f'<img src="{svg.as_uri()}" width="{RENDER_SIZE}" height="{RENDER_SIZE}"></body></html>',
        encoding="utf-8",
    )
    subprocess.run(
        [
            str(edge),
            "--headless=new",
            "--disable-gpu",
            "--allow-file-access-from-files",
            "--default-background-color=00000000",
            "--hide-scrollbars",
            f"--window-size={RENDER_SIZE},{RENDER_SIZE}",
            f"--screenshot={target}",
            page.as_uri(),
        ],
        check=True,
        capture_output=True,
    )


def main() -> None:
    with tempfile.TemporaryDirectory() as folder:
        png = Path(folder) / "mascot.png"
        render_png(SVG, png)
        image = Image.open(png).convert("RGBA")
        image = image.crop(image.getbbox())  # remove margens transparentes
        side = max(image.size)
        square = Image.new("RGBA", (side, side), (0, 0, 0, 0))
        square.paste(image, ((side - image.width) // 2, (side - image.height) // 2))
        OUTPUT.parent.mkdir(parents=True, exist_ok=True)
        square.save(OUTPUT, sizes=ICO_SIZES)
    print(f"Ícone gerado: {OUTPUT}")


if __name__ == "__main__":
    main()
