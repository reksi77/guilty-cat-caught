#!/usr/bin/env python3
"""Caught Red-Handed: The Guilty Cat.

A stdlib-only cartoon renderer. Draws one 1024x1024 PNG: a dramatically
guilty orange tabby sitting on a kitchen counter beside a freshly
knocked-over red coffee mug, one paw raised in denial, coffee pawprints
trailing from the spill straight to the cat, saying "WHAT MUG?".

Everything is drawn programmatically with scanline-filled shapes on a
2x supersampled canvas, then box-downsampled for anti-aliasing.
Deterministic: same bytes on every run.
"""
import math
import os
import struct
import zlib

S = 2                      # supersampling factor
W = H = 1024               # final size
CW = W * S                 # canvas size

# ---- palette -------------------------------------------------------------
INK      = (58, 36, 28)    # warm dark-brown outline
WALL_TOP = (64, 145, 150)  # teal kitchen wall
WALL_BOT = (38, 105, 114)
COUNTER  = (214, 164, 110) # warm wood counter top
COUNTER_D = (178, 128, 78)
FUR      = (243, 149, 55)  # orange tabby
FUR_D    = (214, 112, 32)  # tabby stripes / shading
FUR_L    = (252, 183, 102)
CREAM    = (255, 240, 214) # muzzle / belly / paws
PINK     = (240, 130, 140)
MUG      = (214, 48, 49)   # red mug
MUG_D    = (168, 32, 38)
COFFEE   = (74, 42, 24)
COFFEE_L = (122, 76, 42)
WHITE    = (255, 252, 246)
EYE_W    = (255, 255, 255)
PUPIL    = (38, 26, 22)
SWEAT    = (150, 216, 240)
BLUSH    = (248, 160, 130)


