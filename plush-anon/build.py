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

# ---------------------------------------------------------------- plush look
# Charcoal velvet plush: tone outline (not black ink), deep radial volume,
# soft sheen, dashed seams along edges -- like the Plush Pepe gift.
C = dict(edge="#060608", sh="#111115", base="#2b2b33", lt="#5d5d6c", seam="#80808f", sheen="#ffffff")

def pl_part(nm, pts, hl, far, center, seam_scale=0.9, col=C, seam=True, sheen=None):
    """hl = highlight point (top-right lit), far = point toward shadow side."""
    path = blob(pts)
    items = [path, stroke(rgb(col["edge"]), 7),
             path, rgrad([(0, col["lt"]), (.5, col["base"]), (1, col["sh"])], hl, far)]
    out = [grp(nm, items)]
    if sheen:
        sx, sy, sw, shh, so = sheen
        out.append(grp(nm + " sheen", [ell(sx, sy, sw, shh), fill(rgb(col["sheen"]), so)]))
    if seam:
        out.append(grp(nm + " seam", [path, stroke(rgb(col["seam"], 1), 2.2, 85, dash=(5, 4.5))],
                       tr(center, center, (seam_scale * 100, seam_scale * 100))))
    return out

def pl_tube(nm, pts, w, col=C, light_dir=(3, -6)):
    path = blob(pts, closed=False)
    lx, ly = light_dir
    return grp(nm, [
        path, stroke(rgb(col["edge"]), w + 10),
        path, stroke(rgb(col["sh"]), w),
        grp("m1", [path, stroke(rgb("#1d1d23"), w * .86)], tr((lx * .3, ly * .3))),
        grp("mid", [path, stroke(rgb(col["base"]), w * .66)], tr((lx * .6, ly * .6))),
        grp("m2", [path, stroke(rgb("#3e3e48"), w * .42)], tr((lx * 1.0, ly * 1.0))),
        grp("lit", [path, stroke(rgb(col["lt"]), w * .2, 55)], tr((lx * 1.4, ly * 1.4))),
        grp("seam", [path, stroke(rgb(col["seam"]), 2.2, 80, dash=(5, 4.5))], tr((-lx * 2.2, -ly * 2.2))),
    ])

RED, GRN, GOLD, GOLD_D = rgb("#e3262f"), rgb("#14914e"), rgb("#f6c75e"), rgb("#8a5c14")
INK = rgb("#121214")
WH = dict(edge="#6d6d78", sh="#a9a9b6", base="#ececf1", lt="#ffffff", seam="#b3b3c0", sheen="#ffffff")

def sneaker(nm, cx, cy, rot, sc=1.0):
    items = [
        grp("upper", [ell(0, -8, 84, 96), rgrad([(0, C["lt"]), (.55, C["base"]), (1, C["sh"])], [16, -40], [-40, 40]),
                      stroke(rgb(C["edge"]), 6)]),
        grp("midsole", [ell(0, 6, 72, 82), rgrad([(0, "#ffffff"), (.6, "#e6e6ee"), (1, "#9d9daa")], [12, -14], [-34, 40]),
                        stroke(rgb("#55555f"), 3)]),
        grp("tread", [ell(0, 10, 50, 60), rgrad([(0, "#4a4a55"), (1, "#141418")], [6, -4], [-26, 30])]),
        grp("tread seam", [ell(0, 10, 40, 50), stroke(rgb("#7a7a88"), 2, dash=(4, 4))]),
        grp("ms seam", [ell(0, 6, 64, 74), stroke(rgb("#b9b9c6"), 1.8, dash=(4, 4))]),
    ]
    for dy in (0, 10, 20):
        hw = 14 - abs(dy - 10) * .4
        items.append(grp("bar", [blob([(-hw, dy), (hw, dy)], closed=False), stroke(rgb("#62626e"), 3)]))
    return grp(nm, items, tr((cx, cy), (0, 0), (sc * 100, sc * 100), rot))

