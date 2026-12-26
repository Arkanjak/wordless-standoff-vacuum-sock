#!/usr/bin/env python3
"""Wordless Standoff: a robot vacuum and one stubborn sock at high noon.

Pure-stdlib procedural illustration. Renders at 2x and box-downsamples
to a 1024x1024 PNG for clean anti-aliased edges.

The scene is deliberately wordless: the tension of the duel is carried
entirely by the two facing silhouettes and the cat-hair tumbleweed
drifting between them, so no text is drawn anywhere in the frame.
"""
import math
import os
import random
import struct
import zlib

W = H = 1024
SS = 2
CW, CH = W * SS, H * SS
buf = bytearray(CW * CH * 3)
rng = random.Random(20261226)


def clamp(v):
    return 0 if v < 0 else 255 if v > 255 else int(v)


def blend(px, py, color, alpha=1.0):
    if 0 <= px < CW and 0 <= py < CH and alpha > 0:
        i = (py * CW + px) * 3
        if alpha >= 1.0:
            buf[i], buf[i + 1], buf[i + 2] = color
        else:
            inv = 1.0 - alpha
            buf[i] = clamp(buf[i] * inv + color[0] * alpha)
            buf[i + 1] = clamp(buf[i + 1] * inv + color[1] * alpha)
            buf[i + 2] = clamp(buf[i + 2] * inv + color[2] * alpha)


def lerp(a, b, t):
    return tuple(clamp(a[i] + (b[i] - a[i]) * t) for i in range(3))


def rect(x0, y0, x1, y1, color, alpha=1.0, color2=None, vertical=True):
    x0, y0, x1, y1 = int(x0 * SS), int(y0 * SS), int(x1 * SS), int(y1 * SS)
    x0, y0 = max(0, x0), max(0, y0)
    x1, y1 = min(CW, x1), min(CH, y1)
    if x1 <= x0 or y1 <= y0:
        return
    span = max(1, (y1 - y0) if vertical else (x1 - x0))
    if alpha >= 1.0 and vertical:
        # fast path: one solid row pattern per scanline
        for py in range(y0, y1):
            c = color if color2 is None else lerp(color, color2, (py - y0) / span)
            start = (py * CW + x0) * 3
            buf[start:start + (x1 - x0) * 3] = bytes(c) * (x1 - x0)
        return
    for py in range(y0, y1):
        for px in range(x0, x1):
            c = color
            if color2 is not None:
                t = ((py - y0) if vertical else (px - x0)) / span
                c = lerp(color, color2, t)
            blend(px, py, c, alpha)


def ellipse(cx, cy, rx, ry, color, alpha=1.0, color2=None, angle=0.0):
    if angle == 0.0:
        # scanline fill: half-width per row, gradient varies by row only
        y0 = max(0, int((cy - ry) * SS))
        y1 = min(CH, int((cy + ry) * SS) + 1)
        for py in range(y0, y1):
            v = (py / SS - cy) / ry
            if abs(v) > 1.0:
                continue
            half = rx * math.sqrt(1.0 - v * v)
            xa = max(0, int((cx - half) * SS))
            xb = min(CW, int((cx + half) * SS) + 1)
            c = color if color2 is None else lerp(color, color2, (v + 1) / 2)
            if alpha >= 1.0:
                start = (py * CW + xa) * 3
                buf[start:start + (xb - xa) * 3] = bytes(c) * (xb - xa)
            else:
                for px in range(xa, xb):
                    blend(px, py, c, alpha)
        return
    ca, sa = math.cos(angle), math.sin(angle)
    ext = max(rx, ry) + 2
    x0, x1 = int((cx - ext) * SS), int((cx + ext) * SS)
    y0, y1 = int((cy - ext) * SS), int((cy + ext) * SS)
    for py in range(max(0, y0), min(CH, y1)):
        for px in range(max(0, x0), min(CW, x1)):
            dx, dy = px / SS - cx, py / SS - cy
            u = (dx * ca + dy * sa) / rx
            v = (-dx * sa + dy * ca) / ry
            if u * u + v * v <= 1.0:
                c = color if color2 is None else lerp(color, color2, (v + 1) / 2)
                blend(px, py, c, alpha)


