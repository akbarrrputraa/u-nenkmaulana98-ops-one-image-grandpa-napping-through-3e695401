#!/usr/bin/env python3
"""One image: grandpa napping through his own birthday surprise.

A flat, warm illustration drawn entirely in code (Python standard library
only, no network, no external assets). Writes a deterministic 1024x1024 PNG
to /output/entry.png (override with the ENTRY_PNG environment variable).
The scene is rendered at 2x and box-downsampled for smooth edges.
"""

import math
import os
import struct
import zlib

SS = 2                      # supersampling factor
W = H = 1024                # final image size
CW = CH = W * SS            # canvas size

# Warm palette (R, G, B)
INK = (74, 44, 42)          # soft dark brown for outlines / features
WALL_TOP = (253, 231, 199)
WALL_BOT = (249, 205, 160)
FLOOR = (196, 128, 84)
FLOOR_LINE = (172, 106, 66)
RUG = (178, 64, 72)
RUG_RING = (240, 178, 120)
TEAL = (38, 122, 128)
TEAL_DARK = (28, 96, 104)
TEAL_LIGHT = (74, 156, 158)
CREAM = (255, 246, 226)
RED = (216, 72, 72)
CORAL = (244, 120, 92)
PINK = (246, 150, 172)
YELLOW = (250, 196, 76)
GREEN = (110, 184, 110)
BLUE = (96, 150, 220)
PURPLE = (150, 112, 200)
SKIN_A = (248, 196, 154)
SKIN_B = (222, 154, 108)
SKIN_C = (168, 108, 72)
SKIN_OLD = (246, 188, 146)
HAIR_DARK = (70, 46, 36)
HAIR_BLACK = (44, 36, 38)
WHITE = (255, 255, 255)
GREY = (150, 150, 158)


