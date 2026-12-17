#!/usr/bin/env python3
"""Caption-free gag: an orange cat asleep on top of its own alarm clock.

Pure standard library, deterministic. Draws at 2x and box-downsamples
for smooth edges, then writes a 1024x1024 PNG.
"""
import math
import os
import struct
import zlib

S = 2                 # supersample factor
W = H = 1024
SW, SH = W * S, H * S
buf = bytearray(SW * SH * 3)

INK = (74, 42, 38)


def blend(x, y, color, alpha=1.0):
    if 0 <= x < SW and 0 <= y < SH:
        i = (y * SW + x) * 3
        if alpha >= 1.0:
            buf[i], buf[i + 1], buf[i + 2] = color
        else:
            buf[i] = int(buf[i] * (1 - alpha) + color[0] * alpha)
            buf[i + 1] = int(buf[i + 1] * (1 - alpha) + color[1] * alpha)
            buf[i + 2] = int(buf[i + 2] * (1 - alpha) + color[2] * alpha)


def _span(y, x0, x1, color, alpha=1.0):
    """Fill supersampled pixels [x0, x1) on row y."""
    x0 = max(0, x0)
    x1 = min(SW, x1)
    if x1 <= x0 or not (0 <= y < SH):
        return
    i = (y * SW + x0) * 3
    j = (y * SW + x1) * 3
    if alpha >= 1.0:
        buf[i:j] = bytes(color) * (x1 - x0)
    else:
        ia = 1.0 - alpha
        for k in range(i, j, 3):
            buf[k] = int(buf[k] * ia + color[0] * alpha)
            buf[k + 1] = int(buf[k + 1] * ia + color[1] * alpha)
            buf[k + 2] = int(buf[k + 2] * ia + color[2] * alpha)


def fill_rect(x0, y0, x1, y1, color, alpha=1.0):
    for y in range(int(y0 * S), int(y1 * S)):
        _span(y, int(x0 * S), int(x1 * S), color, alpha)


def ellipse(cx, cy, rx, ry, color, angle=0.0, alpha=1.0):
    ca, sa = math.cos(angle), math.sin(angle)
    # ((dx*ca+dy*sa)/rx)^2 + ((-dx*sa+dy*ca)/ry)^2 <= 1, solved per row
    a = (ca / rx) ** 2 + (sa / ry) ** 2
    ext = math.hypot(rx, ry) + 2
    for y in range(int((cy - ext) * S), int((cy + ext) * S)):
        dy = y / S - cy
        b = 2 * dy * (ca * sa / rx ** 2 - sa * ca / ry ** 2)
        c = (dy * sa / rx) ** 2 + (dy * ca / ry) ** 2 - 1.0
        disc = b * b - 4 * a * c
        if disc < 0:
            continue
        root = math.sqrt(disc)
        lo = cx + (-b - root) / (2 * a)
        hi = cx + (-b + root) / (2 * a)
        _span(y, int(lo * S), int(hi * S) + 1, color, alpha)


def circle(cx, cy, r, color, alpha=1.0):
    ellipse(cx, cy, r, r, color, 0.0, alpha)


def ring(cx, cy, r, width, color, a0=0.0, a1=2 * math.pi, alpha=1.0):
    steps = max(24, int(abs(a1 - a0) * r / 3))
    pts = [(cx + r * math.cos(a0 + (a1 - a0) * i / steps),
            cy + r * math.sin(a0 + (a1 - a0) * i / steps)) for i in range(steps + 1)]
    polyline(pts, width, color, alpha)


def polygon(pts, color, alpha=1.0):
    n = len(pts)
    miny = int(min(p[1] for p in pts) * S)
    maxy = int(max(p[1] for p in pts) * S)
    for y in range(miny, maxy + 1):
        py = y / S
        xs = []
        j = n - 1
        for i in range(n):
            xi, yi = pts[i]
            xj, yj = pts[j]
            if (yi > py) != (yj > py):
                xs.append((xj - xi) * (py - yi) / (yj - yi) + xi)
            j = i
        xs.sort()
        for k in range(0, len(xs) - 1, 2):
            _span(y, int(xs[k] * S), int(xs[k + 1] * S) + 1, color, alpha)


def capsule(x0, y0, x1, y1, width, color, alpha=1.0):
    r = width / 2
    vx, vy = x1 - x0, y1 - y0
    length = math.hypot(vx, vy) or 1.0
    nx, ny = -vy / length * r, vx / length * r
    polygon([(x0 + nx, y0 + ny), (x1 + nx, y1 + ny),
             (x1 - nx, y1 - ny), (x0 - nx, y0 - ny)], color, alpha)
    circle(x0, y0, r, color, alpha)
    circle(x1, y1, r, color, alpha)


def polyline(pts, width, color, alpha=1.0):
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        capsule(x0, y0, x1, y1, width, color, alpha)


