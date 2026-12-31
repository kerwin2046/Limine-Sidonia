#!/usr/bin/env python3
"""Generate the RGB Red Sector plates. No external artwork or runtime renderer."""
import hashlib
import math
import os
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

DEST = Path(__file__).resolve().parents[1] / 'themes/red-sector'
FONT = os.environ.get('SECTOR_FONT', '/usr/share/fonts/TTF/JetBrainsMonoNerdFont-Bold.ttf')
INK, PAPER, SIGNAL = '#08090b', '#ece9dd', '#fc3029'
GRID, SMOKE = '#24262a', '#92948f'


def render():
    # Geometry is expressed in half-HD coordinates and sampled at 3x.
    s = 3
    img = Image.new('RGB', (1280*s, 720*s), INK)
    draw = ImageDraw.Draw(img)

    def xy(*args):
        return tuple(round(v*s) for v in args)

    def line(points, colour=SMOKE, weight=1):
        draw.line(xy(*points), colour, max(1, round(weight*s)))

    def shape(points, colour):
        draw.polygon(xy(*points), colour)

    def label(x, y, text, size=10, colour=PAPER, anchor='lt'):
        font = ImageFont.truetype(FONT, size*s)
        draw.text(xy(x, y), text, font=font, fill=colour, anchor=anchor)

    def disc(x, y, radius, colour):
        draw.ellipse(xy(x-radius, y-radius, x+radius, y+radius), fill=colour)

    def cross(x, y, radius=5, colour=SMOKE):
        line((x-radius, y, x+radius, y), colour, .7)
        line((x, y-radius, x, y+radius), colour, .7)

    for x in range(40, 1280, 40):
        for y in range(40, 720, 40):
            if x < 300 or x > 960 or y < 100 or y > 610:
                cross(x, y, 1.3, GRID)
    for y in [40, 680]:
        line((18, y, 1262, y), '#515558', .55)
        for x in [40, 320, 640, 960, 1240]:
            cross(x, y)
    label(40, 19, 'R S    /    FLIGHT   SYSTEMS', 10)
    label(1240, 19, 'NAV   |   ORBITAL   DIVISION    +    07', 10, PAPER, 'rt')
    label(40, 692, 'R-07    //    RED SECTOR', 10, SIGNAL)
    label(1240, 692, 'VECTOR     36 : 11     /     084', 10, PAPER, 'rt')

    # Signal disc and horizon cut. The dial extends beyond the right bezel.
    cx, cy = 1320, 360
    disc(cx, cy, 265, SIGNAL)
    for i in range(11):
        x = 1030 + 18*i
        shape((x, 644, x+12, 644, x+266, 204, x+254, 204), INK)
    disc(cx, cy, 156, INK)
    for radius in (177, 273, 298, 340):
        draw.arc(xy(cx-radius, cy-radius, cx+radius, cy+radius), 112, 248,
                 fill=PAPER if radius == 298 else SMOKE, width=2)
    for angle in range(110, 251):
        a = math.radians(angle)
        length = 17 if angle % 10 == 0 else 9 if angle % 5 == 0 else 4
        line((cx+298*math.cos(a), cy+298*math.sin(a),
              cx+(298+length)*math.cos(a), cy+(298+length)*math.sin(a)), PAPER, .8)
    line((954, 360, 1280, 360), PAPER, .6)
    shape((995, 360, 980, 353, 980, 367), SIGNAL)
    disc(1062, 211, 10, PAPER)
    disc(1062, 211, 7, INK)
    disc(1062, 211, 3, SIGNAL)
    line((1062, 199, 1062, 144, 1020, 102, 934, 102), PAPER, .8)
    label(934, 86, 'APOGEE  /  A', 10)
    label(1227, 308, '07', 37, PAPER, 'rt')
    label(1240, 376, 'NODE   /   4', 10, PAPER, 'rt')

    # Cut paper plate, die-cut sector number and registration marks.
    shape((0, 112, 204, 112, 248, 156, 248, 302, 210, 340, 0, 340), PAPER)
    label(38, 134, 'SECTOR  /  NO.', 13, INK)
    for x in range(180, 214, 8):
        shape((x, 134, x+5, 134, x, 144, x-5, 144), INK)
    line((38, 161, 226, 161), INK)
    label(26, 172, '07', 156, INK)
    shape((0, 249, 248, 249, 248, 254, 0, 254), PAPER)
    line((38, 307, 225, 307), INK, .7)
    label(38, 317, 'RS   /   LOW ORBIT', 10, INK)
    shape((0, 348, 202, 348, 180, 370, 0, 370), SIGNAL)
    label(38, 354, 'FLIGHT DECK', 10, INK)
    line((40, 404, 40, 621, 225, 621), SMOKE, .65)
    for n in range(28):
        line((40, 404+n*8, 40+(13 if n % 4 == 0 else 5), 404+n*8), PAPER, .7)
    for r in (39, 60):
        draw.ellipse(xy(145-r, 509-r, 145+r, 509+r), outline=SMOKE, width=2)
    cross(145, 509, 72)
    for n in range(3):
        shape((121+14*n, 533, 130+14*n, 533, 153+14*n, 485, 144+14*n, 485), SIGNAL)
    label(81, 595, 'AUX  /  TELEMETRY', 10, SMOKE)
    for x in range(40, 195, 4):
        line((x, 640, x, 658), PAPER, 1 if x % 13 < 6 else 2.5)
    for x, dx in [(305, 1), (950, -1)]:
        for y, dy in [(133, 1), (588, -1)]:
            line((x+dx*16, y, x, y, x, y+dy*16), SMOKE, .8)
    return img


if __name__ == '__main__':
    canvas = render()
    checksums = []
    for height in (720, 1080, 1440):
        file = DEST / f'{height}p.png'
        canvas.resize((height*16//9, height), Image.Resampling.LANCZOS).save(file)
        checksums.append(f'{hashlib.sha256(file.read_bytes()).hexdigest()}  {file.name}\n')
    (DEST / 'SHA256SUMS').write_text(''.join(checksums))