def ring(cx, cy, rx, ry, width, color, alpha=1.0, a0=0.0, a1=math.tau):
    steps = max(24, int(max(rx, ry) * 3))
    for i in range(steps + 1):
        a = a0 + (a1 - a0) * i / steps
        ellipse(cx + rx * math.cos(a), cy + ry * math.sin(a),
                width, width, color, alpha)


def polygon(points, color, alpha=1.0, color2=None):
    ys = [p[1] for p in points]
    y0, y1 = int(min(ys) * SS), int(max(ys) * SS)
    n = len(points)
    for py in range(max(0, y0), min(CH, y1)):
        y = py / SS
        nodes = []
        for i in range(n):
            x1, yy1 = points[i]
            x2, yy2 = points[(i + 1) % n]
            if (yy1 <= y < yy2) or (yy2 <= y < yy1):
                nodes.append(x1 + (y - yy1) / (yy2 - yy1) * (x2 - x1))
        nodes.sort()
        c = color
        if color2 is not None:
            c = lerp(color, color2, (y - min(ys)) / max(1, max(ys) - min(ys)))
        for j in range(0, len(nodes) - 1, 2):
            xa = max(0, int(nodes[j] * SS))
            xb = min(CW, int(nodes[j + 1] * SS))
            if alpha >= 1.0:
                start = (py * CW + xa) * 3
                buf[start:start + (xb - xa) * 3] = bytes(c) * (xb - xa)
            else:
                for px in range(xa, xb):
                    blend(px, py, c, alpha)


def line(x1, y1, x2, y2, width, color, alpha=1.0):
    steps = max(2, int(math.hypot(x2 - x1, y2 - y1) * 2))
    for i in range(steps + 1):
        t = i / steps
        ellipse(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t,
                width / 2, width / 2, color, alpha)


def rounded_rect(x0, y0, x1, y1, r, color, alpha=1.0, color2=None):
    rect(x0 + r, y0, x1 - r, y1, color, alpha, color2)
    rect(x0, y0 + r, x1, y1 - r, color, alpha, color2)
    corner = lerp(color, color2, 0.5) if color2 is not None else color
    for cx, cy in ((x0 + r, y0 + r), (x1 - r, y0 + r),
                   (x0 + r, y1 - r), (x1 - r, y1 - r)):
        ellipse(cx, cy, r, r, corner, alpha)


def soft_shadow(cx, cy, rx, ry, strength=0.35):
    for i in range(8, 0, -1):
        ellipse(cx, cy, rx * (1 + i * 0.06), ry * (1 + i * 0.10),
                (38, 18, 12), strength / 8)


def bezier(p0, p1, p2, p3, width, color, alpha=1.0):
    prev = p0
    for i in range(1, 41):
        t = i / 40
        mt = 1 - t
        x = mt**3 * p0[0] + 3 * mt * mt * t * p1[0] + 3 * mt * t * t * p2[0] + t**3 * p3[0]
        y = mt**3 * p0[1] + 3 * mt * mt * t * p1[1] + 3 * mt * t * t * p2[1] + t**3 * p3[1]
        line(prev[0], prev[1], x, y, width, color, alpha)
        prev = (x, y)