def bezier(p0, p1, p2, p3, width, color, alpha=1.0):
    pts = []
    for i in range(25):
        t = i / 24
        mt = 1 - t
        pts.append((mt**3 * p0[0] + 3 * mt * mt * t * p1[0] + 3 * mt * t * t * p2[0] + t**3 * p3[0],
                    mt**3 * p0[1] + 3 * mt * mt * t * p1[1] + 3 * mt * t * t * p2[1] + t**3 * p3[1]))
    polyline(pts, width, color, alpha)


def outlined_ellipse(cx, cy, rx, ry, color, angle=0.0, ow=7):
    ellipse(cx, cy, rx + ow, ry + ow, INK, angle)
    ellipse(cx, cy, rx, ry, color, angle)


def write_png(path):
    raw = bytearray()
    rowlen = SW * 3
    for y in range(H):
        a = buf[(2 * y) * rowlen:(2 * y + 1) * rowlen]
        b = buf[(2 * y + 1) * rowlen:(2 * y + 2) * rowlen]
        out = bytearray(W * 3)
        for ch in range(3):
            out[ch::3] = bytes((p + q + r + t) // 4 for p, q, r, t in
                                zip(a[ch::6], a[ch + 3::6], b[ch::6], b[ch + 3::6]))
        raw.append(0)
        raw += out

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)


ORANGE = (243, 146, 44)
ORANGE_D = (201, 102, 26)
CREAM = (255, 243, 214)
RED = (214, 69, 59)
GOLD = (246, 190, 64)
TEAL = (43, 140, 140)


def drop(cx, cy, s, color):
    polygon([(cx, cy - s), (cx + s * 0.62, cy + s * 0.35), (cx - s * 0.62, cy + s * 0.35)], color)
    circle(cx, cy + s * 0.35, s * 0.62, color)


