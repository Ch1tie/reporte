import functools, math, subprocess
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H, S, FPS = 1280, 720, 2, 25
K = 3  # px por unidad del mapa base
BG, FLOOR, WALL, GRID = (16, 20, 30), (58, 54, 46), (196, 178, 140), (70, 66, 57)
TC, CTC, BOMB = (255, 166, 38), (70, 160, 255), (255, 60, 60)
O = (640, 300)
FLOORS = [(60, 60, 330, 250), (120, 250, 220, 470), (70, 460, 340, 580), (330, 75, 660, 145), (650, 35, 910, 150),
          (780, 150, 880, 310), (700, 300, 950, 530), (430, 120, 540, 575), (330, 500, 700, 570), (540, 330, 700, 400),
          (330, 170, 430, 235)]
SITES = {"B": (195, 150), "A": (825, 415)}
ease = lambda x: x * x * (3 - 2 * x)
lerp = lambda a, b, u: a + (b - a) * u
cl = lambda x: max(0., min(1., x))


@functools.lru_cache(None)
def font(sz, w="Bold"):
    return ImageFont.truetype(f"/usr/share/fonts/opentype/inter/Inter-{w}.otf", sz)


@functools.lru_cache(None)
def base():
    im = Image.new("RGB", (1000 * K, 600 * K), BG); d = ImageDraw.Draw(im)
    for x0, y0, x1, y1 in FLOORS:
        d.rectangle((x0 * K - 9, y0 * K - 9, x1 * K + 9, y1 * K + 9), fill=WALL)
    for x0, y0, x1, y1 in FLOORS:
        d.rectangle((x0 * K, y0 * K, x1 * K, y1 * K), fill=FLOOR)
    for g in range(0, 1000, 25):
        d.line((g * K, 0, g * K, 600 * K), fill=GRID, width=1); d.line((0, g * K, 1000 * K, g * K), fill=GRID, width=1)
    m = Image.new("L", im.size, 0); md = ImageDraw.Draw(m)
    for x0, y0, x1, y1 in FLOORS:
        md.rectangle((x0 * K, y0 * K, x1 * K, y1 * K), fill=255)
    im = Image.composite(im, Image.new("RGB", im.size, BG), m.point(lambda v: 255 if v else 0))
    d = ImageDraw.Draw(im)
    for n, (x, y) in SITES.items():
        d.ellipse(((x - 70) * K, (y - 70) * K, (x + 70) * K, (y + 70) * K), outline=(230, 70, 70), width=4 * K)
        d.text((x * K, y * K), n, font=font(70 * K, "Black"), fill=(230, 70, 70, 255), anchor="mm")
    for t, (x, y), c in (("SPAWN T", (205, 540), TC), ("SPAWN CT", (780, 70), CTC)):
        d.text((x * K, y * K), t, font=font(15 * K), fill=c, anchor="mm")
    return im


# Ronda tipo: rutas (tiempo de ronda, x, y) y eventos
T = {"IGL": [(0, 175, 505), (4, 170, 420), (11, 170, 330), (14, 200, 220)],
     "SUPPORT": [(0, 105, 535), (3, 165, 420), (6, 165, 360), (13, 150, 240)],
     "ENTRY": [(0, 235, 548), (5.5, 170, 300), (7.5, 190, 185)],
     "AWP": [(0, 290, 508), (7, 170, 330), (8.5, 175, 262)],
     "LURKER": [(0, 325, 558), (6, 480, 500), (11, 485, 260), (14.5, 440, 205)]}
C = {"ANCHOR": [(0, 95, 95)], "CT2": [(0, 820, 380)], "CT3": [(0, 890, 470)],
     "ROT": [(0, 760, 95), (11, 560, 110), (14, 400, 110), (16, 340, 135)], "CT4": [(0, 860, 250)]}
SHOTS = [(8.0, "ANCHOR", "ENTRY"), (10.0, "AWP", "ANCHOR"), (15.2, "LURKER", "ROT")]
SMOKE, FLASH = (3.5, (165, 420), (300, 120)), (6.2, (205, 150))


def path(k, t):
    p = k if isinstance(k, list) else T.get(k) or C[k]
    if t <= p[0][0]: return p[0][1:]
    for (t0, x0, y0), (t1, x1, y1) in zip(p, p[1:]):
        if t <= t1:
            u = ease((t - t0) / (t1 - t0)); return lerp(x0, x1, u), lerp(y0, y1, u)
    return p[-1][1:]


def dead(k, t):
    return next((s for s, _, v in SHOTS if v == k and t >= s), None)


def cam_tx(c, z):
    s = 0.95 * z * S
    return s, lambda x, y: (O[0] * S + (x - c[0]) * s, O[1] * S + (y - c[1]) * s)


def fondo(c, z):
    s = 0.95 * z * S
    a = K / s
    return base().transform((W * S, H * S), Image.AFFINE,
                            (a, 0, c[0] * K - O[0] * S * a, 0, a, c[1] * K - O[1] * S * a), Image.BILINEAR, fillcolor=BG)


