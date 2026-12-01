#!/usr/bin/env python3
"""Tiny Robot Coffee Buddy Art Jam — make.fun entry.

Draws one square picture (1024x1024 PNG, <= 1 MiB) of the cutest tiny
robot buddy holding a cup of coffee, and writes it to /output/entry.png.

The picture is drawn procedurally with the Python standard library only
(no third-party packages, no network, no randomness): a warm cream scene,
a mint-teal robot with a big happy face, and a steaming cup of coffee held
up at its chest. Flat, clean, cozy indie-game icon style — readable at a
glance, even at small size.

Run:  python3 main.py [output-path]     (default: /output/entry.png)
"""
import math
import os
import struct
import sys
import zlib

SIZE = 1024

# --- palette (warm, cozy) -----------------------------------------------
CREAM_TOP = (255, 237, 203)
CREAM_BOTTOM = (255, 220, 166)
GLOW = (255, 248, 230)
SUN = (255, 233, 168)
TEAL_DARK = (46, 107, 93)
TEAL = (63, 140, 122)
MINT = (143, 216, 200)
MINT_DARK = (111, 199, 180)
SCREEN = (23, 63, 56)
BELLY = (223, 245, 238)
WHITE = (255, 253, 246)
AMBER = (245, 168, 61)
TERRA = (224, 120, 64)
COFFEE = (107, 66, 38)
BEAN = (138, 90, 51)
PINK = (255, 158, 158)
HEART = (255, 143, 163)
SMILE = (255, 227, 179)
STEAM = (239, 230, 216)
SHADOW = (217, 154, 78)
DOT = (232, 164, 92)