def scene():
    # warm wall gradient and a soft halo behind the pair
    for i in range(64):
        t = i / 63
        col = tuple(int(a + (b - a) * t) for a, b in zip((255, 232, 190), (250, 199, 150)))
        fill_rect(0, i * 16, 1024, i * 16 + 16, col)
    circle(512, 480, 438, (255, 240, 205), 0.55)
    fill_rect(0, 812, 1024, 1024, (36, 112, 116))
    ellipse(512, 902, 478, 128, TEAL)
    ellipse(512, 902, 398, 96, (64, 164, 158))
    ellipse(512, 884, 368, 54, (20, 70, 76), 0, 0.35)

    # ringing motion arcs around where the bells will be
    for cx, flip in ((198, -1), (826, 1)):
        for r in (108, 144):
            a0 = math.pi * 0.62 if flip < 0 else -math.pi * 0.38
            ring(cx, 272, r, 13, (240, 164, 40), a0, a0 + math.pi * 0.76)

    # tail curling down the left side, behind everything
    tail = [(205, 330), (96, 400), (92, 540), (168, 620)]
    bezier(*tail, 62, INK)
    bezier(*tail, 46, ORANGE)
    for x, y, a in ((112, 452, 0.5), (112, 528, -0.4), (142, 588, -0.9)):
        capsule(x - 20 * math.cos(a), y - 20 * math.sin(a),
                x + 20 * math.cos(a), y + 20 * math.sin(a), 13, ORANGE_D)

    # buckling clock legs and splayed feet
    capsule(392, 776, 306, 884, 40, INK)
    capsule(392, 776, 306, 884, 26, RED)
    polyline([(640, 776), (734, 832), (706, 892)], 40, INK)
    polyline([(640, 776), (734, 832), (706, 892)], 26, RED)
    outlined_ellipse(292, 898, 62, 24, INK)
    outlined_ellipse(716, 904, 62, 24, INK)

    # bell supports and the two gold bells, already half buried in cat
    capsule(330, 420, 222, 306, 30, INK)
    capsule(694, 420, 802, 306, 30, INK)
    outlined_ellipse(198, 272, 96, 68, GOLD, -0.62)
    outlined_ellipse(826, 272, 96, 68, GOLD, 0.62)
    ellipse(172, 248, 42, 22, (255, 222, 130), -0.62)
    ellipse(852, 248, 42, 22, (255, 222, 130), 0.62)

    # clock body: red rim, cream face, tick dots (no numerals, no text)
    circle(512, 592, 270, INK)
    circle(512, 592, 258, RED)
    circle(512, 592, 216, INK)
    circle(512, 592, 207, CREAM)
    for k in range(12):
        a = k * math.pi / 6
        big = k % 3 == 0
        circle(512 + 178 * math.cos(a), 592 + 178 * math.sin(a),
               13 if big else 8, (120, 84, 70))

    # exhausted clock face: eyes rolled up at the cat, panting mouth
    for ex, sgn in ((428, 1), (596, -1)):
        outlined_ellipse(ex, 572, 42, 44, (255, 255, 255), 0, 5)
        circle(ex, 548, 16, INK)                             # pupils rolled up
        circle(ex + 5, 542, 5, (255, 255, 255))
        capsule(ex - 42, 538, ex + 42, 538, 10, INK)         # heavy lid line
        capsule(ex - 44 * sgn, 510, ex + 38 * sgn, 494, 12, INK)  # worried brows
    capsule(512, 640, 438, 596, 17, INK)                     # hands, drooping
    capsule(512, 640, 588, 612, 17, INK)
    capsule(512, 640, 556, 722, 8, RED)
    circle(512, 640, 17, INK)
    outlined_ellipse(512, 724, 40, 34, (122, 44, 44), 0, 5)  # open mouth
    ellipse(512, 742, 26, 17, (244, 130, 140))               # tongue
    ellipse(372, 660, 34, 20, (248, 170, 150), 0, 0.8)
    ellipse(652, 660, 34, 20, (248, 170, 150), 0, 0.8)
    drop(228, 700, 26, (96, 184, 232))
    drop(800, 706, 26, (96, 184, 232))
    drop(196, 606, 20, (96, 184, 232))

    # the cat: one huge serene loaf draped over the top of the clock
    outlined_ellipse(500, 322, 352, 142, ORANGE, -0.03, 8)
    for x, y, a in ((330, 232, 0.25), (455, 214, 0.1), (575, 216, -0.08), (680, 240, -0.25)):
        capsule(x, y, x + 22 * math.sin(a), y + 38, 16, ORANGE_D)

    # dangling hind paw on the left, front paw flopped over the clock face
    capsule(268, 420, 244, 566, 88, INK)
    capsule(268, 420, 244, 566, 72, ORANGE)
    outlined_ellipse(242, 592, 52, 44, ORANGE, 0, 6)
    capsule(706, 452, 726, 596, 92, INK)
    capsule(706, 452, 726, 596, 76, ORANGE)
    outlined_ellipse(730, 626, 56, 48, ORANGE, 0, 6)
    for dx in (-26, 0, 26):
        capsule(730 + dx, 652, 730 + dx, 676, 8, ORANGE_D)
        capsule(242 + dx, 614, 242 + dx, 636, 8, ORANGE_D)

    # head resting on the right, utterly unbothered
    polygon([(716, 300), (742, 196), (812, 262)], INK)
    polygon([(724, 292), (746, 216), (798, 262)], ORANGE)
    polygon([(742, 282), (754, 234), (786, 262)], (250, 178, 168))
    polygon([(842, 258), (922, 196), (934, 306)], INK)
    polygon([(850, 262), (912, 218), (920, 296)], ORANGE)
    polygon([(862, 264), (902, 234), (906, 288)], (250, 178, 168))
    outlined_ellipse(812, 386, 134, 122, ORANGE, 0.05, 8)
    ellipse(812, 448, 82, 54, (253, 214, 160))
    for x in (766, 812, 858):
        capsule(x, 282, x, 322, 14, ORANGE_D)
    ring(766, 392, 30, 11, INK, math.pi * 0.12, math.pi * 0.88)   # closed eye
    ring(862, 392, 30, 11, INK, math.pi * 0.12, math.pi * 0.88)   # closed eye
    polygon([(796, 434), (828, 434), (812, 452)], (214, 96, 110))  # nose
    ring(796, 452, 17, 8, INK, math.pi * 0.05, math.pi * 0.95)     # tiny smile
    ring(828, 452, 17, 8, INK, math.pi * 0.05, math.pi * 0.95)
    ellipse(716, 452, 30, 18, (248, 160, 140), 0, 0.85)
    ellipse(908, 452, 30, 18, (248, 160, 140), 0, 0.85)
    for sx, ex, ey in ((742, 646, 428), (744, 652, 462), (882, 978, 428), (880, 972, 462)):
        capsule(sx, 444, ex, ey, 7, (120, 84, 70))

    # discarded wake-up props on the floor: megaphone and feather
    polygon([(96, 806), (96, 900), (238, 878), (238, 828)], INK)
    polygon([(106, 816), (106, 890), (230, 872), (230, 834)], RED)
    outlined_ellipse(104, 853, 26, 52, CREAM, 0, 6)
    capsule(238, 853, 282, 853, 30, INK)
    capsule(168, 884, 204, 922, 20, INK)
    ellipse(858, 888, 104, 46, INK, -0.42)
    ellipse(858, 888, 95, 38, (240, 248, 248), -0.42)
    capsule(776, 926, 940, 850, 9, TEAL)
    for t in (0.2, 0.4, 0.6, 0.8):
        x, y = 776 + 164 * t, 926 - 76 * t
        capsule(x, y, x + 20, y - 40, 6, (170, 216, 214))
        capsule(x, y, x + 34, y + 18, 6, (170, 216, 214))



def main():
    scene()
    out = "/output/entry.png" if os.path.isdir("/output") else "./entry.png"
    write_png(out)


if __name__ == "__main__":
    main()