def mezcla(c, f):
    return tuple(int(lerp(BG[i], c[i], f)) for i in range(3))


def jugador(d, P, s, x, y, col, nombre, foco, muerto, t):
    X, Y = P(x, y); r = 15 * s
    f = 1 if foco in (None, nombre) else .35
    if muerto is not None:
        q = 11 * s; c = mezcla((150, 150, 150), f)
        d.line((X - q, Y - q, X + q, Y + q), fill=c, width=int(4 * s)); d.line((X - q, Y + q, X + q, Y - q), fill=c, width=int(4 * s))
        return
    if foco == nombre:
        g = r * (1.9 + .25 * math.sin(t * 6))
        d.ellipse((X - g, Y - g, X + g, Y + g), outline=mezcla(col, .9), width=int(3 * s))
    d.ellipse((X - r, Y - r, X + r, Y + r), fill=mezcla(col, f), outline=mezcla((255, 255, 255), f), width=int(2.5 * s))
    if nombre[:2] != "CT" and nombre != "ROT":
        fs = 30 if foco == nombre else 17
        d.text((X, Y - r - 6 * S), nombre, font=font(int(fs * S)), fill=mezcla((255, 255, 255), f), anchor="md",
               stroke_width=int(3 * S), stroke_fill=BG)


def disparo(d, P, a, b, u):
    (ax, ay), (bx, by) = P(*a), P(*b)
    if u < 1:
        d.line((ax, ay, lerp(ax, bx, min(1, u * 3)), lerp(ay, by, min(1, u * 3))), fill=(255, 240, 160), width=int(3 * S))
        g = 14 * S * (1 - u); d.ellipse((ax - g, ay - g, ax + g, ay + g), fill=(255, 230, 120))


def humo(im, P, s, x, y, u):
    lay = Image.new("RGBA", im.size, (0, 0, 0, 0)); d = ImageDraw.Draw(lay)
    rng = np.random.default_rng(3)
    for _ in range(14):
        ox, oy, rr = rng.normal(0, 22, 2).tolist() + [rng.uniform(26, 40)]
        X, Y = P(x + ox * u, y + oy * u); R = rr * s * ease(cl(u * 1.6))
        d.ellipse((X - R, Y - R, X + R, Y + R), fill=(205, 210, 215, 150))
    return Image.alpha_composite(im, lay.filter(ImageFilter.GaussianBlur(6 * S)))


@functools.lru_cache(None)
def sombra():
    a = np.clip((np.arange(H * S) - 470 * S) / (130 * S), 0, 1) * 215
    return Image.fromarray(np.broadcast_to(a[:, None], (H * S, W * S)).astype(np.uint8))


def caja(d, txt, rol, col):
    if rol:
        w = d.textlength(rol, font=font(34 * S, "Black")) + 50 * S
        d.rounded_rectangle((60 * S, 560 * S, 60 * S + w, 612 * S), 14 * S, fill=col)
        d.text((60 * S + w / 2, 586 * S), rol, font=font(34 * S, "Black"), fill=(20, 20, 24), anchor="mm")
    if txt:
        d.text((60 * S, 628 * S), txt, font=font(46 * S, "ExtraBold"), fill=(255, 255, 255), anchor="la",
               stroke_width=int(4 * S), stroke_fill=BG)


def ronda(sp, u):
    a, b = sp.get("rt", (0, 1)); t = lerp(a, b, u); foco = sp.get("foco")
    z0, z1 = sp.get("z", (1.05, 1.25))
    c0 = sp.get("c", (500, 300)); c1 = sp.get("c2", c0)
    c, z = (lerp(c0[0], c1[0], ease(u)), lerp(c0[1], c1[1], ease(u))), lerp(z0, z1, ease(u))
    im = fondo(c, z).convert("RGBA"); s, P = cam_tx(c, z); d = ImageDraw.Draw(im)
    ts, ps, pe = SMOKE
    if t > ts:
        k = cl((t - ts) / .8); X, Y = path("SUPPORT", ts)
        if k < 1:
            q = (lerp(X, pe[0], k), lerp(Y, pe[1], k) - 60 * math.sin(k * math.pi))
            Q = P(*q); d.ellipse((Q[0] - 6 * S, Q[1] - 6 * S, Q[0] + 6 * S, Q[1] + 6 * S), fill=(230, 230, 230))
        else:
            im = humo(im, P, s, *pe, cl((t - ts - .8) / 1.2)); d = ImageDraw.Draw(im)
    for k, col in sorted([(k, TC) for k in T] + [(k, CTC) for k in C], key=lambda q: q[0] == foco):
        jugador(d, P, s, *path(k, t), col, k, foco, dead(k, t), t)
    for st, a_, v in SHOTS:
        if st - .05 <= t <= st + .35:
            disparo(d, P, path(a_, st), path(v, st), (t - st + .05) / .4)
    if sp.get("ping") and t < 3:
        X, Y = P(*SITES["B"]); g = (40 + 80 * ((t * 1.2) % 1)) * s
        d.ellipse((X - g, Y - g, X + g, Y + g), outline=(255, 255, 255), width=int(4 * S))
    tf, pf = FLASH
    if tf <= t < tf + .9:
        lay = Image.new("RGBA", im.size, (0, 0, 0, 0)); ld = ImageDraw.Draw(lay)
        X, Y = P(*pf); g = 150 * s * cl((t - tf) / .25)
        ld.ellipse((X - g, Y - g, X + g, Y + g), fill=(255, 255, 240, int(235 * (1 - cl((t - tf) / .9)))))
        im = Image.alpha_composite(im, lay.filter(ImageFilter.GaussianBlur(25 * S))); d = ImageDraw.Draw(im)
    return im, d


