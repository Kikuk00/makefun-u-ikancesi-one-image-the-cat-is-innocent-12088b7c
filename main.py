#!/usr/bin/env python3
"""One Image: The Cat Is Innocent.

A prim orange cat raises one paw in a solemn oath beside a birthday cake.
The raised paw is coated in pink frosting, and the cake carries a matching
paw-shaped scoop.  Pure standard library: the scene is rasterised with
span-based shape primitives at 2x and box-downsampled, then written as a
PNG with zlib/struct.
"""

import math
import os
import struct
import zlib

SIZE = 1024
SS = 2  # supersampling factor for smooth edges

# Palette ---------------------------------------------------------------
WALL = (20, 94, 100)
WALL_LIGHT = (34, 116, 118)
FLOOR = (96, 58, 66)
RUG = (240, 222, 192)
RUG_LINE = (205, 120, 92)
SHADOW = (216, 194, 162)

CAT = (243, 146, 54)
CAT_DARK = (205, 102, 34)
CAT_CREAM = (255, 238, 214)
PINK_EAR = (250, 168, 168)
NOSE = (226, 92, 110)
INK = (46, 34, 40)
WHITE = (255, 252, 246)
GOLD = (252, 196, 64)

CAKE_DEEP = (214, 62, 108)
CAKE_LIGHT = (246, 142, 172)
FROSTING = (255, 244, 230)
SPONGE = (252, 216, 142)
SPONGE_EDGE = (176, 96, 78)
CHERRY = (196, 30, 58)
PLATE = (238, 240, 242)
PLATE_EDGE = (168, 182, 190)


class Canvas:
    """RGB raster with span fills (fast slice assignment per scanline)."""

    def __init__(self, size, scale):
        self.scale = scale
        self.w = size * scale
        self.h = size * scale
        self.px = bytearray(self.w * self.h * 3)

    def _span(self, y, x0, x1, color):
        if y < 0 or y >= self.h:
            return
        x0 = max(0, x0)
        x1 = min(self.w - 1, x1)
        if x1 < x0:
            return
        i = (y * self.w + x0) * 3
        self.px[i:i + (x1 - x0 + 1) * 3] = bytes(color) * (x1 - x0 + 1)

    def rect(self, x, y, w, h, color):
        s = self.scale
        x0, x1 = int(x * s), int((x + w) * s) - 1
        for yy in range(int(y * s), int((y + h) * s)):
            self._span(yy, x0, x1, color)

    def ellipse(self, cx, cy, rx, ry, color):
        s = self.scale
        cy_s, ry_s = cy * s, ry * s
        for yy in range(int(cy_s - ry_s), int(cy_s + ry_s) + 1):
            t = (yy + 0.5 - cy_s) / ry_s
            if abs(t) >= 1.0:
                continue
            dx = rx * s * math.sqrt(1.0 - t * t)
            self._span(yy, int(cx * s - dx), int(cx * s + dx), color)

    def circle(self, cx, cy, r, color):
        self.ellipse(cx, cy, r, r, color)

    def polygon(self, points, color):
        s = self.scale
        pts = [(x * s, y * s) for x, y in points]
        ys = [p[1] for p in pts]
        for yy in range(int(min(ys)), int(max(ys)) + 1):
            yc = yy + 0.5
            nodes = []
            for i in range(len(pts)):
                x0, y0 = pts[i]
                x1, y1 = pts[(i + 1) % len(pts)]
                if (y0 <= yc < y1) or (y1 <= yc < y0):
                    nodes.append(x0 + (yc - y0) * (x1 - x0) / (y1 - y0))
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                self._span(yy, int(nodes[i]), int(nodes[i + 1]), color)

    def rounded_rect(self, x, y, w, h, r, color):
        self.rect(x + r, y, w - 2 * r, h, color)
        self.rect(x, y + r, w, h - 2 * r, color)
        for cx, cy in ((x + r, y + r), (x + w - r, y + r),
                       (x + r, y + h - r), (x + w - r, y + h - r)):
            self.circle(cx, cy, r, color)

    def thick_line(self, x0, y0, x1, y1, width, color):
        dist = math.hypot(x1 - x0, y1 - y0)
        steps = max(2, int(dist / max(2.0, width * 0.25)))
        for i in range(steps + 1):
            t = i / steps
            self.circle(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t,
                        width / 2.0, color)

    def polyline(self, points, width, color):
        for i in range(len(points) - 1):
            self.thick_line(points[i][0], points[i][1],
                            points[i + 1][0], points[i + 1][1], width, color)

    def arc(self, cx, cy, rx, ry, a0, a1, width, color):
        steps = 48
        pts = []
        for i in range(steps + 1):
            a = math.radians(a0 + (a1 - a0) * i / steps)
            pts.append((cx + rx * math.cos(a), cy + ry * math.sin(a)))
        self.polyline(pts, width, color)

    def rotated_ellipse_outline(self, cx, cy, rx, ry, deg, width, color):
        a = math.radians(deg)
        ca, sa = math.cos(a), math.sin(a)
        pts = []
        for i in range(65):
            t = 2.0 * math.pi * i / 64
            ex, ey = rx * math.cos(t), ry * math.sin(t)
            pts.append((cx + ex * ca - ey * sa, cy + ex * sa + ey * ca))
        self.polyline(pts, width, color)

    def downsample(self):
        """Box-average SSxSS blocks into a SIZE x SIZE RGB bytearray."""
        s, w = self.scale, self.w
        out = bytearray(SIZE * SIZE * 3)
        src = self.px
        area = s * s
        for y in range(SIZE):
            for x in range(SIZE):
                r = g = b = 0
                base = ((y * s) * w + x * s) * 3
                for dy in range(s):
                    i = base + dy * w * 3
                    for dx in range(s):
                        j = i + dx * 3
                        r += src[j]
                        g += src[j + 1]
                        b += src[j + 2]
                o = (y * SIZE + x) * 3
                out[o] = r // area
                out[o + 1] = g // area
                out[o + 2] = b // area
        return out


