#!/usr/bin/env python3
"""Generate LarpGram's original gift stickers (Telegram animated-sticker format, .tgs).

Original LarpGram designs: simple vector shapes in black/white/neon. Nothing here copies
Telegram's own gift artwork.

Output: <out>/gifts/<slug>.tgs (base gift), <out>/models/<slug>-<model>.tgs (NFT models),
        <out>/patterns/<name>.tgs (NFT patterns), plus catalog.json describing them.
"""
import json
import math
import sys
from pathlib import Path

from lottie import Color, NVector, objects
from lottie.exporters.core import export_tgs

FPS, FRAMES, SIZE = 60, 120, 512


def rgb(h: int) -> Color:
    return Color(((h >> 16) & 255) / 255, ((h >> 8) & 255) / 255, (h & 255) / 255)


def anim() -> objects.Animation:
    a = objects.Animation(FRAMES, FPS)
    a.width = a.height = SIZE
    return a


def layer(a, name="main"):
    lay = objects.ShapeLayer()
    lay.name = name
    lay.in_point, lay.out_point = 0, FRAMES
    a.add_layer(lay)
    return lay


def group(parent, name=""):
    g = parent.add_shape(objects.Group())
    g.name = name
    return g


def fill(g, color):
    g.add_shape(objects.Fill(rgb(color)))


def stroke(g, color, width):
    s = objects.Stroke(rgb(color), width)
    s.line_cap = objects.LineCap.Round
    s.line_join = objects.LineJoin.Round
    g.add_shape(s)


def poly(g, pts, closed=True):
    b = objects.Bezier()
    for p in pts:
        b.add_point(NVector(*p))
    if closed:
        b.close()
    g.add_shape(objects.Path(b))


def bez(g, pts):
    """pts: list of (vertex, in_tangent, out_tangent)."""
    b = objects.Bezier()
    for v, i, o in pts:
        b.add_point(NVector(*v), NVector(*i), NVector(*o))
    b.close()
    g.add_shape(objects.Path(b))


def finish(a):
    """Lottie draws the first shape on top: put detail sub-groups above the base shape."""
    for lay in a.layers:
        for g in lay.shapes:
            if isinstance(g, objects.Group):
                subs = [x for x in g.shapes if isinstance(x, objects.Group)]
                rest = [x for x in g.shapes if not isinstance(x, objects.Group)]
                g.shapes = list(reversed(subs)) + rest
    return a


def keyframes(prop, values):
    """values: list of (frame, value) ; loops smoothly."""
    for f, v in values:
        prop.add_keyframe(f, v if not isinstance(v, (list, tuple)) else NVector(*v), objects.easing.Sigmoid())


def pulse(g, lo=92, hi=104):
    g.transform.anchor_point.value = NVector(256, 256)
    g.transform.position.value = NVector(256, 256)
    keyframes(g.transform.scale, [(0, (lo, lo)), (FRAMES / 2, (hi, hi)), (FRAMES, (lo, lo))])


def wobble(g, deg=8):
    g.transform.anchor_point.value = NVector(256, 300)
    g.transform.position.value = NVector(256, 300)
    keyframes(g.transform.rotation, [(0, -deg), (FRAMES / 2, deg), (FRAMES, -deg)])


def bob(g, dy=18):
    keyframes(g.transform.position, [(0, (0, dy)), (FRAMES / 2, (0, -dy)), (FRAMES, (0, dy))])


# ----------------------------- designs -----------------------------
def heart(p):
    a = anim(); lay = layer(a); g = group(lay, "heart")
    bez(g, [((256, 430), (0, 0), (0, 0)),
            ((90, 250), (60, 70), (-50, -60)),
            ((170, 110), (-70, 0), (50, 0)),
            ((256, 170), (-30, -50), (30, -50)),
            ((342, 110), (-50, 0), (70, 0)),
            ((422, 250), (50, -60), (-60, 70))])
    stroke(g, p["line"], 14); fill(g, p["main"])
    shine = group(g, "shine"); poly(shine, [(150, 170), (190, 150), (200, 175), (165, 200)]); fill(shine, p["accent"])
    pulse(g, 90, 106)
    return finish(a)


def box(p):
    a = anim(); lay = layer(a); g = group(lay, "box")
    lid = group(g, "lid"); poly(lid, [(110, 190), (402, 190), (402, 240), (110, 240)]); stroke(lid, p["line"], 12); fill(lid, p["main"])
    body = group(g, "body"); poly(body, [(130, 240), (382, 240), (382, 420), (130, 420)]); stroke(body, p["line"], 12); fill(body, p["main"])
    rib = group(g, "ribbon"); poly(rib, [(236, 190), (276, 190), (276, 420), (236, 420)]); fill(rib, p["accent"])
    for side in (-1, 1):
        bow = group(g, "bow")
        el = objects.Ellipse(NVector(256 + side * 52, 160), NVector(110, 60)); bow.add_shape(el)
        stroke(bow, p["line"], 10); fill(bow, p["accent"])
    # "L" mark
    mark = group(g, "L"); poly(mark, [(160, 290), (180, 290), (180, 370), (215, 370), (215, 390), (160, 390)]); fill(mark, p["line"])
    bob(g, 14)
    return finish(a)


