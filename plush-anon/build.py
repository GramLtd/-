#!/usr/bin/env python3
"""Fan-made plush gift model "Plush Anon" -> Lottie JSON + Telegram .tgs.

Telegram rules respected: 512x512, 60 fps, 180 frames (3 s), seamless loop,
transparent background, vector shapes only (no images, text, expressions),
gzipped output <= 64 KB.
"""
import gzip, json, math, os, sys

FR, OP, W, H = 60, 180, 512, 512

# ---------------------------------------------------------------- helpers
def rgb(h, a=1.0):
    h = h.lstrip('#')
    return [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)] + [a]

def st(v):  # static property
    return {"a": 0, "k": v}

EASE = {"io": ([.42], [0], [.58], [1]), "out": ([.0], [.65], [.51], [.99]),
        "pop": ([.94], [.75], [.34], [.94])}

def anim(keys, ease="io"):
    """keys: list of (frame, value). First==last value for seamless loop."""
    ox, oy, ix, iy = EASE[ease]
    out = []
    for i, (t, v) in enumerate(keys):
        v = v if isinstance(v, list) else [v]
        k = {"t": t, "s": v}
        if i < len(keys) - 1:
            n = len(v)
            k["o"] = {"x": ox * n, "y": oy * n}
            k["i"] = {"x": ix * n, "y": iy * n}
        out.append(k)
    return {"a": 1, "k": out}

def blob(pts, closed=True, tension=1.0):
    """Smooth path through points (Catmull-Rom). pt=(x,y) or (x,y,k) k=tangent scale."""
    n = len(pts)
    V, I, O = [], [], []
    for i, p in enumerate(pts):
        x, y = p[0], p[1]
        k = p[2] if len(p) > 2 else 1.0
        if closed:
            a, b = pts[(i - 1) % n], pts[(i + 1) % n]
        else:
            a = pts[max(i - 1, 0)]; b = pts[min(i + 1, n - 1)]
        tx = (b[0] - a[0]) / 6 * tension * k
        ty = (b[1] - a[1]) / 6 * tension * k
        V.append([x, y]); I.append([-tx, -ty]); O.append([tx, ty])
    return {"ty": "sh", "ks": st({"c": closed, "v": V, "i": I, "o": O})}

def ell(cx, cy, w, h):
    return {"ty": "el", "p": st([cx, cy]), "s": st([w, h])}

def fill(c, o=100):
    return {"ty": "fl", "c": st(c), "o": st(o), "r": 1}

def stroke(c, w, o=100, dash=None, cap=2):
    s = {"ty": "st", "c": st(c), "o": st(o), "w": st(w), "lc": cap, "lj": 2}
    if dash:
        s["d"] = [{"n": "d", "nm": "dash", "v": st(dash[0])},
                  {"n": "g", "nm": "gap", "v": st(dash[1])},
                  {"n": "o", "nm": "offset", "v": st(0)}]
    return s

def rgrad(stops, s, e, hl=0, ha=0):
    """Radial gradient fill. stops: [(pos, hex)]."""
    k = []
    for p, c in stops:
        k += [p] + rgb(c)[:3]
    return {"ty": "gf", "o": st(100), "r": 1, "t": 2, "s": st(s), "e": st(e),
            "h": st(hl), "a": st(ha), "g": {"p": len(stops), "k": st(k)}}

def tr(p=(0, 0), a=(0, 0), s=(100, 100), r=0, o=100):
    return {"ty": "tr", "p": p if isinstance(p, dict) else st(list(p)),
            "a": st(list(a)), "s": s if isinstance(s, dict) else st(list(s)),
            "r": r if isinstance(r, dict) else st(r),
            "o": o if isinstance(o, dict) else st(o)}

def grp(nm, items, t=None):
    """items are listed bottom->top. Shapes followed by paints form one run
    (paints listed bottom->top too); nested groups are standalone units."""
    units, shapes, paints = [], [], []
    def flush():
        if shapes or paints:
            units.append({"ty": "gr", "nm": nm, "it": shapes + list(reversed(paints)) + [tr()]})
        shapes.clear(); paints.clear()
    for it in items:
        if it["ty"] in ("sh", "el", "rc"):
            if paints: flush()
            shapes.append(it)
        elif it["ty"] in ("fl", "st", "gf"):
            paints.append(it)
        else:
            flush(); units.append(it)
    flush()
    return {"ty": "gr", "nm": nm, "it": list(reversed(units)) + [t or tr()]}