# ---------------------------------------------------------------- scene
def draw_room():
    # warm wall, sun-bleached at the top
    rect(0, 0, W, 470, (244, 214, 168), color2=(206, 150, 104))
    # wainscot line
    rect(0, 438, W, 452, (150, 96, 62))
    rect(0, 452, W, 470, (120, 74, 48))
    # carpeted floor in perspective
    polygon([(0, 470), (W, 470), (W, H), (0, H)],
            (166, 82, 54), color2=(104, 44, 34))
    # carpet diamond pattern, rows widening toward the viewer
    for row in range(7):
        y = 500 + row * 78
        size = 16 + row * 7
        offset = (row % 2) * 70
        for col in range(-1, 9):
            x = col * 140 + offset
            polygon([(x, y - size * 0.45), (x + size, y),
                     (x, y + size * 0.45), (x - size, y)],
                    (196, 116, 70), alpha=0.35)
            polygon([(x, y - size * 0.2), (x + size * 0.45, y),
                     (x, y + size * 0.2), (x - size * 0.45, y)],
                    (226, 164, 102), alpha=0.30)
    # carpet pile speckle
    for _ in range(9000):
        x = rng.uniform(0, W)
        y = rng.uniform(475, H)
        c = rng.choice([(190, 104, 66), (128, 58, 40), (214, 138, 88)])
        blend(int(x * SS), int(y * SS), c, 0.5)
        blend(int(x * SS) + 1, int(y * SS), c, 0.35)
    # wall speckle / plaster
    for _ in range(2500):
        x, y = rng.uniform(0, W), rng.uniform(0, 440)
        blend(int(x * SS), int(y * SS), (232, 190, 142), 0.4)


def draw_window_and_light():
    # window, upper left: the high-noon sun source
    rounded_rect(58, 52, 330, 372, 10, (96, 58, 36))
    rect(76, 70, 312, 354, (255, 226, 150), color2=(248, 178, 92))
    # sun disc + glow
    for r, a in ((120, 0.10), (88, 0.14), (60, 0.20)):
        ellipse(150, 150, r, r, (255, 244, 196), a)
    ellipse(150, 150, 42, 42, (255, 252, 224))
    # distant rooftops silhouette in the window
    polygon([(76, 354), (76, 300), (140, 272), (205, 300), (205, 354)],
            (196, 120, 74), alpha=0.75)
    polygon([(190, 354), (190, 312), (255, 286), (312, 314), (312, 354)],
            (176, 102, 62), alpha=0.75)
    # muntins
    rect(186, 70, 200, 354, (96, 58, 36))
    rect(76, 204, 312, 218, (96, 58, 36))
    # half-open blind slats at the top
    for i in range(5):
        y = 78 + i * 17
        rect(76, y, 312, y + 8, (120, 78, 48), alpha=0.85)
    # dramatic light shafts raking across the room
    polygon([(120, 120), (312, 210), (880, 760), (560, 860)],
            (255, 222, 140), alpha=0.13)
    polygon([(90, 260), (300, 340), (1024, 900), (760, 1024)],
            (255, 214, 128), alpha=0.10)
    polygon([(200, 90), (312, 150), (700, 620), (470, 680)],
            (255, 232, 164), alpha=0.12)
    # bright pool of light on the carpet between the duelists
    ellipse(540, 800, 330, 92, (255, 206, 120), alpha=0.20)
    ellipse(540, 800, 230, 62, (255, 220, 146), alpha=0.16)


