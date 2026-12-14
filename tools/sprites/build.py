"""Builds every game sprite into assets/sprites/: Leo's sheet, weapon icons, the alien roster and bosses
in three act palettes (normal, glow, void), the map art (assets/sprites/map/), plus sprites.json with frame sizes, counts and anchors.
Run from the repo root: python tools/sprites/build.py   (--out DIR writes everything, sprites.js included, into DIR instead)"""
import collections, colorsys, json, os, sys
sys.path.insert(0, os.path.dirname(__file__))
from PIL import Image
import pixkit
from pixkit import R
import pixaliens
import pixplanets
import pixfx

ALT = sys.argv[sys.argv.index("--out") + 1] if "--out" in sys.argv else None
OUT = os.path.join(ALT, "assets", "sprites") if ALT else os.path.join(os.path.dirname(__file__), "..", "..", "assets", "sprites")
os.makedirs(os.path.join(OUT, "map"), exist_ok=True)


def save(im, path):
    """Writes the PNG only when its pixels changed, so a rebuild leaves files alone even where Pillow versions compress differently."""
    if os.path.exists(path):
        old = Image.open(path).convert("RGBA")
        if old.size == im.size and old.tobytes() == im.convert("RGBA").tobytes():
            return
    im.save(path)
ALIEN_RAMPS = ["green", "goo", "teal", "silver", "glass", "glow", "rust", "sand", "basalt", "magma", "pink", "spore", "eyew"]


def shift(rgb, dh=0.0, ds=1.0, dv=1.0):
    h, s, v = colorsys.rgb_to_hsv(*[c / 255 for c in rgb])
    r, g, b = colorsys.hsv_to_rgb((h + dh) % 1, min(1, s * ds), min(1, v * dv))
    return (round(r * 255), round(g * 255), round(b * 255))


def toward(rgb, target, k):
    return tuple(round(a + (b - a) * k) for a, b in zip(rgb, target))


VARIANTS = {
    "normal": lambda name, ramp: ramp,
    # act 2: brighter, more saturated, hue pushed toward cyan/amber, eyes stay white
    "glow": lambda name, ramp: ramp if name == "eyew" else [shift(c, 0.09, 1.15, 1.12) for c in ramp],
    # act 3: pulled toward deep indigo, gold eyes
    "void": lambda name, ramp: ([(160, 120, 40), (220, 170, 60), (250, 210, 100), (255, 240, 170)] if name == "eyew"
                                else [toward(c, (30, 28, 56), 0.62) for c in ramp]),
}


def with_palette(variant, fn):
    saved = {k: R[k] for k in ALIEN_RAMPS}
    for k in ALIEN_RAMPS:
        R[k] = VARIANTS[variant](k, saved[k])
    try:
        return fn().image()
    finally:
        R.update(saved)


meta = {"scale_note": "1 art pixel = 1 CSS pixel; draw with image smoothing off at integer device-pixel multiples", "hero": {}, "icons": {}, "enemies": {}, "bosses": {}}

# Leo sheets, one per weapon type (greatsword two-handed; hammer + shield): rows idle(2) walk(4) attack(4) hit(2), cells 96x72
cw, ch = 96, 72
for weapon in ("greatsword", "hammer"):
    rows = list(pixkit.frames(weapon).items())
    sheet = Image.new("RGBA", (cw * 4, ch * len(rows)), (0, 0, 0, 0))
    for r, (_, frames) in enumerate(rows):
        for i, im in enumerate(frames):
            sheet.alpha_composite(im, (cw * i, ch * r))
    save(sheet, os.path.join(OUT, "leo_%s.png" % weapon))
    meta["hero"]["leo_" + weapon] = {"file": "leo_%s.png" % weapon, "cell": [cw, ch], "anchor": [43, 63], "faces": "right",
                                    "anims": {n: {"row": i, "frames": len(f)} for i, (n, f) in enumerate(rows)},
                                    "timing_ms": {"idle": 500, "walk": 160, "attack": 70, "hit": 80}, "attack_hit_frame": 1}

for name, fn in [("greatsword", pixkit.icon_greatsword), ("hammer", pixkit.icon_hammer), ("shield", pixkit.icon_shield),
                 ("armour", pixkit.icon_armour), ("helmet", pixkit.icon_helmet), ("boots", pixkit.icon_boots), ("ring", pixkit.icon_ring)]:
    save(fn(), os.path.join(OUT, "icon_%s.png" % name))
    meta["icons"][name] = {"file": "icon_%s.png" % name, "size": [32, 32]}


