#!/usr/bin/env python3
"""The Cat Clearly Did Not Knock Over That Mug.

Standard library only. Draws a 1024x1024 PNG programmatically (a tiny
supersampling rasterizer + PNG encoder) and writes it to entry.png in
the output directory (MAKEFUN_OUTPUT_DIR, default /output).

An orange tabby sits bolt upright beside a freshly tipped coffee mug,
halo askew, enormous innocent eyes, one coffee-stained paw, and a
trail of paw prints leading from the puddle straight to the suspect.
"""
import math
import os
import struct
import zlib

W = H = 1024
SS = 2  # supersample, downsampled on save for smooth edges

FONT = {
    "A": [".###.", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"],
    "B": ["####.", "#...#", "#...#", "####.", "#...#", "#...#", "####."],
    "C": [".####", "#....", "#....", "#....", "#....", "#....", ".####"],
    "D": ["###..", "#..#.", "#...#", "#...#", "#...#", "#..#.", "###.."],
    "E": ["#####", "#....", "#....", "####.", "#....", "#....", "#####"],
    "F": ["#####", "#....", "#....", "####.", "#....", "#....", "#...."],
    "G": [".####", "#....", "#....", "#.###", "#...#", "#...#", ".###."],
    "H": ["#...#", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"],
    "I": [".###.", "..#..", "..#..", "..#..", "..#..", "..#..", ".###."],
    "J": ["..###", "...#.", "...#.", "...#.", "...#.", "#..#.", ".##.."],
    "K": ["#...#", "#..#.", "#.#..", "##...", "#.#..", "#..#.", "#...#"],
    "Q": [".###.", "#...#", "#...#", "#...#", "#.#.#", "#..#.", ".##.#"],
    "V": ["#...#", "#...#", "#...#", "#...#", "#...#", ".#.#.", "..#.."],
    "X": ["#...#", ".#.#.", "..#..", "..#..", "..#..", ".#.#.", "#...#"],
    "1": ["..#..", ".##..", "..#..", "..#..", "..#..", "..#..", ".###."],
    "L": ["#....", "#....", "#....", "#....", "#....", "#....", "#####"],
    "M": ["#...#", "##.##", "#.#.#", "#.#.#", "#...#", "#...#", "#...#"],
    "N": ["#...#", "##..#", "#.#.#", "#..##", "#...#", "#...#", "#...#"],
    "O": [".###.", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."],
    "P": ["####.", "#...#", "#...#", "####.", "#....", "#....", "#...."],
    "R": ["####.", "#...#", "#...#", "####.", "#.#..", "#..#.", "#...#"],
    "S": [".####", "#....", "#....", ".###.", "....#", "....#", "####."],
    "T": ["#####", "..#..", "..#..", "..#..", "..#..", "..#..", "..#.."],
    "U": ["#...#", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."],
    "W": ["#...#", "#...#", "#...#", "#.#.#", "#.#.#", "##.##", "#...#"],
    "Y": ["#...#", "#...#", ".#.#.", "..#..", "..#..", "..#..", "..#.."],
    "Z": ["#####", "....#", "...#.", "..#..", ".#...", "#....", "#####"],
    "0": [".###.", "#..##", "#.#.#", "##..#", "#...#", "#...#", ".###."],
    "3": ["####.", "....#", "....#", ".###.", "....#", "....#", "####."],
    ".": [".....", ".....", ".....", ".....", ".....", ".##..", ".##.."],
    "!": ["..#..", "..#..", "..#..", "..#..", "..#..", ".....", "..#.."],
    "'": ["..#..", "..#..", ".#...", ".....", ".....", ".....", "....."],
    "-": [".....", ".....", ".....", "#####", ".....", ".....", "....."],
    " ": ["....."] * 7,
}


class Canvas:
    def __init__(self):
        self.w = self.h = W * SS
        self.px = bytearray(self.w * self.h * 3)

    def _rect_px(self, x0, y0, x1, y1, c):
        x0, x1 = max(0, int(x0)), min(self.w, int(x1))
        y0, y1 = max(0, int(y0)), min(self.h, int(y1))
        if x1 <= x0 or y1 <= y0:
            return
        row = bytes(c) * (x1 - x0)
        for y in range(y0, y1):
            i = (y * self.w + x0) * 3
            self.px[i:i + len(row)] = row

    def rect(self, x0, y0, x1, y1, c):
        self._rect_px(x0 * SS, y0 * SS, x1 * SS, y1 * SS, c)

    def gradient(self, y0, y1, c0, c1, x0=0, x1=W):
        steps = max(1, int(y1 - y0))
        for i in range(steps):
            t = i / steps
            c = tuple(int(c0[k] + (c1[k] - c0[k]) * t) for k in range(3))
            self.rect(x0, y0 + i, x1, y0 + i + 1, c)

    def ellipse(self, cx, cy, rx, ry, c):
        for yy in range(int((cy - ry) * SS), int((cy + ry) * SS) + 1):
            y = yy / SS
            t = (y - cy) / ry
            if abs(t) > 1:
                continue
            dx = rx * math.sqrt(1 - t * t)
            self._rect_px((cx - dx) * SS, yy, (cx + dx) * SS, yy + 1, c)

    def circle(self, cx, cy, r, c):
        self.ellipse(cx, cy, r, r, c)

    def blend_rect(self, x0, y0, x1, y1, c, a):
        for yy in range(max(0, int(y0 * SS)), min(self.h, int(y1 * SS))):
            base = yy * self.w * 3
            for xx in range(max(0, int(x0 * SS)), min(self.w, int(x1 * SS))):
                i = base + xx * 3
                for k in range(3):
                    self.px[i + k] = int(self.px[i + k] * (1 - a) + c[k] * a)

    def blend_ellipse(self, cx, cy, rx, ry, c, a):
        for yy in range(int((cy - ry) * SS), int((cy + ry) * SS) + 1):
            if not (0 <= yy < self.h):
                continue
            y = yy / SS
            t = (y - cy) / ry
            if abs(t) > 1:
                continue
            dx = rx * math.sqrt(1 - t * t)
            x_lo = max(0, int((cx - dx) * SS))
            x_hi = min(self.w, int((cx + dx) * SS))
            base = yy * self.w * 3
            for xx in range(x_lo, x_hi):
                i = base + xx * 3
                for k in range(3):
                    self.px[i + k] = int(self.px[i + k] * (1 - a) + c[k] * a)

    def rrect(self, x0, y0, x1, y1, r, c):
        self.rect(x0 + r, y0, x1 - r, y1, c)
        self.rect(x0, y0 + r, x1, y1 - r, c)
        for cx, cy in ((x0 + r, y0 + r), (x1 - r, y0 + r),
                       (x0 + r, y1 - r), (x1 - r, y1 - r)):
            self.ellipse(cx, cy, r, r, c)

    def poly(self, pts, c):
        ys = [p[1] for p in pts]
        for yy in range(int(min(ys) * SS), int(max(ys) * SS) + 1):
            y = yy / SS
            xs = []
            n = len(pts)
            for i in range(n):
                x1, y1 = pts[i]
                x2, y2 = pts[(i + 1) % n]
                if (y1 <= y < y2) or (y2 <= y < y1):
                    xs.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self._rect_px(xs[i] * SS, yy, xs[i + 1] * SS, yy + 1, c)

    def line(self, x0, y0, x1, y1, w, c):
        dist = math.hypot(x1 - x0, y1 - y0)
        steps = max(2, int(dist * 2))
        for i in range(steps + 1):
            t = i / steps
            self.ellipse(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t, w / 2, w / 2, c)

    def curve(self, p0, p1, p2, w, c):
        steps = 90
        prev = None
        for i in range(steps + 1):
            t = i / steps
            x = (1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t * t * p2[0]
            y = (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t * t * p2[1]
            if prev:
                self.line(prev[0], prev[1], x, y, w, c)
            prev = (x, y)

    def ring(self, cx, cy, r, w, c, a0=0, a1=360):
        steps = max(24, int(abs(a1 - a0) * 2))
        for i in range(steps + 1):
            a = math.radians(a0 + (a1 - a0) * i / steps)
            self.ellipse(cx + r * math.cos(a), cy + r * math.sin(a), w / 2, w / 2, c)

    def ellipse_ring(self, cx, cy, rx, ry, w, c, a0=0, a1=360):
        steps = max(24, int(abs(a1 - a0) * 2))
        for i in range(steps + 1):
            a = math.radians(a0 + (a1 - a0) * i / steps)
            self.ellipse(cx + rx * math.cos(a), cy + ry * math.sin(a), w / 2, w / 2, c)

    def sparkle(self, cx, cy, r, c):
        self.poly([(cx, cy - r), (cx + r * 0.22, cy - r * 0.22), (cx + r, cy),
                   (cx + r * 0.22, cy + r * 0.22), (cx, cy + r),
                   (cx - r * 0.22, cy + r * 0.22), (cx - r, cy),
                   (cx - r * 0.22, cy - r * 0.22)], c)

    def text(self, cx, cy, s, size, c):
        s = s.upper()
        width = len(s) * 6 * size - size
        x = cx - width / 2
        y = cy - 7 * size / 2
        for ch in s:
            glyph = FONT.get(ch, FONT[" "])
            for row_i, row in enumerate(glyph):
                for col_i, bit in enumerate(row):
                    if bit == "#":
                        self.rrect(x + col_i * size, y + row_i * size,
                                   x + (col_i + 1) * size, y + (row_i + 1) * size,
                                   size * 0.32, c)
            x += 6 * size

    def text_width(self, s, size):
        return len(s) * 6 * size - size

    def save(self, path):
        # box-downsample SS x SS, then encode a PNG with stdlib only
        out = bytearray(W * H * 3)
        sw = self.w
        for y in range(H):
            for x in range(W):
                r = g = b = 0
                for dy in range(SS):
                    base = ((y * SS + dy) * sw + x * SS) * 3
                    for dx in range(SS):
                        i = base + dx * 3
                        r += self.px[i]; g += self.px[i + 1]; b += self.px[i + 2]
                n = SS * SS
                o = (y * W + x) * 3
                out[o] = r // n; out[o + 1] = g // n; out[o + 2] = b // n
        raw = bytearray()
        stride = W * 3
        for y in range(H):
            raw.append(0)
            raw += out[y * stride:(y + 1) * stride]

        def chunk(tag, data):
            body = tag + data
            return (struct.pack(">I", len(data)) + body +
                    struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF))

        png = (b"\x89PNG\r\n\x1a\n" +
               chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)) +
               chunk(b"IDAT", zlib.compress(bytes(raw), 6)) +
               chunk(b"IEND", b""))
        with open(path, "wb") as f:
            f.write(png)


def output_path(name):
    out = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out, exist_ok=True)
    return os.path.join(out, name)


# ------------------------------------------------------------------ scene
INK = (52, 40, 44)
CREAM = (255, 243, 222)
ORANGE = (240, 154, 74)
ORANGE_D = (205, 110, 44)
WHITE = (255, 252, 246)
COFFEE = (96, 54, 30)
COFFEE_L = (140, 86, 48)
RED = (216, 72, 72)


def paw_print(c, x, y, s, col):
    c.ellipse(x, y, 15 * s, 12 * s, col)
    for dx, dy in ((-16, -13), (-6, -19), (6, -19), (16, -13)):
        c.ellipse(x + dx * s, y + dy * s, 6 * s, 8 * s, col)


def draw():
    c = Canvas()
    # kitchen wall
    c.gradient(0, 640, (255, 238, 210), (250, 214, 172))
    # window, left, morning sun
    c.rrect(56, 64, 348, 404, 18, (150, 104, 72))
    c.rrect(74, 82, 330, 386, 12, (178, 226, 246))
    c.circle(150, 160, 42, (255, 214, 92))
    c.ellipse(258, 150, 62, 24, WHITE)
    c.ellipse(288, 132, 42, 22, WHITE)
    c.ellipse(140, 300, 80, 26, (150, 205, 140))
    c.ellipse(282, 322, 72, 24, (126, 192, 126))
    c.rect(196, 82, 208, 386, (150, 104, 72))
    c.rect(74, 226, 330, 238, (150, 104, 72))
    # curtains
    c.poly([(56, 64), (128, 64), (104, 300), (56, 340)], RED)
    c.poly([(348, 64), (276, 64), (300, 300), (348, 340)], RED)
    # shelf with mugs, right (one conspicuously missing its partner)
    c.rect(668, 486, 972, 504, (150, 104, 72))
    for i, col in enumerate([(90, 160, 220), (120, 200, 140), (255, 196, 84)]):
        mx = 716 + i * 96
        c.rrect(mx - 30, 432, mx + 30, 486, 8, col)
        c.ellipse_ring(mx + 40, 458, 14, 17, 8, col, -80, 80)
    # crooked picture frame
    c.poly([(700, 92), (880, 70), (896, 196), (716, 218)], (150, 104, 72))
    c.poly([(716, 106), (868, 86), (880, 184), (728, 204)], (255, 250, 238))
    c.circle(800, 138, 30, ORANGE)          # portrait of the suspect
    c.poly([(778, 118), (786, 92), (800, 112)], ORANGE)
    c.poly([(822, 118), (814, 92), (800, 112)], ORANGE)
    c.circle(790, 134, 4, INK)
    c.circle(812, 134, 4, INK)
    # clock: just after the incident
    c.circle(520, 150, 62, WHITE)
    c.ring(520, 150, 62, 10, INK)
    c.line(520, 150, 520, 108, 9, INK)
    c.line(520, 150, 554, 166, 9, INK)
    c.circle(520, 150, 8, RED)

    # table
    c.gradient(620, 1024, (196, 138, 92), (160, 104, 64))
    c.rect(0, 620, 1024, 636, (222, 170, 118))
    for y in (712, 812, 912):
        c.rect(0, y, 1024, y + 5, (140, 92, 56))
    for (gx, gy, gl) in [(120, 760, 180), (640, 860, 220), (240, 950, 260), (760, 690, 150)]:
        c.line(gx, gy, gx + gl, gy, 5, (150, 100, 62))
    # placemat under the cat
    c.ellipse(400, 884, 300, 92, (244, 226, 196))
    c.ellipse_ring(400, 884, 300, 92, 7, (216, 72, 72))

    # ---- coffee puddle spreading from the mug (drawn before cat/mug)
    c.ellipse(742, 884, 268, 86, COFFEE)
    c.ellipse(640, 846, 150, 52, COFFEE)
    c.ellipse(852, 828, 120, 42, COFFEE)
    c.ellipse(742, 872, 210, 60, COFFEE_L)
    c.ellipse(680, 856, 90, 26, (176, 118, 72))
    for (dx, dy, dr) in [(508, 916, 16), (962, 920, 20), (900, 778, 12),
                         (580, 782, 11), (1002, 846, 13), (470, 850, 9)]:
        c.ellipse(dx, dy, dr, dr * 0.55, COFFEE)
    # steam curls rising off the spill
    for sx in (660, 760, 856):
        c.curve((sx, 800), (sx - 26, 740), (sx + 6, 686), 9, (255, 255, 255))
        c.curve((sx + 6, 686), (sx + 30, 646), (sx, 612), 9, (255, 255, 255))

    # paw-print trail: from the puddle, straight to the suspect
    for (px, py, ps) in [(618, 948, 1.0), (556, 918, 0.95), (508, 952, 0.9)]:
        paw_print(c, px, py, ps, COFFEE)

    # ---- the cat: sitting bolt upright, halo slightly askew
    hx, hy = 392, 420
    # tail curled round, tip dipped in coffee
    c.curve((540, 830), (640, 880), (612, 786), 46, ORANGE_D)
    c.curve((540, 830), (640, 880), (612, 786), 36, ORANGE)
    c.circle(612, 782, 24, COFFEE)
    # body
    c.ellipse(400, 712, 196, 212, INK)
    c.ellipse(400, 704, 186, 202, ORANGE)
    c.ellipse(400, 756, 116, 142, CREAM)
    for i in range(3):  # side stripes
        c.curve((238, 640 + i * 56), (286, 660 + i * 56), (252, 690 + i * 56), 15, ORANGE_D)
        c.curve((562, 640 + i * 56), (514, 660 + i * 56), (548, 690 + i * 56), 15, ORANGE_D)
    # haunches + front legs, paws placed neatly together
    c.ellipse(262, 856, 86, 58, ORANGE)
    c.ellipse(538, 856, 86, 58, ORANGE)
    c.line(356, 760, 352, 884, 58, ORANGE)
    c.line(444, 760, 448, 884, 58, ORANGE)
    c.ellipse(352, 892, 44, 28, CREAM)
    c.ellipse(448, 892, 44, 28, CREAM)
    for px in (336, 352, 368, 432, 448, 464):
        c.line(px, 878, px, 896, 5, ORANGE_D)
    # ...except the right paw is coffee-stained
    c.ellipse(462, 896, 30, 20, COFFEE)
    c.circle(448, 884, 9, COFFEE)
    # ears
    for sgn in (-1, 1):
        exx = hx + sgn * 118
        c.poly([(exx - 62, hy - 96), (exx + sgn * 6, hy - 228), (exx + 66, hy - 82)], INK)
        c.poly([(exx - 52, hy - 100), (exx + sgn * 4, hy - 208), (exx + 56, hy - 90)], ORANGE)
        c.poly([(exx - 26, hy - 108), (exx + sgn * 2, hy - 172), (exx + 30, hy - 100)],
               (255, 186, 176))
    # head
    c.ellipse(hx, hy, 176, 154, INK)
    c.ellipse(hx, hy, 166, 144, ORANGE)
    for i, off in enumerate((-56, 0, 56)):  # forehead stripes
        c.line(hx + off, hy - 138, hx + off * 0.8, hy - 92, 15, ORANGE_D)
    c.ellipse(hx, hy + 78, 108, 72, CREAM)
    c.ellipse(hx - 112, hy + 52, 36, 23, (255, 178, 160))
    c.ellipse(hx + 112, hy + 52, 36, 23, (255, 178, 160))
    # the innocent face: enormous eyes, raised brows, tiny flat mouth
    for sgn in (-1, 1):
        exx = hx + sgn * 66
        c.ellipse(exx, hy - 18, 40, 48, WHITE)
        c.ellipse(exx, hy - 12, 24, 32, INK)
        c.circle(exx - 8, hy - 28, 9, WHITE)
        c.circle(exx + 9, hy + 2, 5, WHITE)
        c.curve((exx - 38, hy - 82), (exx, hy - 104), (exx + 38, hy - 84), 10, ORANGE_D)
    c.poly([(hx - 15, hy + 44), (hx + 15, hy + 44), (hx, hy + 62)], (232, 110, 130))
    c.line(hx - 26, hy + 84, hx + 26, hy + 84, 8, INK)   # mouth: a flat line
    for sgn in (-1, 1):                                   # whiskers
        for i, dy in enumerate((-8, 12, 32)):
            c.line(hx + sgn * 84, hy + 56 + dy,
                   hx + sgn * 196, hy + 40 + dy + i * 8, 5, (255, 255, 255))
    # halo, tilted — it slipped during the incident
    c.ellipse_ring(hx + 18, hy - 212, 86, 26, 15, (255, 196, 64))
    c.ellipse_ring(hx + 18, hy - 212, 86, 26, 6, (255, 232, 150))

    # speech bubble
    c.poly([(548, 300), (620, 356), (560, 372)], WHITE)
    c.rrect(540, 196, 966, 330, 44, INK)
    c.rrect(550, 206, 956, 320, 38, WHITE)
    c.text(753, 252, "I WAS ASLEEP.", 5.1, INK)
    c.text(753, 300, "THE MUG JUMPED.", 3.9, (150, 110, 90))

    # ---- the mug, on its side, still dripping
    mx, my = 792, 756
    # handle (behind body, pointing up-right)
    c.ellipse_ring(mx + 108, my - 34, 52, 62, 26, RED, -110, 130)
    # body: a tipped trapezoid, mouth facing left toward the puddle
    c.poly([(mx - 128, my - 84), (mx + 96, my - 108), (mx + 96, my + 66),
            (mx - 128, my + 84)], INK)
    c.poly([(mx - 118, my - 76), (mx + 88, my - 100), (mx + 88, my + 58),
            (mx - 118, my + 76)], RED)
    c.poly([(mx - 118, my - 76), (mx + 88, my - 100), (mx + 88, my - 58),
            (mx - 118, my - 34)], (240, 110, 110))
    c.ellipse(mx + 88, my - 21, 22, 79, (190, 52, 52))    # base
    # open mouth with coffee still inside
    c.ellipse(mx - 122, my, 34, 84, INK)
    c.ellipse(mx - 124, my, 27, 76, (255, 244, 230))
    c.ellipse(mx - 126, my + 26, 20, 46, COFFEE)
    c.ellipse(mx - 128, my - 34, 12, 26, (255, 255, 255))
    # drip from the lip + a heart that used to say something
    c.line(mx - 140, my + 62, mx - 146, my + 108, 12, COFFEE)
    c.circle(mx - 146, my + 118, 11, COFFEE)
    c.circle(mx - 24, my - 18, 24, WHITE)
    c.circle(mx + 22, my - 18, 24, WHITE)
    c.poly([(mx - 44, my - 6), (mx + 42, my - 6), (mx - 1, my + 52)], WHITE)
    return c


def main():
    draw().save(output_path("entry.png"))


if __name__ == "__main__":
    main()
