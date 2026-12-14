"""Skill effects as pixel-art sheets: the Greatsword's Flying Slash (a crescent of energy) and the Hammer's Falling Hammer
(a giant hammer from the sky, then its impact: flash ring, dust, debris and ground cracks). Each sheet is one row of frames."""
import math
import random
from PIL import Image

INK = (34, 24, 52)
NRG = [(18, 52, 104), (36, 128, 200), (112, 214, 250), (226, 252, 255)]   # energy: deep blue to white
DUST = [(64, 54, 56), (104, 90, 82), (148, 130, 112), (194, 178, 154)]
STONE = [(52, 54, 70), (84, 88, 108), (122, 128, 148), (170, 176, 192)]
WOOD = [(60, 36, 30), (98, 62, 42), (136, 92, 58), (170, 124, 80)]
GOLD = [(104, 70, 34), (156, 112, 48), (204, 160, 72), (236, 206, 128)]
CRACK = (26, 20, 30)


def outline(im, col=INK, alpha=255):
    """1px outline on empty pixels next to the shape (4 neighbours)."""
    px, w, h = im.load(), *im.size
    src = im.copy().load()
    for y in range(h):
        for x in range(w):
            if src[x, y][3] == 0 and any(0 <= x + dx < w and 0 <= y + dy < h and src[x + dx, y + dy][3] == 255
                                         for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))):
                px[x, y] = col + (alpha,)
    return im


def put(px, w, h, x, y, c, a=255):
    x, y = int(round(x)), int(round(y))
    if 0 <= x < w and 0 <= y < h and (px[x, y][3] < a):
        px[x, y] = c + (a,)


# ---------------- Flying Slash ----------------
SLASH_CELL = (48, 40)


def slash_frame(scale, flick, sparks_seed):
    w, h = SLASH_CELL
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    px = im.load()
    cx, cy = 26, 20
    R = 17 * scale
    off = 8 * scale
    for y in range(h):
        for x in range(w):
            dx, dy = x + .5 - cx, (y + .5 - cy) / 1.0
            d1 = math.hypot(dx, dy)
            d2 = math.hypot(dx + off, dy)
            if d1 <= R and d2 > R * .93:
                t = (d1 - R * .93 * 0 - d2 + R * .93) / max(1, R - R * .93 + off)  # thickness across the band, 0 inner .. 1 outer
                # tone: thin white core near the outer edge, cyan body, deep blue tips
                band = d2 - R * .93
                tip = abs(dy) / max(1, R)
                if tip > .86:
                    tone = 1
                elif band > off * (.55 - .1 * flick) and d1 > R - 2.2:
                    tone = 3
                elif band > off * .3:
                    tone = 2
                else:
                    tone = 1 if tip > .6 else 2
                px[x, y] = NRG[tone] + (255,)
    outline(im, NRG[0])
    # speed lines and sparks trailing behind (to the left)
    rnd = random.Random(sparks_seed)
    for k in range(5 if scale > .9 else 2):
        yy = cy + rnd.randint(-11, 11)
        x0 = rnd.randint(2, 12)
        for x in range(x0, x0 + rnd.randint(4, 9)):
            put(px, w, h, x, yy, NRG[2] if x % 3 else NRG[3], 200)
    for k in range(4):
        put(px, w, h, rnd.randint(4, 18), cy + rnd.randint(-14, 14), NRG[3], 255)
    return im


def slash_sheet():
    frames = [slash_frame(.55, 0, 1), slash_frame(.8, 0, 2), slash_frame(1, 0, 3), slash_frame(1, 1, 4), slash_frame(1, 0, 5), slash_frame(1, 1, 6)]
    return frames


# ---------------- Falling Hammer ----------------
HAMMER_CELL = (40, 64)


def hammer_frame(streak):
    """The giant hammer pointing down; anchor = the middle of the head's bottom face (20, 62)."""
    w, h = HAMMER_CELL
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    px = im.load()
    # handle: 4px wood, wrapped every 6px
    for y in range(4, 44):
        for x in range(18, 22):
            tone = 3 if x == 18 else 2 if x == 19 else 1
            if y % 6 == 0:
                tone = 0
            px[x, y] = WOOD[tone] + (255,)
    for x in range(17, 23):  # pommel
        px[x, 3] = GOLD[2] + (255,)
        px[x, 2] = GOLD[1] + (255,)
    # head: 30 x 18 stone block with a gold band and bevelled edges
    x0, x1, y0, y1 = 5, 34, 44, 61
    for y in range(y0, y1 + 1):
        for x in range(x0, x1 + 1):
            if (x in (x0, x1)) and (y in (y0, y1)):
                continue
            tone = 3 if y == y0 or x == x0 else 0 if y == y1 or x == x1 else 2 if x < 14 else 1
            px[x, y] = STONE[tone] + (255,)
    for y in range(y0 + 6, y0 + 10):
        for x in range(x0 + 1, x1):
            px[x, y] = GOLD[3 if y == y0 + 6 else 2 if x < 20 else 1] + (255,)
    for x in (12, 20, 28):  # rivets
        px[x, y0 + 3] = STONE[3] + (255,)
        px[x, y1 - 3] = STONE[0] + (255,)
    # glowing face: the hammer is charged with energy
    for x in range(x0 + 2, x1 - 1):
        px[x, y1 - 1] = NRG[2] + (255,)
    outline(im)
    # speed streaks above the head
    rnd = random.Random(10 + streak)
    for k in range(6):
        x = rnd.choice([3, 6, 9, 30, 33, 36]) + (streak % 2)
        y = rnd.randint(8, 30)
        for yy in range(y, y + rnd.randint(8, 16)):
            put(px, w, h, x, yy, NRG[3] if (yy - y) < 3 else NRG[2], 170)
    return im