FACES = {"zapper": "right", "dune_skitter": "left", "olympus_wyrm": "left"}  # flip to face the hero; "none" = symmetric, never flip


def rim(im, alpha=90):
    """1px soft light rim around the silhouette so enemies read on any ground (baked; no getImageData in the game)."""
    out = im.copy()
    px, src = out.load(), im.load()
    w, h = im.size
    for y in range(h):
        for x in range(w):
            if src[x, y][3] == 0 and any(0 <= x + dx < w and 0 <= y + dy < h and src[x + dx, y + dy][3] for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))):
                px[x, y] = (255, 255, 255, alpha)
    return out


def burst(im):
    """Two colours for the pixel shards when it dies: the most common ones in the brighter half of the sprite, so they show up on the
    ground (leaving out the ink outline and the see-through rim)."""
    px = sorted((p[:3] for p in im.getdata() if p[3] == 255 and p[:3] != pixkit.INK), key=lambda c: (max(c) + min(c), c))
    return ["#%02x%02x%02x" % k for k, _ in collections.Counter(px[len(px) // 2:]).most_common(2)]


def slug(n):
    return n.lower().replace("the ", "").replace(" ", "_")


for n, role, fn in pixaliens.ROSTER:
    files, cols = {}, {}
    for v in VARIANTS:
        im = rim(with_palette(v, fn))
        f = "%s_%s.png" % (slug(n), v)
        save(im, os.path.join(OUT, f))
        files[v], cols[v] = f, burst(im)
        w, h = im.size
    bbox = im.getbbox()
    meta["enemies"][slug(n)] = {"name": n, "role": role, "files": files, "burst": cols, "size": [w, h], "anchor": [(bbox[0] + bbox[2]) // 2, bbox[3] - 1], "faces": FACES.get(slug(n), "none")}

for n, fn in pixaliens.BOSSES:
    files, cols = {}, {}
    for v in VARIANTS:
        im = rim(with_palette(v, fn))
        f = "boss_%s_%s.png" % (slug(n), v)
        save(im, os.path.join(OUT, f))
        files[v], cols[v] = f, burst(im)
    bbox = im.getbbox()
    meta["bosses"][slug(n)] = {"name": n, "files": files, "burst": cols, "size": list(im.size), "anchor": [(bbox[0] + bbox[2]) // 2, bbox[3] - 1], "faces": FACES.get(slug(n), "none")}

# skill effects (v0.5.17): one row of frames per sheet
meta["fx"] = {}
for name, (im, m) in pixfx.build().items():
    save(im, os.path.join(OUT, name + ".png"))
    meta["fx"][name.replace("fx_", "")] = {"file": name + ".png", **m}

# map art: planet surfaces (with their chapter nodes), small planets, world card icons, the sun, the starfield
meta["map"] = {}
for name, im in pixplanets.build().items():
    save(im, os.path.join(OUT, "map", name + ".png"))
    meta["map"][name] = {"file": "map/%s.png" % name, "size": list(im.size)}
meta["map"]["earth_surface"]["nodes"] = [list(n) for n in pixplanets.EARTH_NODES]
meta["map"]["mars_surface"]["nodes"] = [list(n) for n in pixplanets.MARS_NODES]

json.dump(meta, open(os.path.join(OUT, "sprites.json"), "w"), indent=1)
# the game reads the same data from js/sprites.js (works when index.html is opened from disk, where fetch() of JSON is blocked)
js = os.path.join(ALT or os.path.join(os.path.dirname(__file__), "..", ".."), "js", "sprites.js")
os.makedirs(os.path.dirname(js), exist_ok=True)
with open(js, "w") as f:
    f.write("// Sprite data generated by tools/sprites/build.py: files, frame cells, anchors, animation timing. Do not edit by hand.\n'use strict';\n")
    f.write("const SPRITES=" + json.dumps(meta, separators=(",", ":")) + ";\n")
print("built", len(os.listdir(OUT)) + len(os.listdir(os.path.join(OUT, "map"))) - 1, "files into", os.path.normpath(OUT))