def crystal(p):
    a = anim(); lay = layer(a); g = group(lay, "crystal")
    poly(g, [(256, 440), (100, 220), (170, 120), (342, 120), (412, 220)]); stroke(g, p["line"], 12); fill(g, p["main"])
    for pts in ([(100, 220), (412, 220)], [(170, 120), (210, 220), (256, 440)], [(342, 120), (302, 220), (256, 440)],
                [(210, 220), (256, 120), (302, 220)]):
        f = group(g, "facet"); poly(f, pts, closed=False); stroke(f, p["accent"], 8)
    pulse(g, 94, 104); wobble(g, 5)
    return finish(a)


def rocket(p):
    a = anim(); lay = layer(a); g = group(lay, "rocket")
    flame = group(g, "flame"); poly(flame, [(226, 380), (286, 380), (256, 470)]); fill(flame, p["accent"])
    flame.transform.anchor_point.value = NVector(256, 380); flame.transform.position.value = NVector(256, 380)
    keyframes(flame.transform.scale, [(0, (100, 70)), (15, (100, 120)), (30, (100, 70)), (45, (100, 120)), (60, (100, 70)),
                                      (75, (100, 120)), (90, (100, 70)), (105, (100, 120)), (120, (100, 70))])
    for side in (-1, 1):
        fin = group(g, "fin"); poly(fin, [(256 + side * 50, 300), (256 + side * 110, 390), (256 + side * 45, 380)])
        stroke(fin, p["line"], 10); fill(fin, p["accent"])
    body = group(g, "body")
    bez(body, [((256, 60), (0, 0), (60, 60)), ((306, 380), (10, -150), (0, 0)), ((206, 380), (0, 0), (-10, -150))])
    stroke(body, p["line"], 12); fill(body, p["main"])
    win = group(g, "window"); win.add_shape(objects.Ellipse(NVector(256, 200), NVector(64, 64))); stroke(win, p["line"], 10); fill(win, p["accent"])
    bob(g, 22)
    return finish(a)


def crown(p):
    a = anim(); lay = layer(a); g = group(lay, "crown")
    poly(g, [(100, 380), (90, 170), (180, 270), (256, 130), (332, 270), (422, 170), (412, 380)]); stroke(g, p["line"], 14); fill(g, p["main"])
    band = group(g, "band"); poly(band, [(100, 340), (412, 340), (412, 400), (100, 400)]); stroke(band, p["line"], 12); fill(band, p["accent"])
    for x, y in ((90, 160), (256, 118), (422, 160)):
        j = group(g, "jewel"); j.add_shape(objects.Ellipse(NVector(x, y), NVector(40, 40))); stroke(j, p["line"], 8); fill(j, p["accent"])
    wobble(g, 7)
    return finish(a)


def coin(p):
    a = anim(); lay = layer(a); g = group(lay, "coin")
    outer = group(g, "outer"); outer.add_shape(objects.Ellipse(NVector(256, 256), NVector(330, 330))); stroke(outer, p["line"], 14); fill(outer, p["main"])
    inner = group(g, "inner"); inner.add_shape(objects.Ellipse(NVector(256, 256), NVector(250, 250))); stroke(inner, p["accent"], 10)
    mark = group(g, "L"); poly(mark, [(215, 175), (250, 175), (250, 305), (310, 305), (310, 340), (215, 340)]); fill(mark, p["line"])
    g.transform.anchor_point.value = NVector(256, 256); g.transform.position.value = NVector(256, 256)
    keyframes(g.transform.scale, [(0, (100, 100)), (30, (8, 100)), (60, (100, 100)), (90, (8, 100)), (120, (100, 100))])
    return finish(a)


def pattern(shape):
    """Single-colour symbol used as the NFT backdrop pattern."""
    a = anim(); lay = layer(a); g = group(lay, shape)
    if shape == "star":
        s = g.add_shape(objects.Star()); s.position.value = NVector(256, 256); s.inner_radius.value = 90; s.outer_radius.value = 200
        s.points.value = 5; s.star_type = objects.StarType.Star
    elif shape == "spark":
        poly(g, [(256, 40), (296, 216), (472, 256), (296, 296), (256, 472), (216, 296), (40, 256), (216, 216)])
    elif shape == "ring":
        g.add_shape(objects.Ellipse(NVector(256, 256), NVector(360, 360))); stroke(g, 0xFFFFFF, 60)
        return a
    else:  # "el" - the LarpGram L
        poly(g, [(150, 70), (240, 70), (240, 350), (390, 350), (390, 440), (150, 440)])
    fill(g, 0xFFFFFF)
    return finish(a)