def pawprint(cv, cx, cy, scale, color):
    """A paw-shaped mark: one pad plus four toes."""
    cv.ellipse(cx, cy + 18 * scale, 52 * scale, 40 * scale, color)
    for dx, dy in ((-52, -28), (-19, -44), (16, -44), (50, -26)):
        cv.ellipse(cx + dx * scale, cy + dy * scale,
                   17 * scale, 23 * scale, color)


def draw_cake(cv):
    # Stand
    cv.ellipse(285, 838, 120, 20, PLATE_EDGE)
    cv.polygon([(262, 782), (308, 782), (330, 832), (240, 832)], PLATE)
    cv.ellipse(285, 782, 238, 40, PLATE)
    cv.ellipse(285, 774, 238, 40, WHITE)

    # Bottom layer with a cream band
    cv.rounded_rect(85, 592, 400, 182, 30, CAKE_DEEP)
    cv.rect(85, 668, 400, 26, FROSTING)
    # Top layer
    cv.rounded_rect(125, 458, 320, 148, 26, CAKE_LIGHT)
    # Frosting cap and drips down the front
    cv.ellipse(285, 462, 168, 44, FROSTING)
    for x, length in ((150, 34), (205, 52), (262, 30), (318, 46), (392, 30),
                      (432, 40)):
        cv.thick_line(x, 478, x, 478 + length, 34, FROSTING)
    # Sprinkles on the bottom layer
    sprinkle_cols = [(255, 214, 90), (110, 220, 200), (255, 255, 255),
                     (140, 180, 255)]
    spots = [(140, 628), (205, 716), (275, 632), (350, 722), (420, 636),
             (170, 740), (320, 744), (440, 716)]
    for i, (x, y) in enumerate(spots):
        cv.thick_line(x - 11, y + 6, x + 11, y - 6, 9,
                      sprinkle_cols[i % len(sprinkle_cols)])

    # The incriminating scoop: a paw-shaped bite out of the top layer,
    # sponge showing where the frosting was taken.
    pawprint(cv, 378, 548, 1.0, SPONGE_EDGE)
    pawprint(cv, 378, 542, 0.94, SPONGE)

    # Cherries along the top (none where the paw went in)
    for x in (152, 238, 334):
        cv.circle(x, 448, 21, CHERRY)
        cv.circle(x - 7, 440, 6, (255, 170, 180))

    # Candles with flames
    for i, x in enumerate((190, 285, 380)):
        cv.rounded_rect(x - 13, 362, 26, 92, 8, WHITE)
        for k in range(3):
            yy = 380 + k * 26
            cv.thick_line(x - 12, yy + 8, x + 12, yy - 8, 9,
                          (70, 170, 220) if i % 2 == 0 else CAKE_DEEP)
        cv.ellipse(x, 332, 15, 26, (255, 170, 40))
        cv.ellipse(x, 340, 8, 15, (255, 224, 110))


