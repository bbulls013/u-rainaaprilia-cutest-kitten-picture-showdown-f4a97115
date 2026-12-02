#!/usr/bin/env python3
"""Cutest Kitten Picture Showdown entry.

Draws one endearing kitten picture procedurally with the Python standard
library only: a tiny cream-and-ginger kitten peeking out of a cardboard box,
one paw raised in a wave, a ball of yarn beside the box, big glossy eyes
looking up at the viewer. Rendered at 2x and downscaled for smooth edges,
then written as a PNG with a hand-rolled encoder (zlib + struct).
Deterministic: fixed geometry and colours, no randomness.
"""
import math
import os
import struct
import zlib

OUT_W = 1024
OUT_H = 1024
SS = 2
W = OUT_W * SS
H = OUT_H * SS


def clamp(v, lo=0.0, hi=1.0):
    return lo if v < lo else hi if v > hi else v


def smoothstep(edge0, edge1, x):
    t = clamp((x - edge0) / (edge1 - edge0))
    return t * t * (3.0 - 2.0 * t)


def lerp(a, b, t):
    return a + (b - a) * t


def mix(c1, c2, t):
    return (lerp(c1[0], c2[0], t), lerp(c1[1], c2[1], t), lerp(c1[2], c2[2], t))


class Canvas:
    def __init__(self, w, h):
        self.w = w
        self.h = h
        self.px = bytearray(w * h * 3)

    def blend(self, x, y, color, alpha):
        if alpha <= 0.0 or x < 0 or y < 0 or x >= self.w or y >= self.h:
            return
        i = (y * self.w + x) * 3
        if alpha >= 0.999:
            self.px[i] = int(color[0] + 0.5)
            self.px[i + 1] = int(color[1] + 0.5)
            self.px[i + 2] = int(color[2] + 0.5)
            return
        a = alpha
        ia = 1.0 - a
        self.px[i] = int(self.px[i] * ia + color[0] * a + 0.5)
        self.px[i + 1] = int(self.px[i + 1] * ia + color[1] * a + 0.5)
        self.px[i + 2] = int(self.px[i + 2] * ia + color[2] * a + 0.5)

    def fill_gradient_bg(self, top, mid, bottom, glow_c, glow_x, glow_y, glow_r):
        px = self.px
        w = self.w
        gr2 = float(glow_r * glow_r)
        for y in range(self.h):
            t = y / (self.h - 1)
            if t < 0.55:
                base = mix(top, mid, t / 0.55)
            else:
                base = mix(mid, bottom, (t - 0.55) / 0.45)
            dy = y - glow_y
            dy2 = dy * dy
            row = y * w * 3
            br, bg_, bb = base
            gr, gg, gb = glow_c
            for x in range(w):
                dx = x - glow_x
                d2 = (dx * dx + dy2) / gr2
                g = (1.0 - d2) if d2 < 1.0 else 0.0
                g = g * g * 0.55
                i = row + x * 3
                px[i] = int(br + (gr - br) * g + 0.5)
                px[i + 1] = int(bg_ + (gg - bg_) * g + 0.5)
                px[i + 2] = int(bb + (gb - bb) * g + 0.5)

    def ellipse(self, cx, cy, rx, ry, color, alpha=1.0, soft=3.0, rot=0.0):
        pad = soft + 2
        x0 = max(0, int(cx - rx - pad))
        x1 = min(self.w - 1, int(cx + rx + pad))
        y0 = max(0, int(cy - ry - pad))
        y1 = min(self.h - 1, int(cy + ry + pad))
        cosr = math.cos(rot)
        sinr = math.sin(rot)
        for y in range(y0, y1 + 1):
            for x in range(x0, x1 + 1):
                dx = x - cx
                dy = y - cy
                lx = dx * cosr + dy * sinr
                ly = -dx * sinr + dy * cosr
                d = math.sqrt((lx / rx) ** 2 + (ly / ry) ** 2)
                edge = soft / min(rx, ry)
                a = alpha * (1.0 - smoothstep(1.0 - edge, 1.0 + edge * 0.4, d))
                if a > 0.004:
                    self.blend(x, y, color, a)

    def ellipse_grad(self, cx, cy, rx, ry, c_top, c_bot, alpha=1.0, soft=3.0):
        pad = soft + 2
        x0 = max(0, int(cx - rx - pad))
        x1 = min(self.w - 1, int(cx + rx + pad))
        y0 = max(0, int(cy - ry - pad))
        y1 = min(self.h - 1, int(cy + ry + pad))
        for y in range(y0, y1 + 1):
            t = clamp((y - (cy - ry)) / (2.0 * ry))
            color = mix(c_top, c_bot, t)
            for x in range(x0, x1 + 1):
                d = math.sqrt(((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2)
                edge = soft / min(rx, ry)
                a = alpha * (1.0 - smoothstep(1.0 - edge, 1.0 + edge * 0.4, d))
                if a > 0.004:
                    self.blend(x, y, color, a)

    def triangle(self, p1, p2, p3, color, alpha=1.0, soft=3.0):
        x0 = max(0, int(min(p1[0], p2[0], p3[0]) - soft - 2))
        x1 = min(self.w - 1, int(max(p1[0], p2[0], p3[0]) + soft + 2))
        y0 = max(0, int(min(p1[1], p2[1], p3[1]) - soft - 2))
        y1 = min(self.h - 1, int(max(p1[1], p2[1], p3[1]) + soft + 2))

        def edge_dist(px, py, a, b):
            vx, vy = b[0] - a[0], b[1] - a[1]
            wx, wy = px - a[0], py - a[1]
            L = math.hypot(vx, vy) or 1.0
            return (vx * wy - vy * wx) / L

        area = edge_dist(p3[0], p3[1], p1, p2)
        sgn = 1.0 if area >= 0 else -1.0
        for y in range(y0, y1 + 1):
            for x in range(x0, x1 + 1):
                d = min(
                    sgn * edge_dist(x, y, p1, p2),
                    sgn * edge_dist(x, y, p2, p3),
                    sgn * edge_dist(x, y, p3, p1),
                )
                a = alpha * smoothstep(-soft, soft, d)
                if a > 0.004:
                    self.blend(x, y, color, a)

    def rounded_rect(self, x0, y0, x1, y1, r, color, alpha=1.0, soft=3.0):
        pad = soft + 2
        bx0 = max(0, int(x0 - pad))
        bx1 = min(self.w - 1, int(x1 + pad))
        by0 = max(0, int(y0 - pad))
        by1 = min(self.h - 1, int(y1 + pad))
        for y in range(by0, by1 + 1):
            for x in range(bx0, bx1 + 1):
                qx = max(x0 + r - x, 0.0, x - (x1 - r))
                qy = max(y0 + r - y, 0.0, y - (y1 - r))
                d_out = math.hypot(qx, qy)
                inside = (x0 <= x <= x1) and (y0 <= y <= y1)
                if inside and qx == 0.0 and qy == 0.0:
                    a = alpha
                elif inside:
                    a = alpha * (1.0 - smoothstep(r - soft, r + soft * 0.4, d_out))
                else:
                    a = alpha * (1.0 - smoothstep(r, r + soft, d_out + (0.0 if (x0 <= x <= x1 or y0 <= y <= y1) else 0.0)))
                    if not (x0 - pad <= x <= x1 + pad and y0 - pad <= y <= y1 + pad):
                        a = 0.0
                if a > 0.004:
                    self.blend(x, y, color, a)

    def line(self, p1, p2, width, color, alpha=1.0, soft=2.0):
        pad = width + soft + 2
        x0 = max(0, int(min(p1[0], p2[0]) - pad))
        x1 = min(self.w - 1, int(max(p1[0], p2[0]) + pad))
        y0 = max(0, int(min(p1[1], p2[1]) - pad))
        y1 = min(self.h - 1, int(max(p1[1], p2[1]) + pad))
        vx, vy = p2[0] - p1[0], p2[1] - p1[1]
        L2 = vx * vx + vy * vy or 1.0
        for y in range(y0, y1 + 1):
            for x in range(x0, x1 + 1):
                t = clamp(((x - p1[0]) * vx + (y - p1[1]) * vy) / L2)
                px = p1[0] + vx * t
                py = p1[1] + vy * t
                d = math.hypot(x - px, y - py)
                a = alpha * (1.0 - smoothstep(width * 0.5 - soft * 0.5, width * 0.5 + soft, d))
                if a > 0.004:
                    self.blend(x, y, color, a)

    def arc(self, cx, cy, r, a0, a1, width, color, alpha=1.0, soft=2.0):
        pad = width + soft + 2
        x0 = max(0, int(cx - r - pad))
        x1 = min(self.w - 1, int(cx + r + pad))
        y0 = max(0, int(cy - r - pad))
        y1 = min(self.h - 1, int(cy + r + pad))
        for y in range(y0, y1 + 1):
            for x in range(x0, x1 + 1):
                dx, dy = x - cx, y - cy
                d = abs(math.hypot(dx, dy) - r)
                ang = math.atan2(dy, dx)
                # normalise angle into [a0, a1] window check
                rel = (ang - a0) % (2.0 * math.pi)
                span = (a1 - a0) % (2.0 * math.pi)
                if rel <= span:
                    a = alpha * (1.0 - smoothstep(width * 0.5 - soft * 0.5, width * 0.5 + soft, d))
                    if a > 0.004:
                        self.blend(x, y, color, a)

    def heart(self, cx, cy, size, color, alpha=1.0, soft=3.0):
        pad = soft + 2
        x0 = max(0, int(cx - size * 1.3 - pad))
        x1 = min(self.w - 1, int(cx + size * 1.3 + pad))
        y0 = max(0, int(cy - size * 1.3 - pad))
        y1 = min(self.h - 1, int(cy + size * 1.3 + pad))
        for y in range(y0, y1 + 1):
            for x in range(x0, x1 + 1):
                nx = (x - cx) / size
                ny = -(y - cy) / size
                # implicit heart: (x^2+y^2-1)^3 - x^2 y^3 < 0
                v = (nx * nx + ny * ny - 1.0) ** 3 - nx * nx * ny ** 3
                a = alpha * smoothstep(0.05, -0.05, v)
                if a > 0.004:
                    self.blend(x, y, color, a)

    def sparkle(self, cx, cy, r, color, alpha=1.0):
        # four-point star via two thin ellipses
        self.ellipse(cx, cy, r, r * 0.16, color, alpha, soft=2.0)
        self.ellipse(cx, cy, r * 0.16, r, color, alpha, soft=2.0)
        self.ellipse(cx, cy, r * 0.18, r * 0.18, color, alpha, soft=2.0)


def downscale(canvas, factor):
    ow = canvas.w // factor
    oh = canvas.h // factor
    out = bytearray(ow * oh * 3)
    n = factor * factor
    for oy in range(oh):
        for ox in range(ow):
            sr = sg = sb = 0
            for dy in range(factor):
                row = (oy * factor + dy) * canvas.w
                for dx in range(factor):
                    i = (row + ox * factor + dx) * 3
                    sr += canvas.px[i]
                    sg += canvas.px[i + 1]
                    sb += canvas.px[i + 2]
            o = (oy * ow + ox) * 3
            out[o] = (sr + n // 2) // n
            out[o + 1] = (sg + n // 2) // n
            out[o + 2] = (sb + n // 2) // n
    return out, ow, oh


def write_png(path, pixels, w, h):
    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        c += struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        return c

    raw = bytearray()
    stride = w * 3
    for y in range(h):
        raw.append(0)
        raw += pixels[y * stride:(y + 1) * stride]
    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(bytes(raw), 9))
    png += chunk(b"IEND", b"")
    with open(path, "wb") as f:
        f.write(png)


def S(v):
    return v * SS


def draw():
    cv = Canvas(W, H)
    # ---- warm background ----
    cv.fill_gradient_bg(
        (255, 214, 196), (255, 196, 172), (244, 164, 140),
        (255, 240, 214), S(512), S(430), S(560),
    )
    # soft bokeh dots
    for (bx, by, br, ba) in [
        (120, 150, 46, 0.35), (880, 120, 60, 0.30), (940, 330, 34, 0.32),
        (80, 420, 30, 0.30), (200, 90, 26, 0.28), (760, 70, 30, 0.26),
        (60, 640, 40, 0.22), (970, 620, 44, 0.22),
    ]:
        cv.ellipse(S(bx), S(by), S(br), S(br), (255, 238, 220), ba, soft=S(14))
    # floor
    cv.ellipse(S(512), S(1000), S(640), S(150), (238, 150, 120), 0.55, soft=S(30))
    # ground shadow under box
    cv.ellipse(S(512), S(905), S(360), S(52), (190, 100, 80), 0.45, soft=S(18))

    # ---- palette ----
    FUR = (252, 226, 190)
    FUR_LIGHT = (255, 243, 219)
    FUR_SHADE = (238, 196, 150)
    GINGER = (242, 166, 96)
    GINGER_D = (222, 138, 72)
    PINK = (250, 160, 170)
    PINK_D = (238, 120, 140)
    BOX = (214, 160, 104)
    BOX_D = (188, 132, 80)
    BOX_L = (230, 184, 130)
    EYE = (62, 44, 40)
    IRIS = (64, 140, 120)

    # ---- box back flap (behind kitten) ----
    cv.triangle((S(230), S(640)), (S(300), S(480)), (S(470), S(640)), BOX_D, 1.0, soft=S(3))
    cv.triangle((S(794), S(640)), (S(724), S(480)), (S(554), S(640)), BOX_D, 1.0, soft=S(3))
    cv.rounded_rect(S(220), S(560), S(804), S(900), S(18), BOX_D, 1.0, soft=S(3))

    # ---- kitten body (mostly hidden in box) ----
    cv.ellipse_grad(S(512), S(640), S(230), S(190), FUR_LIGHT, FUR, 1.0, soft=S(4))

    # ---- ears (drawn tall so they peek well above the head) ----
    # left ear
    cv.triangle((S(288), S(380)), (S(318), S(118)), (S(492), S(270)), GINGER, 1.0, soft=S(4))
    cv.triangle((S(322), S(302)), (S(340), S(158)), (S(452), S(262)), PINK, 1.0, soft=S(4))
    # right ear
    cv.triangle((S(736), S(380)), (S(706), S(118)), (S(532), S(270)), GINGER, 1.0, soft=S(4))
    cv.triangle((S(702), S(302)), (S(684), S(158)), (S(572), S(262)), PINK, 1.0, soft=S(4))

    # ---- head ----
    cv.ellipse_grad(S(512), S(440), S(255), S(225), FUR_LIGHT, FUR, 1.0, soft=S(4))
    # ginger cap: a band hugging the top of the head, clipped by redrawing
    # the forehead below it in fur colour with a soft scalloped edge
    cv.ellipse(S(512), S(252), S(205), S(105), GINGER, 0.95, soft=S(8))
    cv.ellipse(S(512), S(318), S(196), S(96), FUR_LIGHT, 1.0, soft=S(12))
    # forehead stripes sitting on the ginger band
    for sx in (452, 512, 572):
        cv.ellipse(S(sx), S(246), S(12), S(30), GINGER_D, 0.8, soft=S(5))
    # tiny fur tuft on top
    cv.triangle((S(492), S(222)), (S(512), S(186)), (S(532), S(222)), GINGER, 1.0, soft=S(4))
    # cheeks (fluffy, lighter)
    cv.ellipse(S(368), S(545), S(105), S(78), FUR_LIGHT, 0.95, soft=S(8))
    cv.ellipse(S(656), S(545), S(105), S(78), FUR_LIGHT, 0.95, soft=S(8))
    # muzzle
    cv.ellipse(S(512), S(578), S(120), S(72), (255, 250, 238), 1.0, soft=S(6))
    # blush
    cv.ellipse(S(330), S(545), S(52), S(30), PINK, 0.55, soft=S(10))
    cv.ellipse(S(694), S(545), S(52), S(30), PINK, 0.55, soft=S(10))

    # ---- eyes: big, glossy, looking up ----
    for ex in (408, 616):
        # eye white glow
        cv.ellipse(S(ex), S(452), S(56), S(66), (255, 255, 255), 1.0, soft=S(3))
        # iris
        cv.ellipse_grad(S(ex), S(448), S(48), S(58), (110, 190, 160), (38, 110, 92), 1.0, soft=S(3))
        # pupil (shifted slightly up: looking up at viewer)
        cv.ellipse(S(ex), S(444), S(30), S(40), EYE, 1.0, soft=S(3))
        # highlights
        cv.ellipse(S(ex - 14), S(422), S(13), S(17), (255, 255, 255), 1.0, soft=S(2))
        cv.ellipse(S(ex + 13), S(462), S(7), S(9), (255, 255, 255), 0.9, soft=S(2))
        # upper eyelid line
        cv.arc(S(ex), S(452), S(57), math.pi * 1.08, math.pi * 1.92, S(7), (120, 80, 60), 0.85, soft=S(2))
        # little eyelash flick at the outer corner
        side = -1 if ex < 512 else 1
        cv.line((S(ex + side * 52), S(414)), (S(ex + side * 72), S(402)), S(6), (120, 80, 60), 0.85, soft=S(2))

    # ---- nose & mouth ----
    cv.triangle((S(488), S(548)), (S(536), S(548)), (S(512), S(572)), PINK_D, 1.0, soft=S(3))
    cv.ellipse(S(512), S(550), S(24), S(9), PINK_D, 1.0, soft=S(3))
    # little "w" mouth
    cv.arc(S(494), S(578), S(18), 0.15 * math.pi, 0.95 * math.pi, S(5), (150, 90, 80), 0.9, soft=S(2))
    cv.arc(S(530), S(578), S(18), 0.05 * math.pi, 0.85 * math.pi, S(5), (150, 90, 80), 0.9, soft=S(2))
    # tiny tongue peek below the mouth
    cv.ellipse(S(512), S(602), S(13), S(12), PINK, 0.95, soft=S(3))
    cv.ellipse(S(512), S(594), S(13), S(6), (255, 250, 238), 1.0, soft=S(3))

    # ---- whiskers ----
    WH = (255, 252, 246)
    for (x1, y1, x2, y2) in [
        (400, 560, 268, 540), (402, 578, 272, 582), (406, 596, 292, 622),
        (624, 560, 756, 540), (622, 578, 752, 582), (618, 596, 732, 622),
    ]:
        cv.line((S(x1), S(y1)), (S(x2), S(y2)), S(4), WH, 0.9, soft=S(2))

    # ---- raised waving paw (right side, arm visible above the box edge) ----
    cv.ellipse(S(760), S(600), S(48), S(100), FUR, 1.0, soft=S(4), rot=0.35)
    cv.ellipse(S(792), S(512), S(54), S(60), FUR_LIGHT, 1.0, soft=S(4))
    # toe beans on raised paw
    cv.ellipse(S(792), S(530), S(21), S(17), PINK, 1.0, soft=S(3))
    for (tx, ty) in [(767, 493), (792, 484), (817, 493)]:
        cv.ellipse(S(tx), S(ty), S(10), S(13), PINK, 1.0, soft=S(3))

    # ---- box front (over body, under resting paw) ----
    cv.rounded_rect(S(220), S(660), S(804), S(900), S(18), BOX, 1.0, soft=S(3))
    # box top edge highlight + tape strip
    cv.rounded_rect(S(220), S(660), S(804), S(692), S(14), BOX_L, 1.0, soft=S(3))
    cv.rounded_rect(S(478), S(660), S(546), S(900), S(6), BOX_L, 0.75, soft=S(3))
    # side shading
    cv.rounded_rect(S(220), S(660), S(300), S(900), S(18), BOX_D, 0.35, soft=S(10))
    cv.rounded_rect(S(724), S(660), S(804), S(900), S(18), BOX_D, 0.35, soft=S(10))
    # a heart stamped on the box
    cv.heart(S(512), S(800), S(52), (238, 120, 140), 0.9, soft=S(3))

    # ---- resting paw over the box edge (left) ----
    cv.ellipse(S(352), S(672), S(58), S(40), FUR_LIGHT, 1.0, soft=S(4), rot=-0.25)
    for i, tx in enumerate((322, 348, 374)):
        cv.line((S(tx), S(652)), (S(tx + 4), S(676)), S(4), FUR_SHADE, 0.8, soft=S(2))
    # ---- ball of yarn (bottom right) ----
    YARN = (240, 130, 150)
    YARN_D = (214, 96, 120)
    cv.ellipse(S(872), S(892), S(86), S(20), (190, 100, 80), 0.4, soft=S(10))
    cv.ellipse_grad(S(872), S(832), S(78), S(74), (250, 160, 175), YARN_D, 1.0, soft=S(4))
    # wound strands: partial arcs at varied angles, all inside the outline
    for (rr, a0, a1, col, al) in [
        (62, 0.05, 0.75, YARN_D, 0.7), (62, 1.0, 1.7, YARN_D, 0.6),
        (46, 0.5, 1.3, YARN_D, 0.65), (46, 1.6, 2.2, YARN_D, 0.55),
        (30, 0.2, 1.0, YARN_D, 0.6), (30, 1.3, 2.0, (250, 170, 185), 0.7),
        (54, 0.35, 1.05, (250, 170, 185), 0.6), (54, 1.35, 2.0, (250, 170, 185), 0.55),
        (70, 0.6, 1.2, YARN_D, 0.5),
    ]:
        cv.arc(S(872), S(832), S(rr), a0 * math.pi, a1 * math.pi, S(6), col, al, soft=S(2))
    # loose string trailing to the box
    pts = [(800, 880), (740, 902), (680, 888), (630, 906)]
    for i in range(len(pts) - 1):
        cv.line((S(pts[i][0]), S(pts[i][1])), (S(pts[i + 1][0]), S(pts[i + 1][1])), S(6), YARN, 0.95, soft=S(2))

    # ---- floating hearts & sparkles ----
    cv.heart(S(168), S(300), S(26), PINK_D, 0.85, soft=S(3))
    cv.heart(S(856), S(262), S(20), PINK_D, 0.8, soft=S(3))
    cv.heart(S(812), S(380), S(14), PINK, 0.85, soft=S(3))
    cv.sparkle(S(140), S(520), S(26), (255, 250, 230), 0.9)
    cv.sparkle(S(898), S(500), S(20), (255, 250, 230), 0.85)
    cv.sparkle(S(240), S(140), S(18), (255, 250, 230), 0.8)
    cv.sparkle(S(700), S(120), S(16), (255, 250, 230), 0.8)

    return cv


def main():
    cv = draw()
    pixels, w, h = downscale(cv, SS)
    os.makedirs("/output", exist_ok=True)
    write_png("/output/entry.png", pixels, w, h)


if __name__ == "__main__":
    main()