class Canvas:
    def __init__(self):
        self.px = bytearray(CW * CW * 3)

    def span(self, y, x0, x1, col):
        if y < 0 or y >= CW:
            return
        x0 = max(0, x0); x1 = min(CW - 1, x1)
        if x1 < x0:
            return
        i = (y * CW + x0) * 3
        n = x1 - x0 + 1
        self.px[i:i + n * 3] = bytes(col) * n

    def rect(self, x, y, w, h, col):
        x0, y0 = int(x * S), int(y * S)
        x1, y1 = int((x + w) * S) - 1, int((y + h) * S) - 1
        for yy in range(y0, y1 + 1):
            self.span(yy, x0, x1, col)

    def ellipse(self, cx, cy, rx, ry, col, rot=0.0):
        """Filled ellipse, optionally rotated (radians)."""
        cx, cy, rx, ry = cx * S, cy * S, rx * S, ry * S
        if rot == 0.0:
            y0, y1 = int(cy - ry), int(cy + ry)
            for yy in range(y0, y1 + 1):
                t = (yy - cy) / ry
                if abs(t) > 1:
                    continue
                dx = rx * math.sqrt(1 - t * t)
                self.span(yy, int(cx - dx), int(cx + dx), col)
            return
        # rotated: scan bounding box, test implicit equation per row span
        c, s = math.cos(rot), math.sin(rot)
        ex = math.sqrt((rx * c) ** 2 + (ry * s) ** 2)
        ey = math.sqrt((rx * s) ** 2 + (ry * c) ** 2)
        for yy in range(int(cy - ey), int(cy + ey) + 1):
            # solve quadratic for x-range on this row
            dy = yy - cy
            # point (dx,dy); u = dx*c + dy*s ; v = -dx*s + dy*c
            # (u/rx)^2 + (v/ry)^2 = 1  -> A dx^2 + B dx + C = 0
            A = (c / rx) ** 2 + (s / ry) ** 2
            B = 2 * dy * (c * s / rx ** 2 - s * c / ry ** 2)
            C = (dy * s / rx) ** 2 + (dy * c / ry) ** 2 - 1
            disc = B * B - 4 * A * C
            if disc < 0:
                continue
            sq = math.sqrt(disc)
            x0 = cx + (-B - sq) / (2 * A)
            x1 = cx + (-B + sq) / (2 * A)
            self.span(yy, int(x0), int(x1), col)

    def polygon(self, pts, col):
        pts = [(x * S, y * S) for x, y in pts]
        ys = [p[1] for p in pts]
        for yy in range(int(min(ys)), int(max(ys)) + 1):
            xs = []
            n = len(pts)
            for i in range(n):
                x0, y0 = pts[i]
                x1, y1 = pts[(i + 1) % n]
                if (y0 <= yy < y1) or (y1 <= yy < y0):
                    xs.append(x0 + (yy - y0) * (x1 - x0) / (y1 - y0))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self.span(yy, int(xs[i]), int(xs[i + 1]), col)

    def stamp(self, cx, cy, r, col):
        self.ellipse(cx, cy, r, r, col)

    def line(self, x0, y0, x1, y1, wdt, col):
        dist = math.hypot(x1 - x0, y1 - y0)
        steps = max(2, int(dist / max(1.0, wdt * 0.35)))
        for i in range(steps + 1):
            t = i / steps
            self.stamp(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t, wdt / 2, col)

    def polyline(self, pts, wdt, col, close=False):
        seq = list(pts) + ([pts[0]] if close else [])
        for a, b in zip(seq, seq[1:]):
            self.line(a[0], a[1], b[0], b[1], wdt, col)

    def curve(self, pts, wdt, col):
        """Quadratic/cubic Bezier through control points (3 or 4)."""
        steps = 60
        prev = None
        for i in range(steps + 1):
            t = i / steps
            if len(pts) == 3:
                (ax, ay), (bx, by), (cx, cy) = pts
                x = (1-t)**2*ax + 2*(1-t)*t*bx + t*t*cx
                y = (1-t)**2*ay + 2*(1-t)*t*by + t*t*cy
            else:
                (ax, ay), (bx, by), (cx, cy), (dx, dy) = pts
                x = (1-t)**3*ax + 3*(1-t)**2*t*bx + 3*(1-t)*t*t*cx + t**3*dx
                y = (1-t)**3*ay + 3*(1-t)**2*t*by + 3*(1-t)*t*t*cy + t**3*dy
            if prev is not None:
                self.line(prev[0], prev[1], x, y, wdt, col)
            prev = (x, y)

    def blob(self, cx, cy, rx, ry, wobble, col, seed=0):
        pts = []
        for i in range(48):
            a = 2 * math.pi * i / 48
            r = 1 + wobble * math.sin(3 * a + seed) + wobble * 0.6 * math.sin(5 * a + seed * 2)
            pts.append((cx + rx * r * math.cos(a), cy + ry * r * math.sin(a)))
        self.polygon(pts, col)
        return pts


def outlined_ellipse(cv, cx, cy, rx, ry, fill, ow=7, rot=0.0):
    cv.ellipse(cx, cy, rx + ow / 2, ry + ow / 2, INK, rot)
    cv.ellipse(cx, cy, rx - ow / 2, ry - ow / 2, fill, rot)


def outlined_polygon(cv, pts, fill, ow=7):
    cv.polygon(pts, fill)
    cv.polyline(pts, ow, INK, close=True)


def rounded_rect(cv, x, y, w, h, r, col):
    cv.rect(x + r, y, w - 2 * r, h, col)
    cv.rect(x, y + r, w, h - 2 * r, col)
    for bx, by in [(x + r, y + r), (x + w - r, y + r),
                   (x + r, y + h - r), (x + w - r, y + h - r)]:
        cv.ellipse(bx, by, r, r, col)