def draw_furniture():
    # sofa along the back wall, muted teal so the duelists pop
    soft_shadow(620, 520, 330, 34, 0.30)
    rounded_rect(392, 300, 892, 512, 34, (52, 96, 94), color2=(36, 72, 72))
    rounded_rect(420, 322, 622, 452, 26, (64, 112, 108), color2=(46, 86, 84))
    rounded_rect(640, 322, 864, 452, 26, (60, 106, 102), color2=(44, 82, 80))
    # cushion seams + buttons
    line(631, 330, 631, 448, 5, (30, 58, 58), 0.7)
    for cx in (520, 752):
        for cy in (368, 414):
            ellipse(cx, cy, 7, 7, (30, 58, 58), 0.8)
    # seat cushions
    rounded_rect(414, 448, 628, 512, 20, (72, 122, 116), color2=(52, 94, 90))
    rounded_rect(642, 448, 870, 512, 20, (68, 116, 110), color2=(50, 90, 86))
    # arms
    rounded_rect(372, 372, 446, 528, 30, (44, 84, 82), color2=(32, 64, 64))
    rounded_rect(838, 372, 912, 528, 30, (44, 84, 82), color2=(32, 64, 64))
    # throw pillow, dusty orange
    polygon([(452, 402), (540, 382), (562, 462), (474, 486)],
            (206, 118, 62), color2=(172, 92, 46))
    polygon([(452, 402), (540, 382), (548, 416), (462, 436)],
            (224, 140, 80), alpha=0.8)
    # floor lamp, right
    soft_shadow(956, 540, 52, 13, 0.3)
    ellipse(956, 536, 44, 11, (70, 46, 30))
    rect(950, 300, 962, 536, (84, 56, 36))
    polygon([(904, 300), (1008, 300), (982, 196), (930, 196)],
            (238, 196, 128), color2=(214, 160, 94))
    polygon([(930, 196), (982, 196), (990, 232), (922, 232)],
            (250, 216, 154), alpha=0.9)
    ellipse(956, 300, 52, 9, (190, 138, 80))
    # framed picture (abstract dunes, no words) above sofa
    rounded_rect(520, 84, 764, 238, 8, (96, 58, 36))
    rect(536, 100, 748, 222, (246, 222, 178), color2=(232, 188, 132))
    ellipse(688, 140, 26, 26, (232, 150, 74))
    polygon([(536, 222), (536, 190), (640, 156), (748, 196), (748, 222)],
            (196, 120, 70))
    polygon([(536, 222), (620, 182), (748, 222)], (164, 92, 54))