def draw_cat(cv):
    # Halo of innocence, tilted just a little
    cv.rotated_ellipse_outline(765, 92, 112, 27, -8, 17, GOLD)

    # Haunches and body
    cv.ellipse(630, 748, 96, 132, CAT)
    cv.ellipse(900, 748, 96, 132, CAT)
    cv.ellipse(765, 668, 188, 218, CAT)
    cv.ellipse(758, 712, 104, 152, CAT_CREAM)
    # Body stripes on the flanks
    for x, y in ((612, 640), (604, 700), (918, 640), (926, 700)):
        cv.thick_line(x - 26, y, x + 26, y + 12, 17, CAT_DARK)

    # Tail curled primly around the front of the body, striped tip
    tail = [(918, 792), (892, 862), (770, 900), (648, 888), (592, 848)]
    cv.polyline(tail, 64, CAT_DARK)
    cv.polyline(tail, 50, CAT)
    cv.thick_line(676, 894, 664, 862, 19, CAT_DARK)
    cv.thick_line(616, 876, 612, 844, 19, CAT_DARK)

    # Front leg planted neatly on the belly, paw down
    cv.thick_line(802, 716, 802, 838, 72, CAT_DARK)
    cv.thick_line(802, 716, 802, 838, 58, CAT)
    cv.ellipse(802, 856, 47, 30, CAT_CREAM)
    for dx in (-18, 0, 18):
        cv.thick_line(802 + dx, 842, 802 + dx, 862, 6, CAT_DARK)

    # Ears
    cv.polygon([(632, 278), (602, 108), (736, 196)], CAT)
    cv.polygon([(898, 278), (928, 108), (794, 196)], CAT)
    cv.polygon([(640, 240), (626, 152), (700, 202)], PINK_EAR)
    cv.polygon([(890, 240), (904, 152), (830, 202)], PINK_EAR)

    # Head
    cv.ellipse(765, 352, 188, 168, CAT)
    # Forehead stripes
    for dx in (-46, 0, 46):
        cv.thick_line(765 + dx, 202, 765 + dx, 248, 17, CAT_DARK)
    # Cheek stripes
    cv.thick_line(592, 392, 640, 402, 15, CAT_DARK)
    cv.thick_line(938, 392, 890, 402, 15, CAT_DARK)

    # Muzzle, nose, small prim mouth
    cv.ellipse(765, 432, 108, 72, CAT_CREAM)
    cv.polygon([(743, 404), (787, 404), (765, 428)], NOSE)
    cv.arc(746, 428, 20, 16, 15, 165, 7, INK)
    cv.arc(784, 428, 20, 16, 15, 165, 7, INK)

    # Wide innocent eyes, pupils slid away from the cake
    for cx in (692, 838):
        cv.ellipse(cx, 342, 44, 52, WHITE)
        cv.ellipse(cx + 19, 324, 21, 27, INK)
        cv.circle(cx + 26, 314, 7, WHITE)
    # Raised brows
    cv.arc(692, 282, 46, 30, 200, 330, 10, CAT_DARK)
    cv.arc(838, 282, 46, 30, 210, 340, 10, CAT_DARK)

    # Blush
    cv.ellipse(622, 428, 30, 17, (250, 170, 150))
    cv.ellipse(908, 428, 30, 17, (250, 170, 150))

    # Whiskers (left pair kept short: the raised paw is in the way)
    for (x0, y0, x1, y1) in ((672, 416, 618, 400), (672, 444, 622, 450),
                             (858, 420, 964, 398), (858, 444, 960, 452)):
        cv.thick_line(x0, y0, x1, y1, 7, (255, 246, 226))

    # Raised oath paw held clear of the cheek, coated in pink frosting.
    # Drawn last so the whole paw reads against the teal wall.
    cv.thick_line(652, 612, 566, 498, 68, CAT)
    cv.thick_line(584, 540, 566, 498, 68, CAKE_LIGHT)
    cv.ellipse(550, 436, 64, 72, CAKE_LIGHT)
    for dx, dy in ((-42, -46), (-15, -62), (15, -62), (42, -44)):
        cv.ellipse(550 + dx, 436 + dy, 20, 27, CAKE_LIGHT)
    # Toe beans showing through the frosting
    cv.ellipse(550, 452, 32, 26, CAKE_DEEP)
    for dx, dy in ((-42, -46), (-15, -62), (15, -62), (42, -44)):
        cv.ellipse(550 + dx, 436 + dy, 11, 14, CAKE_DEEP)
    # Frosting drips running down the leg
    cv.thick_line(516, 478, 510, 540, 20, CAKE_LIGHT)
    cv.circle(510, 550, 13, CAKE_LIGHT)
    cv.thick_line(580, 496, 590, 548, 16, CAKE_LIGHT)
    cv.circle(592, 556, 11, CAKE_LIGHT)