HEARTPTS = [(0, -36, 0), (24, -64), (58, -60), (74, -28), (62, 10), (30, 42), (0, 66, .25),
            (-30, 42), (-62, 10), (-74, -28), (-58, -60), (-24, -64)]
SMALLHEART = [(0, -4, 0), (6, -11), (13, -6), (11, 3), (0, 13, .3), (-11, 3), (-13, -6), (-6, -11)]

def emblem(cx, cy, r, rot=-12):
    return grp("emblem", [ell(0, 0, r * 2, r * 2), stroke(GOLD_D, 11), ell(0, 0, r * 2, r * 2), stroke(GOLD, 7),
                          ell(-r * .35, -r * .5, r * .55, r * .2), fill(rgb("#fff6d6"), 90),
                          grp("h", [blob(SMALLHEART), fill(GOLD), stroke(GOLD_D, 2)], tr((0, 1), (0, 0), (r * 5, r * 5)))],
               tr((cx, cy), (0, 0), (100, 100), rot))

# ---------------------------------------------------------------- rig
L = []  # bottom -> top

root = layer("ROOT", [], ty=3, p=(258, 246), a=(256, 256), s=(95, 95)); L.append(root)
# whole-body gentle sway, pivot at the seat
body = layer("BODY", [], ty=3, parent=root, p=(232, 404), a=(232, 404),
             r=anim([(0, 0), (45, -1.5), (90, 0), (135, 1.5), (180, 0)]),
             s=anim([(0, [100, 100, 100]), (60, [99, 102, 100]), (90, [99.4, 101.3, 100]),
                     (150, [100.6, 99.4, 100]), (180, [100, 100, 100])]))
L.append(body)

# right leg: long, stretched to the right, foot up (behind torso)
legR = layer("leg R", [pl_tube("leg", [(262, 392), (330, 404), (392, 392)], 54),
                       sneaker("shoe", 412, 368, -58, .92)],
             parent=root, p=(268, 392), a=(268, 392),
             r=anim([(0, 0), (30, -3), (60, 0), (120, 0), (138, -6), (156, 2), (172, 0), (180, 0)]))
L.append(legR)

torso_pts = [(150, 252), (212, 238), (296, 246), (334, 282), (330, 350), (300, 394), (232, 410), (168, 400), (142, 340)]
torso = layer("torso", pl_part("torso", torso_pts, [300, 270], [150, 410], (238, 324), .88,
                               sheen=(292, 282, 46, 26, 8)), parent=body)
L.append(torso)

# left leg: bent toward viewer, foot bottom-left (in front of torso)
legL = layer("leg L", [pl_tube("leg", [(196, 384), (160, 410), (134, 428)], 58),
                       sneaker("shoe", 120, 440, 34)],
             parent=root, p=(196, 386), a=(196, 386),
             r=anim([(0, 0), (90, 0), (106, 6), (122, -3), (138, 2), (152, 0), (180, 0)]))
L.append(legL)

# right arm (behind heart on the far side)
armR = layer("arm R", [pl_tube("arm", [(318, 262), (352, 292), (340, 330)], 44)], parent=body,
             p=anim([(0, [0, 0, 0]), (50, [0, 0, 0]), (70, [-5, 2, 0]), (98, [-5, 2, 0]), (114, [3, -1, 0]),
                     (130, [0, 0, 0]), (180, [0, 0, 0])]), a=(0, 0))
L.append(armR)

# ---- head (hood + mask)
head = layer("HEAD", [], ty=3, parent=body, p=(246, 268), a=(246, 268),
             r=anim([(0, 0), (40, 0), (68, -5), (98, -5), (124, 2.5), (146, 0), (180, 0)]),
             s=anim([(0, [100, 100, 100]), (68, [101.5, 98, 100]), (98, [101.5, 98, 100]),
                     (116, [98.5, 102, 100]), (134, [100, 100, 100]), (180, [100, 100, 100])]))
L.append(head)

hood_pts = [(118, 192), (122, 120), (166, 70), (234, 50), (302, 60), (354, 102), (372, 170),
            (358, 236), (312, 270), (242, 284), (170, 274), (130, 242)]