CL_CT = [(330, 115), (225, 260), (330, 200)]


def clutch(sp, u):
    a, b = sp.get("rt", (0, 1)); t = lerp(a, b, u); modo = sp.get("modo")
    c, z = (220, 180), lerp(1.75, 1.95, ease(u))
    im = fondo(c, z).convert("RGBA"); s, P = cam_tx(c, z); d = ImageDraw.Draw(im)
    bx, by = 140, 95; X, Y = P(bx, by)
    on = (t * 2) % 1 < .5; g = 9 * s
    d.rounded_rectangle((X - g * 1.6, Y - g, X + g * 1.6, Y + g), 4 * S, fill=(40, 40, 40), outline=(255, 255, 255), width=int(2 * S))
    if on: d.ellipse((X - g * .5, Y - g * .5, X + g * .5, Y + g * .5), fill=BOMB)
    rr = (30 + 40 * ((t * 2) % 1)) * s
    d.ellipse((X - rr, Y - rr, X + rr, Y + rr), outline=(*BOMB, 255), width=int(3 * S))
    me = {"sang": [(0, 230, 190), (3, 320, 135)], "col": [(0, 230, 190), (3, 215, 245)],
          "mel": [(0, 230, 190), (2, 150, 200)], "fle": [(0, 230, 190)]}.get(modo, [(0, 230, 190)])
    cts = [[(0, x + 60 * (i % 2), y - 20), (6, x, y)] for i, (x, y) in enumerate(CL_CT)]
    for q in cts:
        jugador(d, P, s, *path(q, t), CTC, "CT", "TÚ", None, t)
    mx, my = path(me, t); jugador(d, P, s, mx, my, TC, "TÚ", "TÚ", None, t)
    if modo == "mel":
        Q = P(mx, my); A = P(330, 135); ang = math.atan2(A[1] - Q[1], A[0] - Q[0])
        for da in (-.12, .12):
            d.line((*Q, Q[0] + 900 * math.cos(ang + da), Q[1] + 900 * math.sin(ang + da)), fill=(255, 166, 38), width=int(2 * S))
    if modo == "fle":
        for i, q in enumerate(cts):
            Q = P(*path(q, t)); g = (18 + 40 * ((t * 1.5 + i / 3) % 1)) * s
            d.ellipse((Q[0] - g, Q[1] - g, Q[0] + g, Q[1] + g), outline=(255, 255, 255), width=int(2 * S))
    if modo == "col" and t > 3:
        disparo(d, P, (mx, my), path(cts[1], 3), cl((t - 3) / .4))
    seg = max(0, sp.get("reloj", 20) - (t - a))
    txt = f"0:{int(math.ceil(seg)):02d}"
    w = d.textlength(txt, font=font(110 * S, "Black"))
    d.rounded_rectangle((W * S - w - 120 * S, 40 * S, W * S - 50 * S, 190 * S), 26 * S, fill=(30, 12, 12), outline=BOMB, width=int(5 * S))
    d.text((W * S - 85 * S - w / 2, 115 * S), txt, font=font(110 * S, "Black"), fill=BOMB if on else (255, 255, 255), anchor="mm")
    return im, d


def frame(sp, u):
    im, d = (clutch if sp["s"] == "clutch" else ronda)(sp, u)
    im.paste((8, 10, 16, 255), (0, 0), sombra()); d = ImageDraw.Draw(im)
    caja(d, sp.get("cap", ""), sp.get("rol"), sp.get("col", TC))
    d.text((W * S - 28 * S, H * S - 18 * S), sp.get("pie", ""), font=font(15 * S, "SemiBold"), fill=(140, 140, 150), anchor="rs")
    return im.convert("RGB").reduce(S)


def render(sp, n, dst):
    ff = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
                           "-i", "-", "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p", dst],
                          stdin=subprocess.PIPE)
    for i in range(n):
        ff.stdin.write(frame(sp, i / max(n - 1, 1)).tobytes())
    ff.stdin.close()
    if ff.wait(): raise SystemExit(f"ffmpeg falló: {dst}")
