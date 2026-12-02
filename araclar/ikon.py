"""Uygulama ikonunu üretir: koyu zemin, yeşil çerçeveli ekran ve içinde imleç."""
from pathlib import Path

from PIL import Image, ImageDraw

WEB = Path(__file__).resolve().parent.parent / "web"
ZEMIN, VURGU = (22, 28, 26), (159, 199, 184)


def ciz(boyut: int) -> Image.Image:
    k = 4
    n = boyut * k
    img = Image.new("RGB", (n, n), ZEMIN)
    d = ImageDraw.Draw(img)
    u = n / 100
    d.rectangle([22 * u, 28 * u, 78 * u, 66 * u], outline=VURGU, width=int(3.2 * u))
    d.rectangle([40 * u, 72 * u, 60 * u, 75.5 * u], fill=VURGU)
    imlec = [(46, 37), (46, 58), (51, 53), (54.6, 60.5), (57.8, 59), (54.4, 51.8), (61, 51.8)]
    d.polygon([(x * u, y * u) for x, y in imlec], fill=VURGU)
    return img.resize((boyut, boyut), Image.LANCZOS)


for b in (180, 192, 512):
    ciz(b).save(WEB / f"ikon-{b}.png", optimize=True)
print("ikonlar yazıldı")