def draw_vacuum():
    cx, cy = 318, 716
    # long gunslinger shadow raking to the right
    polygon([(cx - 150, cy + 62), (cx + 170, cy + 52),
             (cx + 470, cy + 150), (cx + 60, cy + 168)],
            (52, 24, 16), alpha=0.28)
    soft_shadow(cx, cy + 66, 196, 40, 0.42)
    # side brush bristles splayed like a hand hovering over a holster
    for side in (-1, 1):
        bx = cx + side * 178
        for i in range(7):
            a = (0.25 + i * 0.16) * side
            ex = bx + side * (34 + (i % 3) * 12)
            ey = cy + 52 + i * 7
            line(bx, cy + 34, ex, ey, 6, (238, 170, 70), 0.95)
            ellipse(ex, ey, 5, 5, (250, 196, 96))
    # main disc body, dark graphite-teal with a warm rim light
    ellipse(cx, cy + 26, 196, 66, (26, 34, 38))
    ellipse(cx, cy + 8, 196, 66, (44, 62, 66), color2=(24, 34, 38))
    ellipse(cx, cy - 6, 182, 58, (66, 92, 96), color2=(38, 56, 60))
    # top plate sheen sweeping from the window side
    ellipse(cx - 58, cy - 26, 104, 26, (150, 188, 190), alpha=0.45, angle=-0.10)
    ellipse(cx - 92, cy - 32, 52, 13, (214, 236, 234), alpha=0.55, angle=-0.10)
    # bumper band + front sensor strip facing the sock
    ring(cx, cy + 14, 190, 60, 7, (20, 26, 30), 0.9, -0.15, 1.25)
    ring(cx, cy + 2, 176, 52, 9, (18, 24, 28), 0.95, -0.55, 0.75)
    # glowing amber eye-sensors, locked on the sock
    for ex, ey, r in ((cx + 150, cy - 6, 13), (cx + 112, cy - 20, 9)):
        ellipse(ex, ey, r + 9, r + 9, (255, 170, 60), alpha=0.30)
        ellipse(ex, ey, r, r * 0.82, (255, 176, 64))
        ellipse(ex + 3, ey - 3, r * 0.38, r * 0.3, (255, 238, 190))
    # determined brow line over the main eye
    line(cx + 124, cy - 34, cx + 172, cy - 22, 8, (16, 22, 26))
    # lidar turret
    ellipse(cx - 34, cy - 52, 52, 20, (30, 42, 46))
    rounded_rect(cx - 84, cy - 92, cx + 16, cy - 48, 16,
                 (58, 80, 84), color2=(34, 48, 52))
    ellipse(cx - 34, cy - 92, 50, 15, (84, 112, 116), color2=(56, 78, 82))
    rect(cx - 84, cy - 76, cx + 16, cy - 66, (255, 150, 56))
    ellipse(cx - 34, cy - 71, 10, 5, (255, 214, 140))
    # buttons + dustbin seam
    ellipse(cx + 62, cy - 44, 15, 8, (28, 40, 44))
    ellipse(cx + 62, cy - 46, 9, 5, (255, 150, 56))
    ring(cx, cy - 4, 128, 40, 4, (28, 42, 46), 0.65, 2.6, 5.6)
    # front roller brush peeking out, bristles flexed
    rounded_rect(cx + 96, cy + 44, cx + 196, cy + 70, 12, (120, 66, 40))
    for i in range(9):
        x = cx + 108 + i * 11
        line(x, cy + 66, x + 8, cy + 84, 5, (238, 170, 70), 0.9)
    # little cowboy hat, tilted low over the turret
    hx, hy = cx - 40, cy - 104
    ellipse(hx + 8, hy + 16, 104, 24, (96, 58, 32), angle=0.10)
    ellipse(hx + 4, hy + 10, 104, 24, (140, 90, 48), color2=(104, 64, 34), angle=0.10)
    polygon([(hx - 52, hy + 12), (hx - 40, hy - 44), (hx - 8, hy - 62),
             (hx + 30, hy - 58), (hx + 50, hy + 8)],
            (156, 102, 56), color2=(116, 72, 38))
    # hat crown crease + band with a star concho (shape only, no text)
    bezier((hx - 34, hy - 40), (hx - 6, hy - 24), (hx + 18, hy - 26),
           (hx + 40, hy - 40), 7, (104, 64, 34), 0.8)
    polygon([(hx - 50, hy + 2), (hx + 48, hy - 6), (hx + 50, hy + 10),
             (hx - 52, hy + 14)], (128, 44, 40))
    sx, sy = hx + 2, hy + 3
    star = []
    for i in range(10):
        a = -math.pi / 2 + i * math.pi / 5
        r = 13 if i % 2 == 0 else 5.5
        star.append((sx + r * math.cos(a), sy + r * math.sin(a)))
    polygon(star, (246, 204, 110))
    # dust kicked up at its heels
    for i in range(26):
        x = cx - 190 + rng.uniform(-30, 60)
        y = cy + 62 + rng.uniform(-16, 22)
        r = rng.uniform(3, 10)
        ellipse(x, y, r, r * 0.6, (232, 196, 150), alpha=0.28)


def sock_outline():
    """Upright sock silhouette: cuff at top, toe pointing left at the vacuum."""
    return [
        (688, 352), (800, 352),          # cuff top
        (806, 470), (812, 590),          # front of leg
        (824, 668), (800, 724),          # heel bulge (right)
        (742, 748), (648, 748),          # sole
        (588, 740), (562, 706),          # toe cap (left, toward vacuum)
        (570, 668), (618, 648),          # toe top / instep
        (676, 620), (684, 540),          # ankle front curve
        (682, 440),                      # back of leg
    ]


