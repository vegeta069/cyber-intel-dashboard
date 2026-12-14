#!/usr/bin/env python3
"""Generate the 1200x630 social preview used by LinkedIn and Open Graph."""

from PIL import Image, ImageDraw, ImageFont

WIDTH, HEIGHT = 1200, 630
BG = "#090d0d"
PANEL = "#101616"
LINE = "#263230"
INK = "#e6efeb"
MUTED = "#8da09a"
ACID = "#b8f34a"
CYAN = "#4bd7c2"
AMBER = "#f6bd58"

image = Image.new("RGB", (WIDTH, HEIGHT), BG)
draw = ImageDraw.Draw(image)

# Subtle operations-grid background.
for x in range(0, WIDTH, 40):
    draw.line((x, 0, x, HEIGHT), fill="#101817", width=1)
for y in range(0, HEIGHT, 40):
    draw.line((0, y, WIDTH, y), fill="#101817", width=1)

def font(size: int, bold: bool = False):
    name = "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"
    return ImageFont.truetype(f"/usr/share/fonts/truetype/dejavu/{name}", size)

# Left status rail and AX mark.
draw.rounded_rectangle((58, 52, 1142, 578), radius=8, fill=PANEL, outline=LINE, width=2)
draw.rectangle((58, 52, 68, 578), fill=ACID)
draw.polygon([(105, 82), (142, 119), (105, 156), (68, 119)], outline=ACID, width=3)
draw.text((86, 104), "AX", fill=ACID, font=font(20, True))

draw.text((176, 84), "ALITA INTELLIGENCE  /  LIVE OSINT", fill=MUTED, font=font(18, True))
draw.text((176, 145), "Cyber & Service", fill=INK, font=font(58, True))
draw.text((176, 216), "Availability Monitor", fill=ACID, font=font(58, True))

draw.text((176, 315), "Major outages. Cyber incident signals.", fill=INK, font=font(27, True))
draw.text((176, 357), "Geographic scope, source attribution and analytic caveats.", fill=MUTED, font=font(22))

cards = [
    (176, 442, 420, 522, "GLOBAL", "Cross-border signals", ACID),
    (442, 442, 686, 522, "REGIONAL", "Country-level events", CYAN),
    (708, 442, 952, 522, "PAKISTAN", "Local signal watch", AMBER),
]
for left, top, right, bottom, title, subtitle, color in cards:
    draw.rounded_rectangle((left, top, right, bottom), radius=5, outline=LINE, fill="#0d1313", width=2)
    draw.text((left + 18, top + 13), title, fill=color, font=font(17, True))
    draw.text((left + 18, top + 43), subtitle, fill=MUTED, font=font(14))

draw.ellipse((1082, 92, 1096, 106), fill=ACID)
draw.text((1010, 119), "LIVE FEED", fill=ACID, font=font(14, True))

image.save("social-preview.png", optimize=True)
print("Wrote social-preview.png (1200x630)")