_ind = [0]
def layer(nm, shapes, parent=None, ty=4, p=(256, 256), a=(256, 256), s=(100, 100),
          r=0, o=100, td=None, tt=None):
    _ind[0] += 1
    L = {"ddd": 0, "ind": _ind[0], "ty": ty, "nm": nm, "ip": 0, "op": OP, "st": 0, "sr": 1,
         "ks": {"o": o if isinstance(o, dict) else st(o),
                "r": r if isinstance(r, dict) else st(r),
                "p": p if isinstance(p, dict) else st(list(p) + [0]),
                "a": st(list(a) + [0]),
                "s": s if isinstance(s, dict) else st(list(s) + [100])},
         "ao": 0, "bm": 0}
    if ty == 4:
        L["shapes"] = list(reversed(shapes))
    if parent:
        L["parent"] = parent["ind"]
    if td: L["td"] = 1
    if tt: L["tt"] = tt
    return L

def plush(nm, path, base, light, edge, stitch, gs, ge, scale_inner=0.88, center=None):
    """Plush part: gradient body, dark outline, inner dashed stitch."""
    items = [path, rgrad([(0, light), (1, base)], gs, ge), stroke(rgb(edge), 5)]
    out = [grp(nm, items)]
    if center:
        out.append(grp(nm + " stitch", [path, stroke(rgb(stitch, .9), 2.2, dash=(5, 5))],
                       tr(center, center, (scale_inner * 100, scale_inner * 100))))
    return out

def limb(nm, pts, w, base, edge, hi):
    path = blob(pts, closed=False)
    return grp(nm, [path, stroke(rgb(edge), w + 9), path, stroke(rgb(base), w),
                    path, stroke(rgb(hi, .55), w * .28)],
               tr((-2, -6), (0, 0)))

# ---------------------------------------------------------------- palette
BLK, BLK_L, BLK_E, BLK_S = "#1b1b1f", "#45454d", "#050505", "#5a5a64"
WHT, WHT_S, WHT_E = "#ffffff", "#c9c9d2", "#2a2a2e"
RED, GRN, GOLD, GOLD_D = rgb("#e3262f"), rgb("#13894a"), rgb("#f2c15c"), rgb("#9a6a1c")
PINK = rgb("#ff9fb4")

def sneaker(cx, cy, rot):
    items = [
        grp("upper", [ell(0, -6, 92, 104), fill(rgb(BLK)), stroke(rgb(BLK_E), 5)]),
        grp("midsole", [ell(0, 6, 80, 88), rgrad([(0, "#ffffff"), (1, "#cfcfd8")], [-14, -10], [40, 30]),
                        stroke(rgb(WHT_E), 3)]),
        grp("tread", [ell(0, 10, 56, 64), rgrad([(0, "#3b3b42"), (1, "#141417")], [-8, 0], [30, 30])]),
        grp("tread stitch", [ell(0, 10, 44, 52), stroke(rgb("#6a6a75"), 2, dash=(4, 4))]),
    ]
    for dy in (-6, 6, 18, 28):
        hw = 18 - abs(dy - 10) * .35
        items.append(grp("bar", [blob([(-hw, dy), (hw, dy)], closed=False),
                                 stroke(rgb("#5a5a64"), 3)]))
    return grp("sneaker", items, tr((cx, cy), (0, 0), (100, 100), rot))

# ---------------------------------------------------------------- layers
layers = []  # collected bottom -> top

root = layer("ROOT", [], ty=3, p=(256, 244), a=(256, 256), s=(93, 93))
body = layer("BODY ctrl", [], ty=3, parent=root, p=(256, 425), a=(256, 425),
             s=anim([(0, [100, 100, 100]), (60, [99, 102.5, 100]), (90, [99.5, 101.5, 100]),
                     (150, [100.5, 99.3, 100]), (180, [100, 100, 100])]))