def draw_sock():
    # long shadow raking right, matching the vacuum's
    polygon([(600, 742), (806, 738), (1024, 852), (820, 872)],
            (52, 24, 16), alpha=0.26)
    soft_shadow(712, 752, 150, 30, 0.42)
    body = sock_outline()
    # dark outline pass, slightly inflated via offset copies
    for dx, dy in ((-5, 0), (5, 0), (0, -5), (0, 5), (-4, -4), (4, 4)):
        polygon([(x + dx, y + dy) for x, y in body], (92, 52, 40))
    # cream knit body with warm shading
    polygon(body, (250, 238, 214), color2=(222, 196, 158))
    # shaded right side (away from window light)
    polygon([(758, 352), (800, 352), (806, 470), (812, 590),
             (824, 668), (800, 724), (742, 748), (726, 748),
             (740, 600), (744, 470)], (214, 182, 140), alpha=0.75)
    # lit left edge
    polygon([(688, 352), (716, 352), (712, 540), (700, 624),
             (640, 656), (588, 686), (570, 706), (562, 706),
             (570, 668), (618, 648), (676, 620), (684, 540), (682, 440)],
            (255, 250, 232), alpha=0.8)
    # knit ribbing on the leg
    for i in range(9):
        x = 700 + i * 12
        line(x, 396, x + 4, 596, 4, (206, 178, 140), 0.55)
    # fold wrinkles at the ankle, flexed like a stance
    for i, y in enumerate((606, 628, 650)):
        bezier((676, y), (716, y + 14), (764, y + 12), (806, y - 6),
               6, (198, 168, 128), 0.7)
    # heel patch
    polygon([(762, 636), (812, 622), (824, 668), (800, 724), (756, 740),
             (748, 686)], (196, 84, 64), alpha=0.92)
    # toe cap, red, pointed at the vacuum like a boot toe
    polygon([(562, 706), (570, 668), (618, 648), (648, 656),
             (640, 748), (588, 740)], (196, 84, 64))
    polygon([(570, 668), (618, 648), (634, 652), (600, 700), (574, 706)],
            (222, 116, 88), alpha=0.85)
    # sole stripe
    polygon([(588, 740), (742, 748), (800, 724), (796, 740),
             (720, 760), (616, 754)], (150, 96, 66), alpha=0.9)
    # cuff with twin red stripes
    polygon([(688, 352), (800, 352), (802, 420), (686, 420)],
            (244, 226, 192), color2=(224, 200, 162))
    rect(687, 372, 801, 388, (196, 84, 64))
    rect(687, 396, 801, 408, (196, 84, 64))
    for i in range(10):
        x = 696 + i * 11
        line(x, 354, x, 418, 4, (206, 178, 140), 0.6)
    # red bandana tied over the cuff, knot + tails flying right
    polygon([(680, 330), (808, 330), (806, 372), (682, 372)],
            (178, 52, 48), color2=(146, 38, 38))
    for i in range(7):
        ellipse(700 + i * 16, 350 + (i % 2) * 8, 4, 4, (250, 226, 196), 0.9)
    ellipse(812, 348, 20, 17, (160, 44, 42))
    polygon([(820, 356), (884, 322), (896, 344), (838, 384)], (178, 52, 48))
    polygon([(824, 366), (880, 380), (872, 408), (830, 392)], (150, 40, 40))
    ellipse(862, 344, 4, 4, (250, 226, 196))
    ellipse(856, 388, 4, 4, (250, 226, 196))
    # defiant face on the leg: angled brows, eyes fixed left on the vacuum
    line(706, 470, 742, 486, 9, (92, 52, 40))
    line(792, 470, 758, 486, 9, (92, 52, 40))
    for ex in (726, 772):
        ellipse(ex, 508, 17, 20, (255, 252, 244))
        ellipse(ex - 6, 510, 8, 11, (44, 30, 26))
        ellipse(ex - 9, 504, 3, 4, (255, 255, 255))
    # flat, unimpressed mouth
    line(724, 562, 776, 558, 8, (92, 52, 40))
    line(724, 562, 716, 554, 7, (92, 52, 40))
    # a single sweat bead of effort at the temple
    ellipse(800, 452, 8, 12, (150, 206, 226), alpha=0.9)
    ellipse(797, 447, 3, 4, (230, 248, 255))


