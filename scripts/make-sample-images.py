"""Génère des photos synthétiques de composants CMS (démonstrations et tests de charge)."""

import random
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "scripts/sample-images")
OUT.mkdir(parents=True, exist_ok=True)
random.seed(42)


def board(defect: str | None, name: str) -> None:
    img = Image.new("RGB", (1024, 768), (18, 92, 52))
    d = ImageDraw.Draw(img)
    for _ in range(40):  # pistes cuivrées
        x, y = random.randint(0, 1024), random.randint(0, 768)
        d.line([(x, y), (x + random.randint(-300, 300), y)], fill=(190, 150, 70), width=4)
    d.rectangle([362, 234, 662, 534], fill=(25, 25, 28))  # boîtier du circuit intégré
    d.ellipse([380, 252, 400, 272], fill=(70, 70, 75))  # repère broche 1
    pins = []
    for i in range(8):
        y = 254 + i * 36
        pins += [(322, y, 362, y + 16), (662, y, 702, y + 16)]
    for p in pins:
        d.rectangle(p, fill=(205, 205, 210))
        d.rectangle([p[0] - 6, p[1] - 4, p[2] + 6, p[3] + 4], outline=(170, 170, 175), width=2)
    if defect == "bridge":  # pont de soudure entre deux broches
        d.rectangle([662, 290, 708, 326], fill=(200, 200, 205))
    elif defect == "missing":  # broche non soudée / absente
        d.rectangle([322, 362, 362, 378], fill=(18, 92, 52))
    elif defect == "tilt":  # composant décalé
        img = img.rotate(4, fillcolor=(18, 92, 52))
    img = img.filter(ImageFilter.GaussianBlur(0.8))
    img.save(OUT / name, "JPEG", quality=88)


for i, defect in enumerate([None, None, "bridge", None, "missing", "tilt"], start=1):
    board(defect, f"composant-{i:02d}{'-' + defect if defect else ''}.jpg")
print(f"images générées dans {OUT}")