# ---- tiny hand-drawn bitmap font (5x7) -----------------------------------
FONT = {
    'A': ["01110","10001","10001","11111","10001","10001","10001"],
    'B': ["11110","10001","10001","11110","10001","10001","11110"],
    'C': ["01110","10001","10000","10000","10000","10001","01110"],
    'D': ["11100","10010","10001","10001","10001","10010","11100"],
    'E': ["11111","10000","10000","11110","10000","10000","11111"],
    'F': ["11111","10000","10000","11110","10000","10000","10000"],
    'G': ["01110","10001","10000","10111","10001","10001","01111"],
    'H': ["10001","10001","10001","11111","10001","10001","10001"],
    'I': ["01110","00100","00100","00100","00100","00100","01110"],
    'K': ["10001","10010","10100","11000","10100","10010","10001"],
    'L': ["10000","10000","10000","10000","10000","10000","11111"],
    'M': ["10001","11011","10101","10101","10001","10001","10001"],
    'N': ["10001","11001","10101","10011","10001","10001","10001"],
    'O': ["01110","10001","10001","10001","10001","10001","01110"],
    'P': ["11110","10001","10001","11110","10000","10000","10000"],
    'R': ["11110","10001","10001","11110","10100","10010","10001"],
    'S': ["01111","10000","10000","01110","00001","00001","11110"],
    'T': ["11111","00100","00100","00100","00100","00100","00100"],
    'U': ["10001","10001","10001","10001","10001","10001","01110"],
    'V': ["10001","10001","10001","10001","10001","01010","00100"],
    'W': ["10001","10001","10001","10101","10101","10101","01010"],
    'Y': ["10001","10001","01010","00100","00100","00100","00100"],
    '?': ["01110","10001","00001","00010","00100","00000","00100"],
    '!': ["00100","00100","00100","00100","00100","00000","00100"],
    "'": ["00100","00100","01000","00000","00000","00000","00000"],
    '.': ["00000","00000","00000","00000","00000","00000","00100"],
    ' ': ["00000"] * 7,
}


def draw_text(cv, text, cx, cy, cell, col):
    """Chunky rounded letters centred at (cx, cy); cell = pixel size."""
    adv = cell * 6.2
    total = adv * len(text) - cell * 1.2
    x = cx - total / 2
    for ch in text:
        glyph = FONT[ch]
        for r, row in enumerate(glyph):
            for c, bit in enumerate(row):
                if bit == '1':
                    gx = x + c * cell + cell / 2
                    gy = cy - 3.5 * cell + r * cell + cell / 2
                    cv.ellipse(gx, gy, cell * 0.88, cell * 0.88, col)
        x += adv


def pawprint(cv, cx, cy, scale, rot, col):
    """Coffee pawprint: main pad + four toes, rotated."""
    c, s = math.cos(rot), math.sin(rot)
    def place(dx, dy, rx, ry):
        cv.ellipse(cx + dx * c - dy * s, cy + dx * s + dy * c,
                   rx * scale, ry * scale, col, rot)
    place(0, 6, 17, 13)
    for dx, dy in [(-20, -8), (-7, -15), (7, -15), (20, -8)]:
        place(dx, dy, 6.5, 8.5)