def draw_tumbleweed_and_dust():
    # cat-hair tumbleweed drifting between the duelists
    cx, cy, r = 548, 872, 42
    soft_shadow(cx + 26, cy + 40, 52, 12, 0.3)
    for i in range(46):
        a = rng.uniform(0, math.tau)
        rr = rng.uniform(6, r)
        x1, y1 = cx + rr * math.cos(a), cy + rr * math.sin(a) * 0.82
        a2 = a + rng.uniform(0.7, 1.6)
        x2, y2 = cx + rr * math.cos(a2), cy + rr * math.sin(a2) * 0.82
        mx, my = (x1 + x2) / 2 + rng.uniform(-14, 14), (y1 + y2) / 2 - rng.uniform(0, 16)
        c = rng.choice([(216, 196, 170), (188, 164, 138), (236, 220, 196)])
        bezier((x1, y1), (mx, my), (mx, my), (x2, y2), 3.5, c, 0.85)
    # motion wisps trailing left
    for i in range(6):
        y = cy - 24 + i * 11
        bezier((cx - r - 66, y), (cx - r - 34, y - 8),
               (cx - r - 16, y + 6), (cx - r + 6, y), 4,
               (236, 220, 196), 0.45)
    # dust motes hanging in the light shafts
    for _ in range(240):
        t = rng.random()
        x = 140 + t * 760 + rng.uniform(-70, 70)
        y = 130 + t * 640 + rng.uniform(-60, 60)
        if 0 < x < W and 0 < y < H:
            r = rng.uniform(1.2, 3.4)
            ellipse(x, y, r, r, (255, 238, 190), alpha=rng.uniform(0.25, 0.7))
    # a few stray lint puffs on the carpet
    for x, y in ((180, 880), (872, 820), (420, 930), (660, 902)):
        for i in range(8):
            ellipse(x + rng.uniform(-16, 16), y + rng.uniform(-6, 6),
                    rng.uniform(4, 9), rng.uniform(3, 6),
                    (232, 216, 192), alpha=0.5)


def draw_tension():
    # faint sight-line shimmer between the vacuum's eye and the sock's glare,
    # plus two small tension ticks midway: the held breath before the draw
    for i in range(14):
        t = i / 13
        x = 486 + t * 196
        y = 664 - t * 128 + math.sin(t * math.pi * 5) * 5
        ellipse(x, y, 3.2, 3.2, (255, 226, 160), alpha=0.30 * math.sin(t * math.pi))
    for dx, dy, ang in ((-16, -26, -0.7), (18, -30, 0.7), (2, 30, 0.0)):
        x, y = 584 + dx, 596 + dy
        line(x, y, x + 20 * math.sin(ang), y - 20 * math.cos(ang),
             6, (120, 64, 40), alpha=0.55)


def vignette():
    step = 4  # 2 final pixels per block: smooth, and much faster
    for py in range(0, CH, step):
        dy = ((py + step / 2) / CH - 0.5) * 2
        for px in range(0, CW, step):
            dx = ((px + step / 2) / CW - 0.5) * 2
            d = dx * dx + dy * dy
            if d > 0.85:
                f = min(0.34, (d - 0.85) * 0.38)
                for yy in range(py, min(CH, py + step)):
                    for xx in range(px, min(CW, px + step)):
                        blend(xx, yy, (40, 20, 14), f)


def write_png(path):
    raw = bytearray()
    for y in range(H):
        raw.append(0)
        for x in range(W):
            r = g = b = 0
            for dy in range(SS):
                base = ((y * SS + dy) * CW + x * SS) * 3
                for dx in range(SS):
                    i = base + dx * 3
                    r += buf[i]
                    g += buf[i + 1]
                    b += buf[i + 2]
            n = SS * SS
            raw += bytes((r // n, g // n, b // n))

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(bytes(raw), 9))
    png += chunk(b"IEND", b"")
    with open(path, "wb") as fh:
        fh.write(png)


def main():
    draw_room()
    draw_window_and_light()
    draw_furniture()
    draw_vacuum()
    draw_sock()
    draw_tension()
    draw_tumbleweed_and_dust()
    vignette()
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output"
    os.makedirs(out_dir, exist_ok=True)
    write_png(os.path.join(out_dir, "entry.png"))


if __name__ == "__main__":
    main()