def render():
    cv = Canvas(SIZE, SS)
    # Room: teal wall, plum floor, cream rug
    cv.rect(0, 0, SIZE, SIZE, WALL)
    cv.ellipse(512, 430, 560, 430, WALL_LIGHT)
    cv.rect(0, 762, SIZE, SIZE - 762, FLOOR)
    cv.rect(0, 752, SIZE, 12, (14, 70, 76))
    # Sparse party confetti on the wall
    confetti = [(90, 120, GOLD), (180, 210, CAKE_LIGHT), (70, 320, (110, 220, 200)),
                (950, 180, CAKE_LIGHT), (965, 330, GOLD), (520, 110, (110, 220, 200)),
                (120, 470, GOLD), (955, 500, (110, 220, 200))]
    for x, y, col in confetti:
        cv.thick_line(x - 12, y + 8, x + 12, y - 8, 10, col)
    cv.ellipse(512, 884, 478, 118, RUG)
    cv.arc(512, 884, 430, 92, 0, 360, 8, RUG_LINE)
    # Soft shadows on the rug
    cv.ellipse(285, 862, 196, 28, SHADOW)
    cv.ellipse(765, 892, 250, 40, SHADOW)

    draw_cake(cv)
    draw_cat(cv)
    return cv.downsample()


def write_png(path, rgb):
    raw = bytearray()
    stride = SIZE * 3
    for y in range(SIZE):
        raw.append(0)  # filter: none
        raw += rgb[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        body = tag + data
        return (struct.pack(">I", len(data)) + body +
                struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF))

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", SIZE, SIZE, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)


def main():
    rgb = render()
    out = os.environ.get("ENTRY_OUT", "/output/entry.png")
    try:
        os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
        write_png(out, rgb)
    except OSError:
        write_png(os.path.join(os.getcwd(), "entry.png"), rgb)


if __name__ == "__main__":
    main()