def draw():
    cv = Canvas()

    # ---------- background: teal wall, warm counter ----------
    for y in range(0, 712, 4):
        t = y / 712
        col = tuple(int(WALL_TOP[i] + (WALL_BOT[i] - WALL_TOP[i]) * t) for i in range(3))
        cv.rect(0, y, 1024, 4, col)
    # subtle wall tiles
    for x in range(0, 1025, 128):
        cv.line(x, 0, x, 700, 3, (52, 124, 130))
    for y in range(0, 701, 128):
        cv.line(0, y, 1024, y, 3, (52, 124, 130))
    # counter top + front face
    cv.rect(0, 700, 1024, 210, COUNTER)
    cv.rect(0, 910, 1024, 114, COUNTER_D)
    cv.line(0, 700, 1024, 700, 8, INK)
    cv.line(0, 910, 1024, 910, 8, INK)
    for x in range(60, 1024, 170):  # wood grain
        cv.curve([(x, 730), (x + 60, 742), (x + 130, 732)], 4, (196, 144, 90))
        cv.curve([(x, 880), (x + 60, 892), (x + 130, 882)], 4, (196, 144, 90))

    # crooked framed fish picture, knocked askew (story prop)
    cx, cy, a = 838, 190, math.radians(9)
    def rotp(x, y):
        return (cx + x * math.cos(a) - y * math.sin(a),
                cy + x * math.sin(a) + y * math.cos(a))
    frame = [rotp(-105, -78), rotp(105, -78), rotp(105, 78), rotp(-105, 78)]
    outlined_polygon(cv, frame, (250, 244, 224), 10)
    inner = [rotp(-88, -61), rotp(88, -61), rotp(88, 61), rotp(-88, 61)]
    cv.polygon(inner, (176, 224, 232))
    fx, fy = rotp(-8, 0)
    cv.ellipse(fx, fy, 52, 26, (240, 140, 70), a)                 # fish body
    tail = [rotp(38, 0), rotp(74, -26), rotp(74, 26)]
    cv.polygon(tail, (214, 112, 32))
    ex, ey = rotp(-34, -6)
    cv.ellipse(ex, ey, 6, 6, INK)

    # ---------- coffee spill (under everything on the counter) ----------
    cv.blob(712, 838, 300, 86, 0.10, COFFEE, seed=1.3)
    cv.blob(700, 830, 252, 66, 0.10, COFFEE_L, seed=2.1)
    cv.blob(688, 824, 205, 50, 0.10, COFFEE, seed=0.7)
    # glossy highlights on the pool
    cv.curve([(520, 806), (600, 790), (690, 800)], 9, (168, 116, 70))
    cv.curve([(760, 862), (830, 852), (895, 864)], 8, (168, 116, 70))
    # stray droplets
    for dx, dy, r in [(438, 872, 13), (486, 918, 9), (958, 800, 11),
                      (928, 892, 8), (560, 928, 10), (402, 812, 8)]:
        cv.ellipse(dx, dy, r, r * 0.62, COFFEE)

    # pawprint trail on the bare counter, leading away from the spill
    # (drawn again over the cat's shadow side below so it stays readable)
    pawprint(cv, 612, 902, 1.0, math.radians(115), COFFEE_L)
    pawprint(cv, 84, 796, 1.1, math.radians(-32), COFFEE)
    pawprint(cv, 116, 884, 1.05, math.radians(-18), COFFEE)

    # ---------- cat body (sitting upright, stiff with innocence) ----------
    outlined_ellipse(cv, 372, 672, 196, 218, FUR, 9)
    cv.ellipse(372, 716, 118, 150, CREAM)                     # belly
    # haunches
    outlined_ellipse(cv, 222, 812, 86, 74, FUR, 8)
    outlined_ellipse(cv, 522, 812, 86, 74, FUR, 8)
    # body stripes
    for sx, sy in [(232, 640), (224, 706), (512, 640), (520, 706)]:
        cv.curve([(sx, sy), (sx + (26 if sx < 372 else -26), sy + 16),
                  (sx, sy + 38)], 14, FUR_D)

    # tail curled round the front, tip trailing into the spill
    cv.curve([(540, 812), (640, 876), (706, 868), (736, 830)], 56, INK)
    cv.curve([(540, 812), (640, 876), (706, 868), (736, 830)], 42, FUR)
    for tx, ty in [(606, 858), (668, 866)]:
        cv.line(tx, ty - 19, tx + 5, ty + 19, 14, FUR_D)
    outlined_ellipse(cv, 738, 828, 25, 25, COFFEE, 6)  # soaked tail tip

    # planted front leg + coffee-stained paw (the smoking gun)
    outlined_ellipse(cv, 462, 762, 34, 92, FUR, 8)
    outlined_ellipse(cv, 470, 856, 46, 30, CREAM, 7)
    cv.ellipse(470, 862, 34, 20, COFFEE)                      # stained paw
    for tx in (446, 470, 494):
        cv.line(tx, 838, tx, 856, 6, INK)

    # other front leg, tucked primly
    outlined_ellipse(cv, 296, 762, 34, 92, FUR, 8)
    outlined_ellipse(cv, 290, 856, 46, 30, CREAM, 7)
    for tx in (266, 290, 314):
        cv.line(tx, 838, tx, 856, 6, INK)

    # ---------- head ----------
    # airplane ears, flattened sideways in guilt
    ear_l = [(258, 276), (150, 300), (72, 392), (128, 452), (256, 424)]
    ear_r = [(486, 276), (594, 300), (672, 392), (616, 452), (488, 424)]
    outlined_polygon(cv, ear_l, FUR, 9)
    outlined_polygon(cv, ear_r, FUR, 9)
    cv.polygon([(238, 316), (160, 334), (116, 392), (150, 426), (242, 402)], PINK)
    cv.polygon([(506, 316), (584, 334), (628, 392), (594, 426), (502, 402)], PINK)

    outlined_ellipse(cv, 372, 392, 218, 192, FUR, 10)
    # forehead stripes
    for sx in (316, 372, 428):
        cv.curve([(sx, 216), (sx, 252), (sx, 282)], 16, FUR_D)
    cv.curve([(196, 330), (226, 344), (248, 352)], 13, FUR_D)
    cv.curve([(548, 330), (518, 344), (496, 352)], 13, FUR_D)
    # cream muzzle
    cv.ellipse(372, 492, 128, 82, CREAM)
    # blush
    cv.ellipse(224, 472, 34, 18, BLUSH)
    cv.ellipse(520, 472, 34, 18, BLUSH)

    # huge eyes, pupils darted hard toward the mug (down-right)
    for ex in (288, 456):
        outlined_ellipse(cv, ex, 392, 64, 80, EYE_W, 8)
    for ex in (288, 456):
        px, py = ex + 30, 392 + 26
        cv.ellipse(px, py, 27, 34, PUPIL)
        cv.ellipse(px + 9, py - 12, 9, 11, WHITE)
        cv.ellipse(px - 8, py + 14, 5, 6, WHITE)
    # worried brows, inner ends lifted high (classic guilty face)
    cv.curve([(218, 318), (288, 262), (348, 272)], 16, INK)
    cv.curve([(526, 318), (456, 262), (396, 272)], 16, INK)

    # nose + wavy nervous mouth (the smile of a liar)
    outlined_polygon(cv, [(348, 468), (396, 468), (372, 496)], PINK, 6)
    cv.line(372, 496, 372, 510, 8, INK)
    wave = [(306 + i * 11, 522 + (9 if i % 2 else -9)) for i in range(13)]
    cv.polyline(wave, 9, INK)

    # drooping whiskers
    for (x0, y0, x1, y1, x2, y2) in [
            (262, 478, 168, 462, 84, 486), (264, 506, 176, 512, 96, 548),
            (482, 478, 576, 462, 660, 486), (480, 506, 568, 512, 648, 548)]:
        cv.curve([(x0, y0), (x1, y1), (x2, y2)], 6, (120, 84, 60))

    # sweat drops flying off
    for sx, sy, r, tilt in [(128, 252, 17, -0.5), (622, 240, 19, 0.5),
                            (54, 566, 13, -0.7), (700, 300, 14, 0.7)]:
        pts = []
        for i in range(28):
            a = 2 * math.pi * i / 28
            rr = r * (1 - 0.55 * math.cos(a)) if math.cos(a) > 0 else r
            lx, ly = rr * math.sin(a), -rr * math.cos(a) * 1.25
            pts.append((sx + lx * math.cos(tilt) - ly * math.sin(tilt),
                        sy + lx * math.sin(tilt) + ly * math.cos(tilt)))
        outlined_polygon(cv, pts, SWEAT, 5)
        cv.ellipse(sx - r * 0.3, sy + r * 0.25, r * 0.28, r * 0.4, WHITE)

    # ---------- raised paw of denial (palm out: "not me!") ----------
    cv.curve([(512, 640), (596, 600), (622, 520)], 64, INK)
    cv.curve([(512, 640), (596, 600), (622, 520)], 50, FUR)
    outlined_ellipse(cv, 632, 472, 58, 66, CREAM, 8)
    cv.ellipse(632, 492, 27, 22, PINK)                       # main pad
    for tx, ty in [(592, 440), (618, 424), (648, 424), (674, 442)]:
        cv.ellipse(tx, ty, 12, 15, PINK)                     # toe beans
    # little denial motion arcs, dark so they don't read as steam
    cv.curve([(712, 424), (738, 472), (712, 524)], 7, (30, 84, 92))
    cv.curve([(742, 402), (780, 472), (742, 546)], 7, (30, 84, 92))

    # ---------- the knocked-over mug ----------
    # handle first (behind body), arcing up
    cv.curve([(884, 668), (972, 640), (978, 724), (902, 762)], 34, INK)
    cv.curve([(884, 668), (972, 640), (978, 724), (902, 762)], 20, MUG)
    # body: tipped cylinder, mouth facing lower-left toward the spill
    body = [(700, 636), (884, 664), (884, 796), (700, 812)]
    outlined_polygon(cv, body, MUG, 9)
    cv.polygon([(700, 700), (884, 720), (884, 756), (700, 744)], WHITE)  # stripe
    # paw logo on the mug (irony)
    pawprint(cv, 800, 724, 0.85, math.radians(96), MUG_D)
    # mouth opening: dark coffee ellipse at the left end
    outlined_ellipse(cv, 700, 724, 34, 88, COFFEE, 9)
    cv.ellipse(694, 706, 16, 44, COFFEE_L)
    # last drips escaping the mouth
    cv.curve([(688, 800), (676, 836), (668, 858)], 13, COFFEE)
    cv.ellipse(666, 868, 11, 14, COFFEE)
    # steam: it was fresh! (rising off the mug itself)
    for sx, sy in [(764, 636), (830, 630)]:
        cv.curve([(sx, sy), (sx - 20, sy - 40), (sx + 18, sy - 78),
                  (sx - 4, sy - 114)], 11, (232, 246, 248))

    # ---------- speech bubble: the denial ----------
    # tail toward the cat's mouth, then a proper rounded bubble
    outlined_polygon(cv, [(292, 210), (368, 210), (352, 286)], WHITE, 8)
    rounded_rect(cv, 56, 44, 432, 176, 44, INK)
    rounded_rect(cv, 65, 53, 414, 158, 38, WHITE)
    draw_text(cv, "WHAT", 272, 90, 10.5, INK)
    draw_text(cv, "MUG?", 272, 170, 10.5, INK)

    return cv


def downsample(cv):
    """Box-downsample the supersampled canvas to 1024x1024 RGB bytes."""
    src = cv.px
    out = bytearray(W * H * 3)
    n = S * S
    for y in range(H):
        for x in range(W):
            r = g = b = 0
            base = ((y * S) * CW + x * S) * 3
            for dy in range(S):
                i = base + dy * CW * 3
                for dx in range(S):
                    j = i + dx * 3
                    r += src[j]; g += src[j + 1]; b += src[j + 2]
            o = (y * W + x) * 3
            out[o] = r // n; out[o + 1] = g // n; out[o + 2] = b // n
    return bytes(out)


def write_png(path, rgb):
    raw = bytearray()
    stride = W * 3
    for y in range(H):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]
    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)


def main():
    rgb = downsample(draw())
    try:
        os.makedirs("/output", exist_ok=True)
        write_png("/output/entry.png", rgb)
    except OSError:
        write_png("entry.png", rgb)


if __name__ == "__main__":
    main()