class Canvas:
    def __init__(self):
        self.px = bytearray(CW * CH * 3)

    # -- low level ------------------------------------------------------
    def span(self, y, x0, x1, color):
        if y < 0 or y >= CH:
            return
        x0 = max(0, x0)
        x1 = min(CW - 1, x1)
        if x1 < x0:
            return
        i = (y * CW + x0) * 3
        self.px[i:i + (x1 - x0 + 1) * 3] = bytes(color) * (x1 - x0 + 1)

    def blend_span(self, y, x0, x1, color, alpha):
        if y < 0 or y >= CH:
            return
        x0 = max(0, x0)
        x1 = min(CW - 1, x1)
        r, g, b = color
        ia = 1.0 - alpha
        for x in range(x0, x1 + 1):
            i = (y * CW + x) * 3
            self.px[i] = int(self.px[i] * ia + r * alpha)
            self.px[i + 1] = int(self.px[i + 1] * ia + g * alpha)
            self.px[i + 2] = int(self.px[i + 2] * ia + b * alpha)

    # -- shapes (coordinates in final-image space) ----------------------
    def rect(self, x0, y0, x1, y1, color):
        for y in range(int(y0 * SS), int(y1 * SS)):
            self.span(y, int(x0 * SS), int(x1 * SS), color)

    def ellipse(self, cx, cy, rx, ry, color, rot=0.0):
        cx, cy, rx, ry = cx * SS, cy * SS, rx * SS, ry * SS
        if rot == 0.0:
            for y in range(int(cy - ry), int(cy + ry) + 1):
                t = (y - cy) / ry
                if abs(t) > 1:
                    continue
                dx = rx * math.sqrt(1 - t * t)
                self.span(y, int(cx - dx), int(cx + dx), color)
            return
        cosr, sinr = math.cos(rot), math.sin(rot)
        reach = math.hypot(rx, ry)
        for y in range(int(cy - reach), int(cy + reach) + 1):
            x_lo = x_hi = None
            for x in range(int(cx - reach), int(cx + reach) + 1):
                dx, dy = x - cx, y - cy
                u = (dx * cosr + dy * sinr) / rx
                v = (-dx * sinr + dy * cosr) / ry
                if u * u + v * v <= 1.0:
                    if x_lo is None:
                        x_lo = x
                    x_hi = x
            if x_lo is not None:
                self.span(y, x_lo, x_hi, color)

    def circle(self, cx, cy, r, color):
        self.ellipse(cx, cy, r, r, color)

    def polygon(self, pts, color):
        pts = [(x * SS, y * SS) for x, y in pts]
        ys = [p[1] for p in pts]
        for y in range(int(min(ys)), int(max(ys)) + 1):
            nodes = []
            for i in range(len(pts)):
                x0, y0 = pts[i]
                x1, y1 = pts[(i + 1) % len(pts)]
                if y0 == y1:
                    continue
                if (y0 <= y < y1) or (y1 <= y < y0):
                    nodes.append(x0 + (y - y0) * (x1 - x0) / (y1 - y0))
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                self.span(y, int(nodes[i]), int(nodes[i + 1]), color)

    def rounded_rect(self, x0, y0, x1, y1, r, color):
        x0, y0, x1, y1, r = x0 * SS, y0 * SS, x1 * SS, y1 * SS, r * SS
        for y in range(int(y0), int(y1) + 1):
            dy = 0.0
            if y < y0 + r:
                dy = y0 + r - y
            elif y > y1 - r:
                dy = y - (y1 - r)
            inset = 0.0
            if dy > 0:
                inset = r - math.sqrt(max(0.0, r * r - dy * dy))
            self.span(y, int(x0 + inset), int(x1 - inset), color)

    def line(self, x0, y0, x1, y1, width, color):
        """Thick line with round caps."""
        x0, y0, x1, y1 = x0 * SS, y0 * SS, x1 * SS, y1 * SS
        r = width * SS / 2.0
        dx, dy = x1 - x0, y1 - y0
        length2 = dx * dx + dy * dy or 1.0
        for y in range(int(min(y0, y1) - r), int(max(y0, y1) + r) + 1):
            lo = hi = None
            for x in range(int(min(x0, x1) - r), int(max(x0, x1) + r) + 1):
                t = max(0.0, min(1.0, ((x - x0) * dx + (y - y0) * dy) / length2))
                ddx = x - (x0 + t * dx)
                ddy = y - (y0 + t * dy)
                if ddx * ddx + ddy * ddy <= r * r:
                    if lo is None:
                        lo = x
                    hi = x
            if lo is not None:
                self.span(y, lo, hi, color)

    def polyline(self, pts, width, color):
        for i in range(len(pts) - 1):
            self.line(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1],
                      width, color)

    def arc(self, cx, cy, rx, ry, a0, a1, width, color, steps=40):
        pts = []
        for i in range(steps + 1):
            a = a0 + (a1 - a0) * i / steps
            pts.append((cx + rx * math.cos(a), cy + ry * math.sin(a)))
        self.polyline(pts, width, color)

    def shadow(self, cx, cy, rx, ry):
        cx, cy, rx, ry = cx * SS, cy * SS, rx * SS, ry * SS
        for y in range(int(cy - ry), int(cy + ry) + 1):
            t = (y - cy) / ry
            if abs(t) > 1:
                continue
            dx = rx * math.sqrt(1 - t * t)
            self.blend_span(y, int(cx - dx), int(cx + dx), (120, 60, 40), 0.22)