def foot_layer(nm, hip, pts, sx, sy, srot, rkeys):
    sh = [limb("leg", pts, 58, BLK, BLK_E, BLK_L), sneaker(sx, sy, srot)]
    return layer(nm, sh, parent=root, p=hip, a=hip, r=anim(rkeys))

footR = foot_layer("foot R", (318, 395), [(312, 392), (360, 420), (392, 440)], 404, 446, -28,
                   [(0, 0), (96, 0), (112, 7), (128, -4), (144, 2), (160, 0), (180, 0)])
footL = foot_layer("foot L", (196, 395), [(202, 392), (150, 420), (118, 440)], 106, 446, 28,
                   [(0, 0), (104, 0), (120, -7), (136, 4), (152, -2), (168, 0), (180, 0)])

torso_path = blob([(178, 268), (256, 248), (336, 270), (356, 345), (330, 408), (256, 426),
                   (182, 408), (156, 345)])
torso = layer("torso", plush("torso", torso_path, BLK, BLK_L, BLK_E, BLK_S, [230, 300], [360, 420],
                             .86, (256, 345)), parent=body)

# --- head
head = layer("HEAD ctrl", [], ty=3, parent=body, p=(262, 290), a=(262, 290),
             r=anim([(0, 0), (40, 0), (70, -6), (98, -6), (128, 2), (150, 0), (180, 0)]),
             s=anim([(0, [100, 100, 100]), (70, [101, 98.5, 100]), (98, [101, 98.5, 100]),
                     (118, [98.5, 102, 100]), (136, [100, 100, 100]), (180, [100, 100, 100])], "io"))

hood_path = blob([(128, 205), (146, 115), (238, 62), (338, 84), (386, 165), (378, 252),
                  (318, 296), (206, 300), (146, 266)])
hood_items = plush("hood", hood_path, BLK, BLK_L, BLK_E, BLK_S, [210, 110], [380, 300], .9, (258, 185))
hood_items.append(grp("opening", [ell(270, 198, 162, 176),
                                  rgrad([(0, "#2a2a30"), (1, "#050506")], [270, 230], [270, 110]),
                                  stroke(rgb("#000000"), 4)]))
hood = layer("hood", hood_items, parent=head)

# mask
mask_path = blob([(206, 158), (240, 124), (300, 124), (336, 158), (340, 214), (314, 262),
                  (270, 288), (226, 262), (200, 214)])
face = [grp("mask", [mask_path, rgrad([(0, "#ffffff"), (.65, "#f4f4f7"), (1, "#b9b9c4")], [250, 165], [350, 280]),
                     stroke(rgb(WHT_E), 4)]),
        grp("mask stitch", [mask_path, stroke(rgb(WHT_S), 2, dash=(5, 5))],
            tr((270, 205), (270, 205), (88, 88)))]
cheek_s = anim([(0, [100, 100]), (55, [100, 100]), (72, [128, 125]), (98, [128, 125]),
                (126, [100, 100]), (180, [100, 100])])
for cx in (214, 324):
    face.append(grp("cheek", [ell(0, 0, 30, 18), fill(PINK, 85)], tr((cx, 222), (0, 0), cheek_s)))
eye_s = anim([(0, [100, 100]), (55, [100, 100]), (72, [108, 70]), (98, [108, 70]),
              (122, [100, 112]), (140, [100, 100]), (180, [100, 100])])
for side in (-1, 1):
    m = lambda x: 270 + side * x
    face.append(grp("brow", [blob([(m(14), 164), (m(32), 154), (m(56), 160)], False),
                             stroke(rgb("#111114"), 8)]))
    face.append(grp("eye", [blob([(-16, 4), (0, -8), (16, 4)], False), stroke(rgb("#111114"), 6.5)],
                    tr((m(34), 192), (0, 0), eye_s)))
    face.append(grp("mustache", [blob([(m(2), 236), (m(22), 241), (m(44), 236), (m(56), 222)], False),
                                 stroke(rgb("#111114"), 9)]))
    face.append(grp("lash", [blob([(m(50), 188), (m(58), 182)], False), stroke(rgb("#111114"), 3)]))