GIFTS = [
    # slug, title, design, stars, convert, upgrade, limited
    ("neon-heart", "Neon Heart", heart, 15, 13, 25, None),
    ("larp-box", "Larp Box", box, 25, 21, 50, None),
    ("crystal", "Crystal", crystal, 50, 42, 100, None),
    ("rocket", "Rocket", rocket, 100, 85, 150, 1000),
    ("crown", "Crown", crown, 250, 210, 250, 500),
    ("l-coin", "L-Coin", coin, 500, 420, 300, 100),
]

BASE = {
    "neon-heart": {"main": 0xFF2D95, "accent": 0xFFFFFF, "line": 0x111111},
    "larp-box": {"main": 0x111111, "accent": 0xFFFFFF, "line": 0xFFFFFF},
    "crystal": {"main": 0x35E0FF, "accent": 0xFFFFFF, "line": 0x0B3A4A},
    "rocket": {"main": 0xF2F2F2, "accent": 0xFF5A1F, "line": 0x111111},
    "crown": {"main": 0xFFC83D, "accent": 0xC0186B, "line": 0x3A2500},
    "l-coin": {"main": 0xFFC83D, "accent": 0xFFF1B8, "line": 0x3A2500},
}

# NFT models: colour variants of every design. rarity in permille.
MODELS = [
    ("Classic", None, 400),
    ("Onyx", {"main": 0x161616, "accent": 0x9B9B9B, "line": 0xFFFFFF}, 250),
    ("Toxic", {"main": 0x7CFF4F, "accent": 0x111111, "line": 0x0F3300}, 150),
    ("Ultraviolet", {"main": 0x8A2BE2, "accent": 0x35E0FF, "line": 0x12002A}, 120),
    ("Platinum", {"main": 0xE5E4E2, "accent": 0x8FD3FF, "line": 0x2B2B2B}, 60),
    ("Larp Gold", {"main": 0xFFD700, "accent": 0x111111, "line": 0x111111}, 20),
]

PATTERNS = [("Stars", "star", 350), ("Sparks", "spark", 300), ("Rings", "ring", 250), ("Larp L", "el", 100)]

BACKDROPS = [  # name, center, edge, pattern, text, permille
    ("Midnight", 0x2B2B3A, 0x0D0D14, 0x5A5A7A, 0xFFFFFF, 220),
    ("Neon Pink", 0xFF5FB0, 0xA0145E, 0xFFC2E2, 0xFFFFFF, 160),
    ("Cyber Blue", 0x3FB6FF, 0x0B3E8C, 0xBFE6FF, 0xFFFFFF, 160),
    ("Acid", 0xB6FF4F, 0x3C7A00, 0xE6FFC2, 0x102000, 130),
    ("Sunset", 0xFFA24F, 0xC2185B, 0xFFE0B2, 0xFFFFFF, 120),
    ("Ivory", 0xF5F1E6, 0xC9BFA6, 0xFFFFFF, 0x2B2B2B, 100),
    ("Royal", 0x9C6BFF, 0x3A148C, 0xD9C8FF, 0xFFFFFF, 80),
    ("Pure Black", 0x1A1A1A, 0x000000, 0x3A3A3A, 0xFFFFFF, 30),
]


def main(out: Path):
    for d in ("gifts", "models", "patterns"):
        (out / d).mkdir(parents=True, exist_ok=True)
    catalog = {"gifts": [], "patterns": [], "backdrops": []}
    for sort, (slug, title, design, stars, conv, upg, limited) in enumerate(GIFTS):
        export_tgs(design(BASE[slug]), str(out / "gifts" / f"{slug}.tgs"))
        models = []
        for mname, palette, permille in MODELS:
            pal = palette or BASE[slug]
            mfile = f"{slug}-{mname.lower().replace(' ', '-')}.tgs"
            export_tgs(design(pal), str(out / "models" / mfile))
            models.append({"name": mname, "file": f"models/{mfile}", "rarity_permille": permille})
        catalog["gifts"].append({"slug": slug, "title": title, "file": f"gifts/{slug}.tgs", "stars": stars,
                                 "convert_stars": conv, "upgrade_stars": upg, "limited_total": limited,
                                 "sort": sort, "models": models})
    for name, shape, permille in PATTERNS:
        export_tgs(pattern(shape), str(out / "patterns" / f"{shape}.tgs"))
        catalog["patterns"].append({"name": name, "file": f"patterns/{shape}.tgs", "rarity_permille": permille})
    for name, c, e, pt, tx, permille in BACKDROPS:
        catalog["backdrops"].append({"name": name, "center_color": c, "edge_color": e, "pattern_color": pt,
                                     "text_color": tx, "rarity_permille": permille})
    (out / "catalog.json").write_text(json.dumps(catalog, indent=1, ensure_ascii=False))
    print("stickers written to", out)


if __name__ == "__main__":
    main(Path(sys.argv[1] if len(sys.argv) > 1 else "build"))