hood = layer("hood", pl_part("hood", hood_pts, [320, 90], [130, 270], (244, 168), .9,
                             sheen=(300, 82, 70, 26, 9)), parent=head)
L.append(hood)
stripe_pts = [(222, 40), (176, 72), (136, 130), (118, 200), (128, 270)]
stripe = layer("hood stripe", [grp("stripe", [blob(stripe_pts, False), stroke(GRN, 42, cap=1),
                                              blob(stripe_pts, False), stroke(RED, 14, cap=1)]),
                               grp("shade", [blob(stripe_pts, False), stroke(rgb("#000000"), 42, 28, cap=1)],
                                   tr((-10, 8)))], parent=head, tt=1)
hood_matte = layer("hood matte", [grp("m", [blob(hood_pts), fill(rgb("#ffffff"))],
                                      tr((244, 168), (244, 168), (97, 97)))], parent=head, td=True)
L += [stripe, hood_matte]

open_pts = [(194, 152), (216, 104), (272, 88), (326, 108), (348, 160), (338, 216), (302, 250),
            (252, 258), (210, 238), (190, 198)]
opening = layer("hood opening", [grp("open", [blob(open_pts), rgrad([(0, "#26262d"), (1, "#030304")], [280, 120], [200, 250]),
                                              stroke(rgb("#000000"), 4)]),
                                 grp("rim seam", [blob(open_pts), stroke(rgb(C["seam"]), 2.2, 85, dash=(5, 4.5))],
                                     tr((270, 172), (270, 172), (110, 110)))], parent=head)
L.append(opening)

mask_pts = [(208, 142), (232, 110), (280, 100), (322, 116), (340, 158), (332, 206), (306, 238),
            (274, 262, .4), (240, 240), (214, 206), (202, 172)]
face = pl_part("mask", mask_pts, [300, 120], [210, 250], (272, 180), .9, col=WH, sheen=(304, 124, 30, 14, 60))
cheek_s = anim([(0, [100, 100]), (52, [100, 100]), (70, [125, 122]), (98, [125, 122]), (126, [100, 100]), (180, [100, 100])])
eye_s = anim([(0, [100, 100]), (52, [100, 100]), (70, [108, 66]), (98, [108, 66]), (120, [100, 115]),
              (138, [100, 100]), (180, [100, 100])])
face += [grp("cheekL", [ell(0, 0, 32, 19), fill(rgb("#ff9db3"), 80)], tr((229, 196), (0, 0), cheek_s)),
         grp("cheekR", [ell(0, 0, 24, 16), fill(rgb("#ff9db3"), 80)], tr((317, 190), (0, 0), cheek_s))]
for nm, pts, w in [("browL", [(218, 152), (236, 140), (260, 146)], 7.5),
                   ("browR", [(286, 142), (304, 136), (322, 146)], 7),
                   ("mustL", [(272, 214), (252, 220), (234, 216), (224, 202)], 8.5),
                   ("mustR", [(272, 214), (290, 218), (306, 212), (314, 198)], 8),
                   ("smile", [(246, 230), (274, 238), (302, 228)], 3.6),
                   ("lashL", [(256, 166), (264, 160)], 3), ("lashR", [(316, 162), (322, 156)], 2.6)]:
    face.append(grp(nm, [blob(pts, False), stroke(INK, w)]))
face += [grp("eyeL", [blob([(-17, 4), (0, -8), (17, 4)], False), stroke(INK, 6.5)], tr((240, 170), (0, 0), eye_s)),
         grp("eyeR", [blob([(-14, 4), (0, -7), (14, 4)], False), stroke(INK, 6)], tr((302, 166), (0, 0), eye_s)),
         grp("nose", [blob([(274, 178), (284, 196), (272, 204)], False), stroke(rgb("#a7a7b4"), 3)]),
         grp("goatee", [blob([(266, 240, .3), (281, 240, .3), (274, 268, .2)]), fill(INK)])]
mask = layer("mask", face, parent=head)
hood_top = layer("hood emblem", [emblem(176, 112, 20, -28)], parent=head)
L += [mask, hood_top]