face.append(grp("nose", [blob([(266, 206), (276, 222), (266, 228)], False), stroke(rgb("#b4b4bf"), 3)]))
face.append(grp("smile", [blob([(240, 252), (270, 262), (300, 252)], False), stroke(rgb("#111114"), 4)]))
face.append(grp("goatee", [blob([(262, 266, .3), (278, 266, .3), (270, 292, .2)]), fill(rgb("#111114"))]))
mask_l = layer("face", face, parent=head)

# stripe on hood (matted by hood silhouette)
hood_matte = layer("hood matte", [grp("m", [hood_path, fill(rgb("#ffffff"))])], parent=head, td=True)
sp = [(236, 50), (196, 90), (160, 160), (150, 230), (160, 300)]
stripe = layer("hood stripe", [grp("stripe", [blob(sp, False), stroke(GRN, 40, cap=1),
                                              blob(sp, False), stroke(RED, 14, cap=1)])],
               parent=head, tt=1)

def badge(cx, cy, r, sc=1.0):
    hp = blob([(0, -4, 0), (6, -11), (13, -6), (11, 3), (0, 13, .3), (-11, 3), (-13, -6), (-6, -11)])
    return grp("badge", [ell(0, 0, r * 2, r * 2), stroke(GOLD_D, 12), ell(0, 0, r * 2, r * 2),
                         stroke(GOLD, 8), ell(-r * .35, -r * .45, r * .5, r * .22), fill(rgb("#fff3c9"), 90),
                         grp("h", [hp, fill(GOLD), stroke(GOLD_D, 2)], tr((0, 1), (0, 0), (r * 5, r * 5)))],
               tr((cx, cy), (0, 0), (sc * 100, sc * 100), -12))
hood_top = layer("hood outline", [grp("edge", [hood_path, stroke(rgb(BLK_E), 5)]), badge(200, 128, 24)],
                 parent=head)

# --- heart
heart = layer("HEART ctrl", [], ty=3, parent=body, p=(262, 352), a=(262, 352),
              s=anim([(0, [100, 100, 100]), (50, [100, 100, 100]), (70, [90, 106, 100]),
                      (88, [92, 104.5, 100]), (104, [107, 95, 100]), (118, [97, 103, 100]),
                      (132, [101.5, 99, 100]), (146, [100, 100, 100]), (180, [100, 100, 100])], "io"))
HP = blob([(0, -36, 0), (24, -64), (58, -60), (74, -28), (62, 10), (30, 42), (0, 66, .25),
           (-30, 42), (-62, 10), (-74, -28), (-58, -60), (-24, -64)])
def at(path):
    return grp("p", [path], tr((262, 352)))
heart_base = layer("heart", [grp("heart", [HP, rgrad([(0, "#5a5a66"), (.45, "#1c1c22"), (1, "#050507")],
                                                     [-30, -40], [80, 70]), stroke(rgb("#000000"), 5)],
                                 tr((262, 352)))], parent=heart)
heart_matte = layer("heart matte", [grp("m", [HP, fill(rgb("#ffffff"))], tr((262, 352)))], parent=heart, td=True)
band = layer("heart band", [grp("band", [blob([(-90, 0), (90, 0)], False), stroke(GRN, 34, cap=1),
                                          blob([(-90, 0), (90, 0)], False), stroke(RED, 12, cap=1)],
                                tr((262, 340), (0, 0), (100, 100), -6))], parent=heart, tt=1)
gloss_o = anim([(0, 70), (60, 70), (100, 100), (140, 70), (180, 70)])
heart_top = layer("heart gloss", [
    grp("gloss", [blob([(-50, -40), (-34, -56), (-14, -54), (-30, -36), (-46, -26)]), fill(rgb("#ffffff"), 55)],
        tr((262, 352), (0, 0), (100, 100), 0, gloss_o)),
    grp("spark", [ell(-52, -16, 8, 8), fill(rgb("#ffffff"), 70)], tr((262, 352))),
    badge(262, 338, 21)], parent=heart)

# --- arms
arm_off = lambda d: anim([(0, [0, 0]), (50, [0, 0]), (70, [d, 2]), (88, [d * .8, 2]), (104, [-d * .5, -1]),
                          (120, [d * .2, 0]), (140, [0, 0]), (180, [0, 0])])