def hammer_sheet():
    return [hammer_frame(0), hammer_frame(1)]


IMPACT_CELL = (112, 64)
IMPACT_ANCHOR = (56, 44)


def ell(px, w, h, cx, cy, rx, ry, col, a=255, thick=1.0):
    """An ellipse ring (ground perspective)."""
    n = int(max(rx, ry) * 7) + 8
    for i in range(n):
        t = i / n * math.tau
        for k in range(int(math.ceil(thick))):
            put(px, w, h, cx + math.cos(t) * (rx - k), cy + math.sin(t) * (ry - k * ry / max(1, rx)), col, a)


def blob(px, w, h, cx, cy, r, ramp, a=255):
    """A shaded dust puff, light from the top left."""
    for y in range(int(cy - r - 1), int(cy + r + 2)):
        for x in range(int(cx - r - 1), int(cx + r + 2)):
            dx, dy = (x + .5 - cx) / r, (y + .5 - cy) / r
            d = dx * dx + dy * dy
            if d <= 1:
                lum = (-dx * .6 - dy * .8) * .5 + math.sqrt(1 - d) * .6
                tone = 0 if lum < .1 else 1 if lum < .45 else 2 if lum < .8 else 3
                put(px, w, h, x, y, ramp[tone], a)


def cracks(px, w, h, cx, cy, n, length, seed):
    rnd = random.Random(seed)
    for k in range(n):
        ang = k / n * math.tau + rnd.uniform(-.3, .3)
        x, y = cx, cy
        for s in range(int(length * rnd.uniform(.7, 1))):
            ang += rnd.uniform(-.35, .35)
            x += math.cos(ang)
            y += math.sin(ang) * .45
            put(px, w, h, x, y, CRACK, 255)
            if s > length * .4 and rnd.random() < .15:  # small forks
                put(px, w, h, x + rnd.choice((-1, 1)), y + 1, CRACK, 255)


def impact_frame(i):
    w, h = IMPACT_CELL
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    px = im.load()
    cx, cy = IMPACT_ANCHOR
    rnd = random.Random(40 + i)
    # ground cracks grow in the first frames and stay
    if i >= 1:
        cracks(px, w, h, cx, cy, 7, min(30, 10 + i * 7), 77)
    # the flash ring races out and fades
    ring = [(10, 255, 3), (24, 255, 3), (38, 220, 2), (48, 170, 2), (54, 110, 1), None, None][i]
    if ring:
        r, a, tone = ring
        ell(px, w, h, cx, cy, r, r * .42, NRG[tone], a, 2)
        ell(px, w, h, cx, cy, r - 3, (r - 3) * .42, NRG[min(3, tone + 1)], a, 1)
    if i == 0:  # white impact flash
        blob(px, w, h, cx, cy - 4, 9, [NRG[2], NRG[3], NRG[3], (255, 255, 255)])
    # dust puffs: rise and spread, then thin out
    if i >= 1:
        k = min(i, 4)
        alpha = 255 if i < 5 else 200 if i == 5 else 130
        for j in range(9):
            ang = j / 9 * math.pi + math.pi  # upper half, around the impact
            spread = 10 + k * 7
            x = cx + math.cos(ang) * spread * 1.2
            y = cy - 2 + math.sin(ang) * spread * .35 - k * 1.5
            r = 4 + k * 1.2 - (1 if j % 2 else 0) - max(0, i - 4) * 1.5
            if r > 1.5:
                blob(px, w, h, x, y, r, DUST, alpha)
        for j in range(5):
            x = cx + (j - 2) * (8 + k * 3)
            blob(px, w, h, x, cy + 3, 3.5 + k * .7 - max(0, i - 4), DUST, alpha)
    # debris: stone chips flying up and out
    if 1 <= i <= 5:
        for j in range(10):
            ang = rnd.uniform(math.pi * 1.1, math.pi * 1.9)
            d = 8 + i * 7 + rnd.uniform(-3, 3)
            x = cx + math.cos(ang) * d * 1.3
            y = cy - 6 + math.sin(ang) * d * .7 + i * i * .6
            c = STONE[rnd.randint(1, 3)]
            put(px, w, h, x, y, c)
            put(px, w, h, x + 1, y, STONE[0])
    # sparks of energy
    if i <= 3:
        for j in range(8):
            ang = rnd.uniform(math.pi, math.tau)
            d = 6 + i * 9
            put(px, w, h, cx + math.cos(ang) * d * 1.4, cy + math.sin(ang) * d * .6 - 4, NRG[3])
    return im


def impact_sheet():
    return [impact_frame(i) for i in range(7)]


def sheet(frames):
    w, h = frames[0].size
    out = Image.new("RGBA", (w * len(frames), h), (0, 0, 0, 0))
    for i, f in enumerate(frames):
        out.alpha_composite(f, (w * i, 0))
    return out


def build():
    """name -> (sheet image, meta)"""
    return {
        "fx_slash": (sheet(slash_sheet()), {"cell": list(SLASH_CELL), "anchor": [26, 20], "frames": 6, "loop_from": 2, "ms": 60, "faces": "right"}),
        "fx_hammer": (sheet(hammer_sheet()), {"cell": list(HAMMER_CELL), "anchor": [20, 62], "frames": 2, "loop_from": 0, "ms": 80}),
        "fx_impact": (sheet(impact_sheet()), {"cell": list(IMPACT_CELL), "anchor": list(IMPACT_ANCHOR), "frames": 7, "ms": 70}),
    }