class Canvas:
    """An RGB pixel buffer with alpha-blended vector drawing helpers."""

    def __init__(self, size):
        self.size = size
        self.px = bytearray(size * size * 3)

    def _idx(self, x, y):
        return (y * self.size + x) * 3

    def blend(self, x, y, color, alpha=1.0):
        if x < 0 or y < 0 or x >= self.size or y >= self.size:
            return
        i = self._idx(x, y)
        if alpha >= 1.0:
            self.px[i] = color[0]
            self.px[i + 1] = color[1]
            self.px[i + 2] = color[2]
            return
        inv = 1.0 - alpha
        self.px[i] = int(self.px[i] * inv + color[0] * alpha)
        self.px[i + 1] = int(self.px[i + 1] * inv + color[1] * alpha)
        self.px[i + 2] = int(self.px[i + 2] * inv + color[2] * alpha)

    def hline(self, x0, x1, y, color, alpha=1.0):
        if y < 0 or y >= self.size:
            return
        x0 = max(0, x0)
        x1 = min(self.size - 1, x1)
        if x1 < x0:
            return
        if alpha >= 1.0:
            i = self._idx(x0, y)
            n = x1 - x0 + 1
            self.px[i:i + n * 3] = bytes(color) * n
            return
        for x in range(x0, x1 + 1):
            self.blend(x, y, color, alpha)

    def fill_circle(self, cx, cy, r, color, alpha=1.0):
        r = int(r)
        for dy in range(-r, r + 1):
            dx = int(math.sqrt(max(0, r * r - dy * dy)))
            self.hline(cx - dx, cx + dx, cy + dy, color, alpha)

    def ring(self, cx, cy, r, w, color, alpha=1.0):
        """A circle outline of radius r and thickness w."""
        for dy in range(-r - w, r + w + 1):
            half = math.sqrt(max(0, (r + w) ** 2 - dy * dy))
            inner = math.sqrt(max(0, r * r - dy * dy)) if abs(dy) <= r else 0
            self.hline(int(cx - half), int(cx - inner), cy + dy, color, alpha)
            self.hline(int(cx + inner), int(cx + half), cy + dy, color, alpha)

    def fill_ellipse(self, cx, cy, rx, ry, color, alpha=1.0):
        for dy in range(-int(ry), int(ry) + 1):
            t = 1.0 - (dy * dy) / float(ry * ry)
            dx = int(rx * math.sqrt(max(0.0, t)))
            self.hline(cx - dx, cx + dx, cy + dy, color, alpha)

    def fill_poly(self, points, color, alpha=1.0):
        """Scanline polygon fill for a simple (convex or concave) polygon."""
        ys = [p[1] for p in points]
        for y in range(max(0, min(ys)), min(self.size - 1, max(ys)) + 1):
            xs = []
            n = len(points)
            for i in range(n):
                x0, y0 = points[i]
                x1, y1 = points[(i + 1) % n]
                if (y0 <= y < y1) or (y1 <= y < y0):
                    t = (y - y0) / float(y1 - y0)
                    xs.append(x0 + t * (x1 - x0))
            if len(xs) >= 2:
                xs.sort()
                self.hline(int(xs[0]), int(xs[-1]), y, color, alpha)

    def fill_rounded_rect(self, x0, y0, x1, y1, r, color, alpha=1.0):
        for y in range(y0, y1 + 1):
            if y < y0 + r:
                dy = (y0 + r) - y
                dx = int(math.sqrt(max(0, r * r - dy * dy)))
                self.hline(x0 + r - dx, x1 - r + dx, y, color, alpha)
            elif y > y1 - r:
                dy = y - (y1 - r)
                dx = int(math.sqrt(max(0, r * r - dy * dy)))
                self.hline(x0 + r - dx, x1 - r + dx, y, color, alpha)
            else:
                self.hline(x0, x1, y, color, alpha)

    def thick_line(self, x0, y0, x1, y1, w, color, alpha=1.0):
        steps = int(max(abs(x1 - x0), abs(y1 - y0), 1) * 1.5) + 1
        r = w / 2.0
        for i in range(steps + 1):
            t = i / float(steps)
            x = int(x0 + (x1 - x0) * t)
            y = int(y0 + (y1 - y0) * t)
            self.fill_circle(x, y, int(r) + 1, color, alpha)

    def arc(self, cx, cy, r, a0, a1, w, color, alpha=1.0):
        steps = max(8, int(abs(a1 - a0) * r / 6))
        prev = None
        for i in range(steps + 1):
            a = math.radians(a0 + (a1 - a0) * i / float(steps))
            x = int(cx + r * math.cos(a))
            y = int(cy + r * math.sin(a))
            if prev is not None:
                self.thick_line(prev[0], prev[1], x, y, w, color, alpha)
            prev = (x, y)

    def wavy_line(self, x0, y0, x1, y1, amp, waves, w, color, alpha=1.0):
        steps = 48
        prev = None
        for i in range(steps + 1):
            t = i / float(steps)
            x = x0 + (x1 - x0) * t + amp * math.sin(t * waves * 2 * math.pi)
            y = y0 + (y1 - y0) * t
            if prev is not None:
                self.thick_line(int(prev[0]), int(prev[1]), int(x), int(y),
                                w, color, alpha)
            prev = (x, y)

    def heart(self, cx, cy, s, color, alpha=1.0):
        """A small heart of overall size s, centred near (cx, cy)."""
        self.fill_circle(cx - s // 3, cy - s // 4, s // 3, color, alpha)
        self.fill_circle(cx + s // 3, cy - s // 4, s // 3, color, alpha)
        self.fill_poly([(cx - s * 2 // 3, cy - s // 6),
                        (cx + s * 2 // 3, cy - s // 6),
                        (cx, cy + s * 2 // 3)], color, alpha)

    def vertical_gradient(self, top, bottom):
        for y in range(self.size):
            t = y / float(self.size - 1)
            c = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
            self.hline(0, self.size - 1, y, c)

    def radial_glow(self, cx, cy, r, color, rings=28, alpha=0.5):
        for i in range(rings, 0, -1):
            t = i / float(rings)
            self.fill_circle(cx, cy, int(r * t), color, alpha * (1 - t) * 0.35)


def draw_background(c):
    c.vertical_gradient(CREAM_TOP, CREAM_BOTTOM)
    c.radial_glow(512, 520, 470, GLOW)
    c.fill_circle(512, 500, 330, SUN, 0.30)
    # sprinkle dots and tiny plus-stars in the corners, kept quiet
    for (x, y, r, a) in [(120, 150, 10, 0.55), (905, 140, 8, 0.55),
                         (150, 860, 8, 0.5), (880, 880, 10, 0.5),
                         (210, 250, 5, 0.6), (830, 300, 5, 0.6),
                         (90, 560, 6, 0.45), (940, 600, 6, 0.45)]:
        c.fill_circle(x, y, r, DOT, a)
    # two little coffee beans floating at the sides
    for (x, y) in [(168, 430), (872, 470)]:
        c.fill_ellipse(x, y, 26, 18, BEAN, 0.85)
        c.arc(x, y, 12, 200, 340, 5, (214, 178, 140), 0.9)


def draw_robot(c):
    # ground shadow
    c.fill_ellipse(512, 878, 265, 32, SHADOW, 0.35)

    # antenna (behind the head)
    c.thick_line(512, 306, 512, 232, 14, TEAL_DARK)
    c.fill_circle(512, 212, 30, AMBER)
    c.fill_circle(502, 202, 10, WHITE, 0.85)

    # ears
    for x in (330, 694):
        c.fill_circle(x, 420, 28, TEAL_DARK)
        c.fill_circle(x, 420, 15, TEAL)

    # head: dark outline shell, then mint face
    c.fill_rounded_rect(332, 288, 692, 556, 72, TEAL_DARK)
    c.fill_rounded_rect(342, 298, 682, 546, 64, MINT)

    # face screen
    c.fill_rounded_rect(372, 330, 652, 516, 44, SCREEN)

    # big happy eyes, glancing up toward the coffee
    for cx in (442, 582):
        c.fill_ellipse(cx, 420, 34, 40, WHITE)
        c.fill_circle(cx + 8, 426, 17, (24, 42, 38))
        c.fill_circle(cx + 1, 408, 7, WHITE)
    # rosy cheeks
    c.fill_circle(408, 478, 18, PINK, 0.85)
    c.fill_circle(616, 478, 18, PINK, 0.85)
    # open smile
    c.arc(512, 448, 36, 15, 165, 10, SMILE)

    # body: outline shell, mint body, light belly panel
    c.fill_rounded_rect(364, 548, 660, 808, 54, TEAL_DARK)
    c.fill_rounded_rect(372, 556, 652, 800, 48, MINT_DARK)
    c.fill_rounded_rect(412, 612, 612, 770, 36, BELLY)
    # three little buttons on the belly
    for x in (462, 512, 562):
        c.fill_circle(x, 656, 13, TEAL)
        c.fill_circle(x - 3, 652, 4, WHITE, 0.8)
    # tiny heart on the belly
    c.heart(512, 722, 26, HEART, 0.95)

    # legs and feet
    for x0, x1 in ((424, 478), (546, 600)):
        c.fill_rounded_rect(x0, 796, x1, 852, 14, TEAL_DARK)
    c.fill_ellipse(451, 856, 46, 18, TEAL_DARK)
    c.fill_ellipse(573, 856, 46, 18, TEAL_DARK)

    # left arm waving out to the side (outline layer, then mint)
    c.thick_line(384, 622, 302, 700, 44, TEAL_DARK)
    c.thick_line(384, 622, 302, 700, 32, MINT)
    c.fill_circle(296, 706, 32, TEAL_DARK)
    c.fill_circle(296, 706, 24, MINT)

    # right arm bent up to hold the cup
    c.thick_line(640, 622, 700, 664, 44, TEAL_DARK)
    c.thick_line(640, 622, 700, 664, 32, MINT)


def draw_coffee(c):
    # cup handle: a cream arc on the cup's right side
    c.arc(756, 672, 32, -75, 75, 14, (232, 217, 190))
    c.arc(756, 672, 32, -75, 75, 10, WHITE)
    # cup body: terracotta outline shell, then cream cup
    c.fill_poly([(656, 612), (762, 612), (750, 726), (668, 726)],
                (232, 217, 190))
    c.fill_poly([(660, 616), (758, 616), (746, 722), (672, 722)], WHITE)
    # coffee surface
    c.fill_ellipse(709, 618, 44, 11, COFFEE)
    # sleeve with a little heart
    c.fill_poly([(664, 654), (754, 654), (750, 702), (668, 702)], TERRA)
    c.heart(709, 678, 22, WHITE, 0.95)
    # hand curled around the cup (in front of the cup's left edge)
    c.fill_circle(666, 672, 27, TEAL_DARK)
    c.fill_circle(666, 672, 20, MINT)
    # steam curls rising from the coffee
    c.wavy_line(690, 600, 678, 522, 12, 1.5, 9, STEAM, 0.9)
    c.wavy_line(728, 600, 740, 522, 12, 1.5, 9, STEAM, 0.9)
    # a small floating heart above the cup
    c.heart(790, 552, 24, HEART, 0.95)


def draw_foreground(c):
    # a few tiny blossoms along the bottom edge
    for (x, y) in [(120, 940), (905, 935), (250, 965), (790, 968)]:
        for dx, dy in ((0, -9), (9, 0), (0, 9), (-9, 0)):
            c.fill_circle(x + dx, y + dy, 7, PINK, 0.8)
        c.fill_circle(x, y, 6, AMBER)


def render():
    c = Canvas(SIZE)
    draw_background(c)
    draw_robot(c)
    draw_coffee(c)
    draw_foreground(c)
    return c


def write_png(canvas, path):
    """Encode the RGB buffer as a PNG (zlib, filter 0 per row)."""
    raw = bytearray()
    stride = canvas.size * 3
    for y in range(canvas.size):
        raw.append(0)
        raw += canvas.px[y * stride:(y + 1) * stride]
    data = zlib.compress(bytes(raw), 9)
    out = bytearray(b"\x89PNG\r\n\x1a\n")

    def chunk(kind, payload):
        out.extend(struct.pack(">I", len(payload)))
        out.extend(kind)
        out.extend(payload)
        out.extend(struct.pack(">I", zlib.crc32(kind + payload) & 0xFFFFFFFF))

    chunk(b"IHDR", struct.pack(">IIBBBBB", canvas.size, canvas.size,
                               8, 2, 0, 0, 0))
    chunk(b"IDAT", data)
    chunk(b"IEND", b"")
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "wb") as f:
        f.write(out)
    os.chmod(path, 0o644)
    return len(out)


def main(argv):
    out_path = argv[1] if len(argv) > 1 else "/output/entry.png"
    canvas = render()
    nbytes = write_png(canvas, out_path)
    print(f"wrote {out_path}: {SIZE}x{SIZE} PNG, {nbytes} bytes")
    assert nbytes <= 1_048_576, "PNG over the 1 MiB cap"
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