# ---- heart (glossy, hugged)
HP = blob(HEARTPTS)
heart = layer("HEART", [], ty=3, parent=body, p=(282, 302), a=(282, 302),
              s=anim([(0, [100, 100, 100]), (50, [100, 100, 100]), (68, [91, 105, 100]), (98, [92, 104, 100]),
                      (112, [106, 95.5, 100]), (126, [97.5, 102.5, 100]), (140, [101, 99.4, 100]),
                      (154, [100, 100, 100]), (180, [100, 100, 100])]))
HT = lambda: tr((282, 302), (0, 0), (100, 100), -14)
heart_base = layer("heart", [grp("heart", [HP, stroke(rgb("#000000"), 6), HP,
                                           rgrad([(0, "#6a6a78"), (.35, "#26262e"), (1, "#040405")], [-36, -44], [70, 66])], HT())],
                   parent=heart)
band = layer("heart band", [grp("band", [blob([(-95, 0), (95, 0)], False), stroke(GRN, 32, cap=1),
                                          blob([(-95, 0), (95, 0)], False), stroke(RED, 11, cap=1)],
                                tr((282, 302), (0, -12), (100, 100), -14))], parent=heart, tt=1)
heart_matte = layer("heart matte", [grp("m", [HP, fill(rgb("#ffffff"))], HT())], parent=heart, td=True)
gloss_o = anim([(0, 75), (60, 75), (100, 100), (140, 75), (180, 75)])
heart_top = layer("heart gloss", [
    grp("rim", [blob([(52, -56), (70, -30), (66, 0)], False), stroke(rgb("#ffffff"), 4, 35)], HT()),
    grp("gloss", [blob([(-54, -40), (-38, -58), (-16, -56), (-32, -38), (-48, -28)]), fill(rgb("#ffffff"), 70)],
        tr((282, 302), (0, 0), (100, 100), -14, gloss_o)),
    grp("spark", [ell(-58, -16, 8, 8), fill(rgb("#ffffff"), 80)], HT()),
    emblem(281, 292, 19, -14)], parent=heart)
L += [heart_base, band, heart_matte, heart_top]

# ---- left arm wraps across the front of the heart, glove hand
armL_p = anim([(0, [0, 0, 0]), (50, [0, 0, 0]), (70, [5, -2, 0]), (98, [5, -2, 0]), (114, [-3, 1, 0]),
               (130, [0, 0, 0]), (180, [0, 0, 0])])
glove = blob([(-20, -6), (-8, -20), (12, -18), (22, -4), (18, 14), (0, 20), (-16, 14)])
armL = layer("arm L", [pl_tube("arm", [(170, 296), (204, 340), (264, 344), (300, 330)], 44),
                       grp("hand", [glove, stroke(rgb(WH["edge"]), 5), glove,
                                    rgrad([(0, "#ffffff"), (.6, "#ececf1"), (1, "#a9a9b6")], [8, -12], [-20, 20]),
                                    grp("seam", [glove, stroke(rgb(WH["seam"]), 1.8, dash=(4, 4))], tr((0, 0), (0, 0), (78, 78)))],
                           tr((308, 324), (0, 0), (100, 100), -20))],
             parent=body, p=armL_p, a=(0, 0))
handR = layer("hand R", [grp("hand", [glove, stroke(rgb(WH["edge"]), 5), glove,
                                      rgrad([(0, "#ffffff"), (.6, "#ececf1"), (1, "#a9a9b6")], [8, -12], [-20, 20]),
                                      grp("seam", [glove, stroke(rgb(WH["seam"]), 1.8, dash=(4, 4))], tr((0, 0), (0, 0), (78, 78)))],
                             tr((330, 334), (0, 0), (90, 90), 60))],
                parent=armR)
L += [armL, handR]

anim_json = {"v": "5.7.0", "fr": FR, "ip": 0, "op": OP, "w": W, "h": H, "nm": "Plush Anon", "ddd": 0,
             "assets": [], "layers": list(reversed(L))}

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