# -- tiny 5x7 bitmap font -------------------------------------------------
FONT = {
    "A": [".###.", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"],
    "B": ["####.", "#...#", "#...#", "####.", "#...#", "#...#", "####."],
    "D": ["####.", "#...#", "#...#", "#...#", "#...#", "#...#", "####."],
    "E": ["#####", "#....", "#....", "####.", "#....", "#....", "#####"],
    "H": ["#...#", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"],
    "I": [".###.", "..#..", "..#..", "..#..", "..#..", "..#..", ".###."],
    "P": ["####.", "#...#", "#...#", "####.", "#....", "#....", "#...."],
    "R": ["####.", "#...#", "#...#", "####.", "#.#..", "#..#.", "#...#"],
    "S": [".####", "#....", "#....", ".###.", "....#", "....#", "####."],
    "T": ["#####", "..#..", "..#..", "..#..", "..#..", "..#..", "..#.."],
    "U": ["#...#", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."],
    "Y": ["#...#", "#...#", ".#.#.", "..#..", "..#..", "..#..", "..#.."],
    "Z": ["#####", "....#", "...#.", "..#..", ".#...", "#....", "#####"],
    "!": ["..#..", "..#..", "..#..", "..#..", "..#..", ".....", "..#.."],
    ".": [".....", ".....", ".....", ".....", ".....", ".....", "..#.."],
    " ": ["....."] * 7,
}


def text(c, s, cx, cy, size, color):
    """Draw centred text; size = pixel height of a glyph cell row unit."""
    unit = size / 7.0
    width = len(s) * 6 * unit - unit
    x = cx - width / 2.0
    y = cy - size / 2.0
    for ch in s:
        glyph = FONT.get(ch, FONT[" "])
        for row, line in enumerate(glyph):
            for col, cell in enumerate(line):
                if cell == "#":
                    c.rect(x + col * unit - 0.4, y + row * unit - 0.4,
                           x + (col + 1) * unit + 0.4,
                           y + (row + 1) * unit + 0.4, color)
        x += 6 * unit


# -- scene pieces ----------------------------------------------------------
def balloon(c, cx, cy, rx, ry, color, string_to):
    c.polyline([(cx, cy + ry), ((cx + string_to[0]) / 2 + 12,
                (cy + ry + string_to[1]) / 2), string_to], 2.5, INK)
    c.ellipse(cx, cy, rx, ry, color)
    c.polygon([(cx - 7, cy + ry - 2), (cx + 7, cy + ry - 2),
               (cx, cy + ry + 12)], color)
    shine = tuple(min(255, v + 90) for v in color)
    c.ellipse(cx - rx * 0.36, cy - ry * 0.38, rx * 0.16, ry * 0.24, shine)


def party_hat(c, cx, cy, w, h, color, tilt=0.0, stripe=YELLOW):
    tip = (cx + tilt, cy - h)
    c.polygon([(cx - w / 2, cy), (cx + w / 2, cy), tip], color)
    for t in (0.30, 0.58):
        y = cy - h * t
        half = w / 2 * (1 - t)
        mid = cx + tilt * t
        c.line(mid - half + 3, y, mid + half - 3, y, 9, stripe)
    c.circle(tip[0], tip[1], 13, stripe)


def face_awake(c, cx, cy, r, skin, look=1, mouth="o"):
    """Wide eyes glancing toward `look` (+1 right, -1 left)."""
    c.circle(cx, cy, r, skin)
    for s in (-1, 1):
        ex = cx + s * r * 0.36
        c.ellipse(ex, cy - r * 0.08, r * 0.17, r * 0.21, WHITE)
        c.circle(ex + look * r * 0.07, cy - r * 0.05, r * 0.085, INK)
        c.arc(ex, cy - r * 0.34, r * 0.20, r * 0.14,
              math.pi * 1.15, math.pi * 1.85, r * 0.07, INK)
    c.ellipse(cx - r * 0.55, cy + r * 0.34, r * 0.20, r * 0.12, PINK)
    c.ellipse(cx + r * 0.55, cy + r * 0.34, r * 0.20, r * 0.12, PINK)
    if mouth == "o":
        c.ellipse(cx, cy + r * 0.42, r * 0.14, r * 0.18, (122, 52, 52))
    elif mouth == "grin":
        c.arc(cx, cy + r * 0.28, r * 0.30, r * 0.24,
              math.pi * 0.15, math.pi * 0.85, r * 0.08, INK)


def cake(c, cx, base_y, w):
    """Three-tier cake with lit candles, centred on cx."""
    tiers = [(w, 58, PINK), (w * 0.78, 52, CREAM), (w * 0.56, 48, CORAL)]
    y = base_y
    for tw, th, col in tiers:
        c.rounded_rect(cx - tw / 2, y - th, cx + tw / 2, y, 12, col)
        # icing drips along the top edge
        for i in range(7):
            dx = cx - tw / 2 + tw * (i + 0.5) / 7
            c.circle(dx, y - th + 4, tw * 0.055, WHITE)
        y -= th
    for i, dx in enumerate((-w * 0.18, 0, w * 0.18)):
        top = y - 34
        c.rect(cx + dx - 5, top, cx + dx + 5, y + 4,
               (BLUE, YELLOW, GREEN)[i])
        c.ellipse(cx + dx, top - 13, 8, 14, (252, 160, 52))
        c.ellipse(cx + dx, top - 10, 4, 8, (255, 226, 130))
    for dx in (-w * 0.32, w * 0.30):
        c.circle(cx + dx, base_y - 26, 9, RED)
        c.circle(cx + dx - 3, base_y - 30, 3, WHITE)


def person(c, cx, head_y, r, skin, hair, shirt, pants, look,
           arm_l, arm_r, leg_spread=34, shoe_y=872, mouth="o",
           hair_style="cap", hat=None, skirt=False, torso_len=168):
    """A family member frozen mid-surprise. Arms are (elbow, hand) pairs."""
    hip_y = head_y + r + torso_len
    # legs (tiptoe: one straight, one bent)
    c.line(cx - 16, hip_y, cx - leg_spread, shoe_y - 26, 30, pants)
    c.line(cx + 16, hip_y, cx + leg_spread + 14, shoe_y - 70, 30, pants)
    c.line(cx + leg_spread + 14, shoe_y - 70, cx + leg_spread + 2,
           shoe_y - 18, 26, pants)
    c.ellipse(cx - leg_spread - 6, shoe_y - 14, 26, 12, INK)
    c.ellipse(cx + leg_spread + 8, shoe_y - 10, 24, 11, INK)
    # torso
    if skirt:
        c.polygon([(cx - 52, head_y + r + 26), (cx + 52, head_y + r + 26),
                   (cx + 78, hip_y + 46), (cx - 78, hip_y + 46)], shirt)
    else:
        c.rounded_rect(cx - 56, head_y + r + 18, cx + 56, hip_y + 34,
                       34, shirt)
    # arms: sleeve then forearm then hand
    for elbow, hand in (arm_l, arm_r):
        shoulder = (cx + (52 if elbow[0] > cx else -52), head_y + r + 48)
        c.line(shoulder[0], shoulder[1], elbow[0], elbow[1], 34, shirt)
        c.line(elbow[0], elbow[1], hand[0], hand[1], 24, skin)
        c.circle(hand[0], hand[1], 15, skin)
    # head + hair
    face_awake(c, cx, head_y, r, skin, look=look, mouth=mouth)
    if hair_style == "cap":
        c.arc(cx, head_y - r * 0.18, r * 0.98, r * 0.82,
              math.pi * 1.02, math.pi * 1.98, r * 0.42, hair)
    elif hair_style == "bun":
        c.arc(cx, head_y - r * 0.20, r * 0.98, r * 0.80,
              math.pi * 1.02, math.pi * 1.98, r * 0.44, hair)
        c.circle(cx - r * 0.72, head_y - r * 0.78, r * 0.34, hair)
        c.ellipse(cx - r * 1.02, head_y + r * 0.35, r * 0.30, r * 0.72, hair)
        c.ellipse(cx + r * 1.02, head_y + r * 0.35, r * 0.30, r * 0.72, hair)
    elif hair_style == "spiky":
        for dx in (-0.6, -0.2, 0.2, 0.6):
            c.polygon([(cx + dx * r - r * 0.22, head_y - r * 0.72),
                       (cx + dx * r + r * 0.22, head_y - r * 0.72),
                       (cx + dx * r, head_y - r * 1.28)], hair)
    if hat:
        party_hat(c, cx + hat[1], head_y - r * 0.92, r * 1.05, r * 1.5,
                  hat[0], tilt=hat[2])


def grandpa(c):
    cx = 512
    # --- armchair ---
    c.shadow(cx, 888, 300, 42)
    c.rounded_rect(322, 318, 702, 812, 90, TEAL_DARK)          # back
    c.rounded_rect(348, 344, 676, 700, 76, TEAL)
    for x in (408, 512, 616):                                    # tufting
        for y in (420, 540):
            c.circle(x, y, 9, TEAL_DARK)
    c.ellipse(338, 688, 74, 118, TEAL)                           # arms
    c.ellipse(686, 688, 74, 118, TEAL)
    c.ellipse(338, 640, 66, 52, TEAL_LIGHT)
    c.ellipse(686, 640, 66, 52, TEAL_LIGHT)
    c.rounded_rect(360, 726, 664, 836, 40, TEAL_DARK)            # seat base
    c.rect(386, 830, 414, 880, HAIR_DARK)
    c.rect(610, 830, 638, 880, HAIR_DARK)

    # --- body: cosy sweater, blanket over the lap ---
    c.polygon([(428, 560), (596, 560), (640, 770), (384, 770)],
              (168, 84, 96))                                     # sweater
    c.polygon([(428, 560), (596, 560), (606, 640), (418, 640)],
              (190, 104, 112))
    c.arc(cx, 548, 52, 40, math.pi * 0.05, math.pi * 0.95, 16,
          (190, 104, 112))                                       # collar
    # arms resting on the chair arms, hands limp
    c.line(440, 600, 368, 676, 52, (168, 84, 96))
    c.line(584, 600, 656, 676, 52, (168, 84, 96))
    c.ellipse(356, 692, 30, 20, SKIN_OLD)
    c.ellipse(668, 692, 30, 20, SKIN_OLD)
    # TV remote dangling from the right hand by its wrist strap
    c.polyline([(668, 700), (690, 736), (676, 764)], 4, INK)
    c.rounded_rect(654, 760, 700, 832, 12, (58, 58, 68))
    for i, col in enumerate((RED, YELLOW, GREEN, BLUE)):
        c.circle(677, 782 + i * 15, 5, col)
    # blanket
    c.polygon([(392, 712), (632, 712), (656, 838), (368, 838)],
              (236, 168, 84))
    c.polygon([(392, 712), (632, 712), (640, 756), (384, 756)],
              (246, 190, 110))
    for x in range(430, 630, 52):
        for y in (786, 818):
            c.circle(x + (14 if y == 818 else 0), y, 8, CORAL)
    # slippers poking out under the blanket
    c.ellipse(452, 862, 44, 20, (120, 90, 160))
    c.ellipse(572, 862, 44, 20, (120, 90, 160))
    c.circle(420, 850, 13, WHITE)
    c.circle(604, 850, 13, WHITE)

    # --- head, tilted in sleep ---
    hx, hy = 500, 452
    c.ellipse(hx - 92, hy + 6, 20, 30, SKIN_OLD)                 # ears
    c.ellipse(hx + 92, hy - 14, 20, 30, SKIN_OLD)
    c.ellipse(hx, hy, 94, 104, SKIN_OLD, rot=-0.14)
    # white hair only at the sides
    c.ellipse(hx - 84, hy - 34, 30, 58, WHITE, rot=0.25)
    c.ellipse(hx + 86, hy - 52, 30, 58, WHITE, rot=0.25)
    c.ellipse(hx - 60, hy - 84, 42, 24, WHITE, rot=-0.3)
    # party hat somebody already put on him, slipping sideways
    party_hat(c, hx + 34, hy - 96, 92, 128, PURPLE, tilt=44, stripe=YELLOW)
    # bushy brows + closed, contented eyes
    c.arc(hx - 40, hy - 26, 30, 16, math.pi * 1.08, math.pi * 1.92, 13, WHITE)
    c.arc(hx + 44, hy - 38, 30, 16, math.pi * 1.08, math.pi * 1.92, 13, WHITE)
    c.arc(hx - 40, hy - 2, 26, 15, math.pi * 0.12, math.pi * 0.88, 7, INK)
    c.arc(hx + 44, hy - 14, 26, 15, math.pi * 0.12, math.pi * 0.88, 7, INK)
    # glasses slipped down the nose
    c.arc(hx - 40, hy + 12, 34, 30, 0, math.pi * 2, 5, INK)
    c.arc(hx + 44, hy + 0, 34, 30, 0, math.pi * 2, 5, INK)
    c.line(hx - 6, hy + 4, hx + 10, hy - 2, 5, INK)
    # big nose, rosy cheeks
    c.ellipse(hx + 2, hy + 34, 20, 26, (238, 166, 122))
    c.ellipse(hx - 62, hy + 42, 24, 15, PINK)
    c.ellipse(hx + 66, hy + 28, 24, 15, PINK)
    # white moustache over a small open snoring mouth
    c.ellipse(hx - 30, hy + 66, 36, 16, WHITE, rot=0.18)
    c.ellipse(hx + 34, hy + 58, 36, 16, WHITE, rot=-0.18)
    c.ellipse(hx + 2, hy + 84, 17, 13, (122, 52, 52))
    c.ellipse(hx + 2, hy + 90, 11, 7, PINK)
    # chin beard
    c.arc(hx + 2, hy + 78, 52, 34, math.pi * 0.15, math.pi * 0.85, 14, WHITE)


def draw():
    c = Canvas()
    # wall gradient + floor
    for y in range(0, 800, 4):
        t = y / 800.0
        col = tuple(int(WALL_TOP[i] + (WALL_BOT[i] - WALL_TOP[i]) * t)
                    for i in range(3))
        c.rect(0, y, 1024, y + 4, col)
    c.rect(0, 800, 1024, 1024, FLOOR)
    for x in range(-200, 1100, 150):
        c.line(x, 1024, x + 90, 800, 4, FLOOR_LINE)
    c.line(0, 800, 1024, 800, 6, FLOOR_LINE)
    c.ellipse(512, 902, 430, 96, RUG)
    c.ellipse(512, 902, 372, 76, RUG_RING)
    c.ellipse(512, 902, 316, 58, RUG)

    # bunting swags in the top corners
    cols = [RED, YELLOW, TEAL, PINK, GREEN, PURPLE, CORAL, BLUE]
    for side in (0, 1):
        pts = []
        for i in range(21):
            t = i / 20.0
            x = t * 300 if side == 0 else 1024 - t * 300
            y = 6 + 118 * math.sin(math.pi * t) + 30 * t
            pts.append((x, y))
        c.polyline(pts, 4, INK)
        for i in range(6):
            t = (i + 0.5) / 6.0
            x = t * 300 if side == 0 else 1024 - t * 300
            y = 6 + 118 * math.sin(math.pi * t) + 30 * t
            c.polygon([(x - 26, y), (x + 26, y), (x, y + 52)], cols[i])

    # SURPRISE! banner
    c.polyline([(238, 58), (512, 92), (786, 58)], 4, INK)
    c.rounded_rect(252, 66, 772, 168, 26, RED)
    c.rounded_rect(266, 78, 758, 156, 20, (226, 92, 84))
    text(c, "SURPRISE!", 512, 118, 62, CREAM)
    c.circle(282, 92, 7, YELLOW)
    c.circle(742, 92, 7, YELLOW)

    # balloons, both sides
    balloon(c, 104, 268, 58, 72, CORAL, (168, 470))
    balloon(c, 186, 218, 50, 64, TEAL, (196, 470))
    balloon(c, 66, 392, 44, 56, YELLOW, (150, 500))
    balloon(c, 920, 268, 58, 72, BLUE, (856, 470))
    balloon(c, 838, 214, 50, 64, PINK, (828, 470))
    balloon(c, 960, 392, 44, 56, GREEN, (874, 500))

    # ---- family, frozen between shouting and whispering ----
    # dad, left: tiptoeing, finger to his lips
    c.shadow(208, 884, 110, 24)
    person(c, 208, 392, 62, SKIN_B, HAIR_DARK, (84, 140, 96), (70, 80, 120),
           look=1, arm_l=((128, 560), (104, 452)), arm_r=((292, 548), (234, 444)),
           hat=(YELLOW, 6, -14))
    c.line(234, 444, 220, 422, 13, SKIN_B)                       # shh finger
    # mum, right: leaning in with the cake
    c.shadow(812, 884, 110, 24)
    person(c, 812, 386, 62, SKIN_A, (150, 84, 52), (196, 84, 110),
           (150, 70, 96), look=-1, arm_l=((724, 566), (668, 604)),
           arm_r=((888, 560), (902, 452)), skirt=True,
           hair_style="bun", hat=(TEAL, -6, 14))
    # granddaughter, front left: party blower frozen mid-toot
    c.shadow(140, 920, 84, 20)
    person(c, 140, 652, 52, SKIN_C, HAIR_BLACK, YELLOW, CORAL,
           look=1, arm_l=((72, 800), (44, 714)), arm_r=((214, 792), (200, 690)),
           leg_spread=26, shoe_y=916, hair_style="spiky", torso_len=104,
           hat=(PINK, 4, -10))
    c.polygon([(170, 670), (238, 646), (244, 668), (176, 686)], RED)
    c.line(202, 660, 208, 678, 10, YELLOW)
    c.circle(246, 656, 11, YELLOW)
    # grandson, front right: confetti popper aimed up, not yet popped
    c.shadow(896, 920, 84, 20)
    person(c, 896, 652, 52, SKIN_A, HAIR_DARK, BLUE, (84, 140, 96),
           look=-1, arm_l=((822, 792), (806, 696)), arm_r=((966, 800), (992, 714)),
           leg_spread=26, shoe_y=916, mouth="grin", torso_len=104,
           hat=(CORAL, -4, 10))
    c.polygon([(784, 652), (818, 634), (842, 682), (808, 700)], RED)
    c.polygon([(784, 652), (818, 634), (826, 652), (792, 670)], YELLOW)
    for i, (x, y) in enumerate([(776, 618), (806, 600), (838, 612),
                                (792, 584), (826, 578)]):
        c.circle(x, y, 7, cols[(i + 2) % len(cols)])

    # ---- the sleeper himself ----
    grandpa(c)

    # mum's cake, held out in front of the chair arm so it reads at a glance
    c.line(724, 566, 690, 616, 24, SKIN_A)
    c.circle(688, 620, 15, SKIN_A)
    c.ellipse(692, 640, 122, 18, GREY)
    c.ellipse(692, 634, 122, 18, (196, 198, 206))
    cake(c, 692, 628, 204)

    # cat asleep on the left chair arm, mirroring him
    c.ellipse(330, 612, 56, 30, (240, 160, 92))
    c.circle(282, 596, 27, (240, 160, 92))
    c.polygon([(264, 578), (276, 552), (288, 574)], (240, 160, 92))
    c.polygon([(288, 572), (304, 550), (310, 578)], (240, 160, 92))
    c.arc(274, 598, 9, 6, math.pi * 0.1, math.pi * 0.9, 4, INK)
    c.arc(296, 598, 9, 6, math.pi * 0.1, math.pi * 0.9, 4, INK)
    c.arc(386, 622, 26, 18, math.pi * 1.1, math.pi * 2.1, 11, (240, 160, 92))
    for x in (322, 346, 368):
        c.line(x, 590, x - 4, 606, 6, (214, 124, 64))

    # dog bottom centre-left, paw over its mouth, party hat on
    c.shadow(316, 952, 92, 18)
    c.ellipse(316, 906, 74, 46, (196, 150, 104))
    c.circle(252, 872, 38, (196, 150, 104))
    c.ellipse(228, 858, 16, 32, (150, 104, 66), rot=0.4)
    c.ellipse(276, 852, 15, 30, (150, 104, 66), rot=-0.4)
    c.ellipse(240, 890, 24, 17, (232, 200, 160))
    c.circle(232, 882, 9, INK)
    c.circle(246, 862, 6, INK)
    c.circle(272, 860, 6, INK)
    c.line(300, 938, 296, 962, 20, (196, 150, 104))
    c.line(348, 938, 354, 962, 20, (196, 150, 104))
    c.arc(392, 892, 34, 24, math.pi * 1.15, math.pi * 1.95, 13,
          (196, 150, 104))
    party_hat(c, 254, 842, 52, 66, GREEN, tilt=-12)
    c.circle(246, 900, 15, (232, 200, 160))                      # paw to mouth

    # fallen newspaper by the chair
    c.polygon([(612, 936), (712, 922), (726, 962), (626, 976)], CREAM)
    for i in range(3):
        c.line(630, 940 + i * 10, 700, 930 + i * 10, 4, GREY)

    # frozen confetti + streamers
    confetti = [(300, 250), (392, 196), (648, 206), (724, 286),
                (420, 286), (180, 596), (344, 420), (512, 238),
                (96, 520), (930, 520)]
    for i, (x, y) in enumerate(confetti):
        col = cols[i % len(cols)]
        if i % 2 == 0:
            c.circle(x, y, 8, col)
        else:
            c.polygon([(x - 12, y + 6), (x + 12, y - 8), (x + 14, y + 4),
                       (x - 10, y + 14)], col)
    # wavy streamers frozen in the air
    for x0, y0, col in ((318, 282, CORAL),):
        pts = [(x0 + i * 13, y0 + 16 * math.sin(i * 1.15)) for i in range(7)]
        c.polyline(pts, 7, col)
    # little hearts: the surprise is all love, held very quietly
    for hx, hy, s in ((300, 356, 15), (724, 372, 13), (512, 262, 12)):
        c.circle(hx - s * 0.52, hy - s * 0.28, s * 0.58, PINK)
        c.circle(hx + s * 0.52, hy - s * 0.28, s * 0.58, PINK)
        c.polygon([(hx - s, hy - s * 0.05), (hx + s, hy - s * 0.05),
                   (hx, hy + s * 1.05)], PINK)

    # whisper bubble from mum
    c.ellipse(888, 458, 80, 38, WHITE)
    c.polygon([(828, 472), (802, 500), (844, 488)], WHITE)
    text(c, "SHHH!", 888, 460, 34, RED)

    # big sleepy Zzz drifting up from grandpa
    text(c, "Z", 636, 336, 40, (96, 150, 220))
    text(c, "Z", 668, 284, 58, TEAL)
    text(c, "Z", 716, 210, 80, (96, 150, 220))

    return c


def to_png(c):
    """Box-downsample 2x and encode a deterministic RGB PNG."""
    raw = bytearray()
    px = c.px
    for y in range(H):
        raw.append(0)                                            # filter: none
        top = (2 * y) * CW * 3
        bot = top + CW * 3
        for x in range(W):
            i = top + x * 6
            j = bot + x * 6
            raw.append((px[i] + px[i + 3] + px[j] + px[j + 3]) >> 2)
            raw.append((px[i + 1] + px[i + 4] + px[j + 1] + px[j + 4]) >> 2)
            raw.append((px[i + 2] + px[i + 5] + px[j + 2] + px[j + 5]) >> 2)

    def chunk(kind, data):
        body = kind + data
        return (struct.pack(">I", len(data)) + body
                + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF))

    ihdr = struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
            + chunk(b"IEND", b""))


def main():
    png = to_png(draw())
    path = os.environ.get("ENTRY_PNG", "/output/entry.png")
    try:
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        with open(path, "wb") as fh:
            fh.write(png)
    except OSError:
        path = "entry.png"
        with open(path, "wb") as fh:
            fh.write(png)
    print(f"wrote {path} ({len(png)} bytes, {W}x{H})")


if __name__ == "__main__":
    main()