sleeves = layer("sleeves", [limb("sleeve L", [(186, 284), (176, 330), (204, 378)], 50, BLK, BLK_E, BLK_L),
                            limb("sleeve R", [(334, 286), (346, 332), (318, 380)], 50, BLK, BLK_E, BLK_L)],
                parent=body)
def mitt(cx, cy, side, d):
    path = blob([(-24, -6), (-10, -24), (12, -22), (26, -4), (20, 18), (0, 24), (-20, 16)])
    thumb = blob([(0, -9), (11, -2), (6, 10), (-6, 6)])
    return grp("mitt", [path, rgrad([(0, "#ffffff"), (1, "#c2c2cc")], [-8, -10], [30, 26]), stroke(rgb(WHT_E), 4),
                        grp("stitch", [path, stroke(rgb(WHT_S), 1.8, dash=(4, 4))], tr((0, 0), (0, 0), (78, 78))),
                        grp("thumb", [thumb, fill(rgb("#f4f4f7")), stroke(rgb(WHT_E), 3)],
                            tr((side * -18, -16), (0, 0), (100, 100), side * 30))],
               tr({"a": 1, "k": [dict(k, s=[k["s"][0] + cx, k["s"][1] + cy]) for k in arm_off(d)["k"]]},
                  (0, 0), (100, 100), side * 15))
mitts = layer("mitts", [mitt(214, 384, 1, 7), mitt(312, 386, -1, -7)], parent=body)

# --- little hearts popping on release
def pop_heart(nm, x0, y0, dx, t0, sc, col):
    hp = blob([(0, -4, 0), (6, -11), (13, -6), (11, 3), (0, 13, .3), (-11, 3), (-13, -6), (-6, -11)])
    p = anim([(0, [x0, y0, 0]), (t0, [x0, y0, 0]), (t0 + 60, [x0 + dx, y0 - 90, 0]), (180, [x0 + dx, y0 - 90, 0])], "out")
    s = anim([(0, [0, 0, 100]), (t0, [0, 0, 100]), (t0 + 14, [sc * 1.2, sc * 1.2, 100]), (t0 + 24, [sc, sc, 100]),
              (t0 + 60, [sc * .7, sc * .7, 100]), (180, [0, 0, 100])], "out")
    o = anim([(0, 0), (t0, 0), (t0 + 6, 100), (t0 + 40, 100), (t0 + 60, 0), (180, 0)])
    return layer(nm, [grp("h", [hp, fill(col), stroke(rgb("#000000"), 1.2)])], parent=root, p=p, a=(0, 0), s=s, o=o)
pops = [pop_heart("pop1", 330, 310, 60, 100, 150, RED), pop_heart("pop2", 196, 312, -56, 108, 120, GRN),
        pop_heart("pop3", 350, 340, 90, 118, 95, RED)]

stack = [root, footR, footL, body, torso, sleeves, hood, mask_l, stripe, hood_matte, hood_top,
         heart_base, band, heart_matte, heart_top, mitts] + pops
# matte layer must sit directly above its target in the top-first array
anim_json = {"v": "5.7.0", "fr": FR, "ip": 0, "op": OP, "w": W, "h": H, "nm": "Plush Anon", "ddd": 0,
             "assets": [], "layers": list(reversed(stack))}
def round_floats(o):
    if isinstance(o, float): return round(o, 3)
    if isinstance(o, list): return [round_floats(x) for x in o]
    if isinstance(o, dict): return {k: round_floats(v) for k, v in o.items()}
    return o
anim_json = round_floats(anim_json)

out = sys.argv[1] if len(sys.argv) > 1 else os.path.dirname(os.path.abspath(__file__))
raw = json.dumps(anim_json, separators=(",", ":"))
open(os.path.join(out, "plush_anon.json"), "w").write(raw)
with gzip.open(os.path.join(out, "plush_anon.tgs"), "wb", compresslevel=9) as f:
    f.write(raw.encode())
print("json", len(raw), "tgs", os.path.getsize(os.path.join(out, "plush_anon.tgs")))
