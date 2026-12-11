"""Icône OrcaCloud d'Orca Preflight : couches d'impression dans une case, grande coche verte qui déborde.

Usage : uv run --with pillow python scripts/make_orcacloud_icon.py docs/orcacloud/icon.png
(écrit aussi icon_128.png à côté, pour vérifier la lisibilité en petit)."""
import sys
from PIL import Image, ImageDraw, ImageFilter

S = 4096                      # dessin suréchantillonné, réduit à 1024 à la fin
OUT = sys.argv[1]
GREEN = (0, 174, 66)          # vert de l'icône d'onglet (#00AE42)
GREEN_D = (0, 128, 48)

def lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))

# fond : carré arrondi, dégradé vertical sombre
bg = Image.new("RGB", (S, S))
top, bot = (40, 48, 58), (18, 22, 28)
d = ImageDraw.Draw(bg)
for y in range(S):
    d.line([(0, y), (S, y)], fill=lerp(top, bot, y / S))
mask = Image.new("L", (S, S), 0)
ImageDraw.Draw(mask).rounded_rectangle([0, 0, S - 1, S - 1], radius=int(S * 0.22), fill=255)
img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
img.paste(bg, (0, 0), mask)

def u(v):  # unités d'une grille 100
    return int(v * S / 100)

d = ImageDraw.Draw(img)
# case (comme l'icône d'onglet), gris clair
d.rounded_rectangle([u(14), u(30), u(68), u(84)], radius=u(8), outline=(170, 176, 186), width=u(4.2))

# pièce imprimée : couches empilées, de plus en plus étroites ; la dernière (en cours) en orange
cx, base, h, gap = 37, 77, 6.2, 1.6
widths = [32, 27, 22, 17]
cols = [(92, 101, 115), (108, 117, 131), (124, 133, 147), (240, 140, 0)]
for i, (w, col) in enumerate(zip(widths, cols)):
    y = base - i * (h + gap)
    d.rounded_rectangle([u(cx - w / 2), u(y - h), u(cx + w / 2), u(y)], radius=u(h / 2), fill=col)

# coche : ombre portée puis trait vert qui sort de la case (en haut à droite)
pts = [(u(46), u(54)), (u(58), u(67)), (u(88), u(19))]
W = u(9.5)
shadow = Image.new("RGBA", (S, S), (0, 0, 0, 0))
sd = ImageDraw.Draw(shadow)
sd.line([(x + u(1), y + u(1.8)) for x, y in pts], fill=(0, 0, 0, 160), width=W, joint="curve")
for x, y in pts:
    sd.ellipse([x + u(1) - W // 2, y + u(1.8) - W // 2, x + u(1) + W // 2, y + u(1.8) + W // 2], fill=(0, 0, 0, 160))
shadow = shadow.filter(ImageFilter.GaussianBlur(u(1.8)))
img = Image.alpha_composite(img, shadow)
d = ImageDraw.Draw(img)
d.line(pts, fill=GREEN, width=W, joint="curve")
for x, y in pts:
    d.ellipse([x - W // 2, y - W // 2, x + W // 2, y + W // 2], fill=GREEN)

img.resize((1024, 1024), Image.LANCZOS).save(OUT)
img.resize((128, 128), Image.LANCZOS).save(OUT.replace(".png", "_128.png"))
