#!/usr/bin/env python3
"""THE WORLD DISPATCH -- Friday 4 December 2026.

One newspaper page summing up the day's world news, drawn in pure
standard-library Python. The bitmap, the serif/sans type (a minimal
TrueType rasterizer written for this program over the bundled
Liberation fonts) and the PNG writer are all hand-built, so two runs
of the program produce byte-identical output. 46 stories, 13 regions,
13 drawn scenes. Every number verified against a named wire source
(see SOURCES.md); claims are labelled CLAIM, never shown as fact.
"""
import math
import os
import struct
import zlib

W, H = 1024, 1024

PAPER = (253, 252, 247)
INK = (22, 22, 22)
SOFT = (94, 92, 84)
RED = (176, 30, 36)
DARKRED = (140, 20, 26)
BLUE = (28, 68, 138)
NAVY = (24, 34, 56)
SKY = (212, 229, 238)
LAND = (216, 212, 196)
GOLD = (198, 148, 32)
GREEN = (38, 120, 70)
ORANGE = (214, 110, 30)
RULE = (180, 176, 166)
DARK = (32, 34, 44)
CREAM = (245, 240, 224)
LIGHT = (238, 234, 222)
TEAL = (22, 96, 96)

buf = bytearray(W * H * 3)
_row = bytes(PAPER) * W
for _yy in range(H):
    buf[_yy * W * 3:(_yy + 1) * W * 3] = _row


def put(x, y, c):
    if 0 <= x < W and 0 <= y < H:
        o = (y * W + x) * 3
        buf[o] = c[0]
        buf[o + 1] = c[1]
        buf[o + 2] = c[2]


def fill(x, y, w, h, c):
    x0 = max(0, int(x))
    y0 = max(0, int(y))
    x1 = min(W, int(x + w))
    y1 = min(H, int(y + h))
    if x1 <= x0 or y1 <= y0:
        return
    row = bytes(c) * (x1 - x0)
    for yy in range(y0, y1):
        o = (yy * W + x0) * 3
        buf[o:o + len(row)] = row


def hline(x, y, w, c, t=1):
    fill(x, y, w, t, c)


def vline(x, y, h, c, t=1):
    fill(x, y, t, h, c)


def rect(x, y, w, h, c, t=1):
    hline(x, y, w, c, t)
    hline(x, y + h - t, w, c, t)
    vline(x, y, h, c, t)
    vline(x + w - t, y, h, c, t)


def line(x0, y0, x1, y1, c):
    dx = abs(x1 - x0)
    dy = -abs(y1 - y0)
    sx = 1 if x0 < x1 else -1
    sy = 1 if y0 < y1 else -1
    err = dx + dy
    while True:
        put(x0, y0, c)
        if x0 == x1 and y0 == y1:
            return
        e2 = 2 * err
        if e2 >= dy:
            err += dy
            x0 += sx
        if e2 <= dx:
            err += dx
            y0 += sy


def circle(cx, cy, r, c, filled=True):
    if r <= 0:
        return
    if filled:
        for yy in range(-r, r + 1):
            half = int(math.sqrt(r * r - yy * yy))
            fill(cx - half, cy + yy, half * 2 + 1, 1, c)
    else:
        steps = max(24, int(2 * math.pi * r))
        for i in range(steps):
            a = 2 * math.pi * i / steps
            put(int(cx + r * math.cos(a)), int(cy + r * math.sin(a)), c)


def polyfill(points, c):
    """Even-odd scanline fill of a polygon given as [(x, y), ...]."""
    if len(points) < 3:
        return
    edges = []
    n = len(points)
    for i in range(n):
        ax, ay = points[i]
        bx, by = points[(i + 1) % n]
        if ay != by:
            edges.append((ax, ay, bx, by))
    if not edges:
        return
    y0 = max(0, int(math.floor(min(p[1] for p in points))))
    y1 = min(H, int(math.ceil(max(p[1] for p in points))))
    for yy in range(y0, y1):
        yc = yy + 0.5
        xs = []
        for (ax, ay, bx, by) in edges:
            if (ay <= yc < by) or (by <= yc < ay):
                t = (yc - ay) / (by - ay)
                xs.append(ax + t * (bx - ax))
        xs.sort()
        for k in range(0, len(xs) - 1, 2):
            xa = max(0, int(math.ceil(xs[k])))
            xb = min(W, int(math.floor(xs[k + 1])))
            if xb > xa:
                fill(xa, yy, xb - xa, 1, c)


def vgrad(x, y, w, h, c0, c1):
    """Vertical gradient in h strips."""
    for i in range(h):
        t = i / max(1, h - 1)
        c = (int(c0[0] + (c1[0] - c0[0]) * t),
             int(c0[1] + (c1[1] - c0[1]) * t),
             int(c0[2] + (c1[2] - c0[2]) * t))
        fill(x, y + i, w, 1, c)


def blend(dst, src, a):
    """Blend src colour over dst colour, a in 0..255."""
    if a <= 0:
        return dst
    if a >= 255:
        return src
    return (dst[0] + (src[0] - dst[0]) * a // 255,
            dst[1] + (src[1] - dst[1]) * a // 255,
            dst[2] + (src[2] - dst[2]) * a // 255)


# ---------------------------------------------------------------- TTF font

def _flatten_contour(cont):
    """Expand a TrueType contour (quadratic outlines) to a polygon."""
    if not cont:
        return []
    pts = []
    n = len(cont)
    for i in range(n):
        x, y, on = cont[i]
        pts.append((x, y, on))
        if not on:
            nx, ny, non = cont[(i + 1) % n]
            if not non:
                pts.append(((x + nx) / 2.0, (y + ny) / 2.0, True))
    si = 0
    while si < len(pts) and not pts[si][2]:
        si += 1
    if si >= len(pts):
        return []
    pts = pts[si:] + pts[:si]
    out = [(pts[0][0], pts[0][1])]
    cx, cy = pts[0][0], pts[0][1]
    i = 1
    while i < len(pts):
        x, y, on = pts[i]
        if on:
            out.append((x, y))
            cx, cy = x, y
            i += 1
        else:
            nx, ny, _ = pts[(i + 1) % len(pts)]
            for t in range(1, 9):
                tt = t / 8.0
                u = 1.0 - tt
                out.append((u * u * cx + 2 * u * tt * x + tt * tt * nx,
                            u * u * cy + 2 * u * tt * y + tt * tt * ny))
            cx, cy = nx, ny
            i += 2
    return out


class TTFont:
    """Minimal TrueType reader: cmap fmt4, simple + composite glyf."""

    def __init__(self, path):
        d = open(path, 'rb').read()
        self.d = d
        ntab = struct.unpack('>H', d[4:6])[0]
        tables = {}
        for i in range(ntab):
            off = 12 + i * 16
            tag = d[off:off + 4].decode('latin1')
            toff, tlen = struct.unpack('>II', d[off + 8:off + 16])
            tables[tag] = (toff, tlen)
        self.tables = tables
        head = tables['head'][0]
        self.upm = struct.unpack('>H', d[head + 18:head + 20])[0]
        self.locfmt = struct.unpack('>h', d[head + 50:head + 52])[0]
        maxp = tables['maxp'][0]
        self.nglyphs = struct.unpack('>H', d[maxp + 4:maxp + 6])[0]
        hhea = tables['hhea'][0]
        self.asc = struct.unpack('>h', d[hhea + 4:hhea + 6])[0]
        self.desc = struct.unpack('>h', d[hhea + 6:hhea + 8])[0]
        self.nhm = struct.unpack('>H', d[hhea + 34:hhea + 36])[0]
        self.cmap = {}
        cmap = tables['cmap'][0]
        nsub = struct.unpack('>H', d[cmap + 2:cmap + 4])[0]
        sub = None
        for i in range(nsub):
            plat, enc, so = struct.unpack('>HHI', d[cmap + 4 + i * 8:cmap + 12 + i * 8])
            if (plat, enc) in ((3, 1), (0, 3), (0, 4), (3, 10)):
                sub = cmap + so
                break
        if sub is None:
            sub = cmap + struct.unpack('>I', d[cmap + 8:cmap + 12])[0]
        fmt = struct.unpack('>H', d[sub:sub + 2])[0]
        if fmt == 4:
            seg = struct.unpack('>H', d[sub + 6:sub + 8])[0] // 2
            end_off = sub + 14
            start_off = end_off + 2 * seg + 2
            delta_off = start_off + 2 * seg
            range_off = delta_off + 2 * seg
            for i in range(seg):
                end = struct.unpack('>H', d[end_off + 2 * i:end_off + 2 * i + 2])[0]
                start = struct.unpack('>H', d[start_off + 2 * i:start_off + 2 * i + 2])[0]
                delta = struct.unpack('>h', d[delta_off + 2 * i:delta_off + 2 * i + 2])[0]
                ro = struct.unpack('>H', d[range_off + 2 * i:range_off + 2 * i + 2])[0]
                if end == 0xFFFF and start == 0xFFFF:
                    continue
                for cp in range(start, end + 1):
                    if ro == 0:
                        gid = (cp + delta) % 65536
                    else:
                        addr = range_off + 2 * i + ro + 2 * (cp - start)
                        gid = struct.unpack('>H', d[addr:addr + 2])[0]
                        if gid:
                            gid = (gid + delta) % 65536
                    if gid:
                        self.cmap[cp] = gid
        hmtx = tables['hmtx'][0]
        self.adv = []
        for i in range(self.nglyphs):
            if i < self.nhm:
                a = struct.unpack('>H', d[hmtx + 4 * i:hmtx + 4 * i + 2])[0]
            else:
                a = self.adv[-1] if self.adv else 0
            self.adv.append(a)
        self._glyph_cache = {}
        self._bmp_cache = {}

    def _glyph_points(self, gid):
        if gid in self._glyph_cache:
            return self._glyph_cache[gid]
        d = self.d
        loca_off = self.tables['loca'][0]
        glyf_off = self.tables['glyf'][0]
        if self.locfmt == 0:
            g0 = struct.unpack('>H', d[loca_off + 2 * gid:loca_off + 2 * gid + 2])[0] * 2
            g1 = struct.unpack('>H', d[loca_off + 2 * gid + 2:loca_off + 2 * gid + 4])[0] * 2
        else:
            g0 = struct.unpack('>I', d[loca_off + 4 * gid:loca_off + 4 * gid + 4])[0]
            g1 = struct.unpack('>I', d[loca_off + 4 * gid + 4:loca_off + 4 * gid + 8])[0]
        if g0 == g1:
            self._glyph_cache[gid] = []
            return []
        o = glyf_off + g0
        ncont = struct.unpack('>h', d[o:o + 2])[0]
        if ncont < 0:
            contours = []
            p = o + 10
            while True:
                flags, cgid = struct.unpack('>HH', d[p:p + 4])
                p += 4
                if flags & 0x0001:
                    ax, ay = struct.unpack('>hh', d[p:p + 4])
                    p += 4
                else:
                    ax, ay = struct.unpack('>bb', d[p:p + 2])
                    p += 2
                sx = sy = 1.0
                x01 = y10 = 0.0
                if flags & 0x0008:
                    s = struct.unpack('>h', d[p:p + 2])[0] / 16384.0
                    p += 2
                    sx = sy = s
                elif flags & 0x0040:
                    sx = struct.unpack('>h', d[p:p + 2])[0] / 16384.0
                    p += 2
                    sy = struct.unpack('>h', d[p:p + 2])[0] / 16384.0
                    p += 2
                elif flags & 0x0080:
                    sx = struct.unpack('>h', d[p:p + 2])[0] / 16384.0
                    p += 2
                    x01 = struct.unpack('>h', d[p:p + 2])[0] / 16384.0
                    p += 2
                    y10 = struct.unpack('>h', d[p:p + 2])[0] / 16384.0
                    p += 2
                for cont in self._glyph_points(cgid):
                    nc = []
                    for (x, y, on) in cont:
                        nc.append((x * sx + y * x01 + ax,
                                   x * y10 + y * sy + ay, on))
                    contours.append(nc)
                if not (flags & 0x0020):
                    break
            self._glyph_cache[gid] = contours
            return contours
        ends = [struct.unpack('>H', d[o + 10 + 2 * i:o + 12 + 2 * i])[0]
                for i in range(ncont)]
        npts = ends[-1] + 1 if ends else 0
        ilen = struct.unpack('>H', d[o + 10 + 2 * ncont:o + 12 + 2 * ncont])[0]
        p = o + 12 + 2 * ncont + ilen
        flags = []
        while len(flags) < npts:
            f = d[p]
            p += 1
            flags.append(f)
            if f & 0x08:
                rep = d[p]
                p += 1
                flags.extend([f] * rep)
        xs = []
        x = 0
        for f in flags:
            if f & 0x02:
                dx = d[p]
                p += 1
                if not (f & 0x10):
                    dx = -dx
            elif f & 0x10:
                dx = 0
            else:
                dx = struct.unpack('>h', d[p:p + 2])[0]
                p += 2
            x += dx
            xs.append(x)
        ys = []
        y = 0
        for f in flags:
            if f & 0x04:
                dy = d[p]
                p += 1
                if not (f & 0x20):
                    dy = -dy
            elif f & 0x20:
                dy = 0
            else:
                dy = struct.unpack('>h', d[p:p + 2])[0]
                p += 2
            y += dy
            ys.append(y)
        contours = []
        start = 0
        for e in ends:
            contours.append([(xs[i], ys[i], bool(flags[i] & 0x01))
                             for i in range(start, e + 1)])
            start = e + 1
        self._glyph_cache[gid] = contours
        return contours

    def _raster(self, gid, px):
        """Return (w, h, xoff, yoff, alpha bytes) for glyph at pixel size px."""
        key = (gid, px)
        if key in self._bmp_cache:
            return self._bmp_cache[key]
        contours = self._glyph_points(gid)
        scale = px / self.upm
        polys = []
        for cont in contours:
            poly = _flatten_contour(cont)
            if len(poly) >= 3:
                polys.append([(x * scale, -y * scale) for (x, y) in poly])
        if not polys:
            self._bmp_cache[key] = (0, 0, 0, 0, b'')
            return (0, 0, 0, 0, b'')
        allx = [p[0] for poly in polys for p in poly]
        ally = [p[1] for poly in polys for p in poly]
        x0 = math.floor(min(allx))
        x1 = math.ceil(max(allx))
        y0 = math.floor(min(ally))
        y1 = math.ceil(max(ally))
        w = max(1, x1 - x0)
        h = max(1, y1 - y0)
        SS = 2
        sw = w * SS
        sh = h * SS
        cov = bytearray(sw * sh)
        # Even-odd fill over ALL contours at once: collect every edge first,
        # then pair crossings globally per scanline. Pairing per contour
        # filled glyph holes (O/D/P/B/R/A/a/b/d/e/g/o/p/q/0/4/6/8/9/%):
        # a hole contour's crossings were paired with each other instead
        # of with the outer contour's, so the hole got painted solid.
        edges = []
        for poly in polys:
            n = len(poly)
            for i in range(n):
                ax, ay = poly[i]
                bx, by = poly[(i + 1) % n]
                if ay != by:
                    edges.append((ax, ay, bx, by))
        for sy in range(sh):
            yc = y0 + (sy + 0.5) / SS
            xs = []
            for (ax, ay, bx, by) in edges:
                if (ay <= yc < by) or (by <= yc < ay):
                    t = (yc - ay) / (by - ay)
                    xs.append(ax + t * (bx - ax))
            xs.sort()
            for k in range(0, len(xs) - 1, 2):
                sxa = max(0, int(math.ceil((xs[k] - x0) * SS)))
                sxb = min(sw, int(math.floor((xs[k + 1] - x0) * SS)))
                base = sy * sw
                for sx in range(sxa, sxb):
                    cov[base + sx] = 1
        out = bytearray(w * h)
        for yy in range(h):
            for xx in range(w):
                s = 0
                for dy in range(SS):
                    b = (yy * SS + dy) * sw + xx * SS
                    s += cov[b] + cov[b + 1]
                out[yy * w + xx] = (s * 255) // 4
        res = (w, h, x0, y0, bytes(out))
        self._bmp_cache[key] = res
        return res

    def advance(self, ch, px):
        gid = self.cmap.get(ord(ch), 0)
        return self.adv[gid] * px / self.upm if gid < len(self.adv) else 0

    def text_width(self, s, px):
        return sum(self.advance(ch, px) for ch in s)

    def draw(self, s, px, x, ybase, color):
        """Draw string s at pixel size px; (x, ybase) = left, baseline."""
        pen = x
        for ch in s:
            if ch == ' ':
                pen += self.advance(' ', px)
                continue
            gid = self.cmap.get(ord(ch), 0)
            if gid == 0:
                pen += self.advance(ch, px)
                continue
            w, h, x0, y0, data = self._raster(gid, px)
            dx = int(round(pen)) + x0
            dy = int(round(ybase)) + y0
            for yy in range(h):
                row = yy * w
                for xx in range(w):
                    a = data[row + xx]
                    if a:
                        px2, py2 = dx + xx, dy + yy
                        if 0 <= px2 < W and 0 <= py2 < H:
                            o = (py2 * W + px2) * 3
                            old = (buf[o], buf[o + 1], buf[o + 2])
                            nc = blend(old, color, a)
                            buf[o] = nc[0]
                            buf[o + 1] = nc[1]
                            buf[o + 2] = nc[2]
            pen += self.advance(ch, px)
        return pen


_HERE = os.path.dirname(os.path.abspath(__file__))
SERIF = TTFont(os.path.join(_HERE, 'fonts', 'LiberationSerif-Regular.ttf'))
SERIFB = TTFont(os.path.join(_HERE, 'fonts', 'LiberationSerif-Bold.ttf'))
SANS = TTFont(os.path.join(_HERE, 'fonts', 'LiberationSans-Regular.ttf'))
SANSB = TTFont(os.path.join(_HERE, 'fonts', 'LiberationSans-Bold.ttf'))


def tw(font, px, s):
    return font.text_width(s, px)


def txt(font, px, x, y, s, color=INK, align='l'):
    if align == 'c':
        x -= tw(font, px, s) / 2
    elif align == 'r':
        x -= tw(font, px, s)
    return font.draw(s, px, x, y, color)


def wrap(font, px, s, maxw):
    words = s.split(' ')
    lines = []
    cur = ''
    for wrd in words:
        trial = (cur + ' ' + wrd).strip()
        if tw(font, px, trial) <= maxw or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = wrd
    if cur:
        lines.append(cur)
    return lines


def para(font, px, x, y, s, maxw, color=INK, leading=None):
    if leading is None:
        leading = int(px * 1.18)
    for ln in wrap(font, px, s, maxw):
        txt(font, px, x, y, ln, color)
        y += leading
    return y


# ---------------------------------------------------------------- scenes

def _sky(x, y, w, h, c0, c1):
    vgrad(x, y, w, h, c0, c1)


def scene_kyiv(x, y, w, h):
    _sky(x, y, w, h, (16, 22, 44), (52, 44, 66))
    circle(x + int(w * 0.78), y + int(h * 0.20), max(4, h // 14), (232, 220, 180))
    # distant fires
    for fx, fw in ((0.12, 0.16), (0.42, 0.12), (0.66, 0.18)):
        bx = x + int(w * fx)
        by = y + int(h * 0.72)
        polyfill([(bx, by), (bx + int(fw * w * 0.5), by - int(h * 0.34)),
                  (bx + int(fw * w), by)], (214, 110, 30))
        polyfill([(bx + int(fw * w * 0.25), by),
                  (bx + int(fw * w * 0.5), by - int(h * 0.22)),
                  (bx + int(fw * w * 0.75), by)], (242, 180, 60))
    # buildings
    fill(x, y + int(h * 0.55), w, int(h * 0.45), (18, 20, 34))
    for bx, bw, bh in ((0.02, 0.16, 0.30), (0.22, 0.12, 0.38), (0.38, 0.18, 0.26),
                       (0.60, 0.14, 0.34), (0.78, 0.18, 0.28)):
        fill(x + int(w * bx), y + int(h * (0.98 - bh)), int(w * bw), int(h * bh), (10, 12, 24))
        for wy in range(3):
            for wx in range(int(bw * w) // 12):
                if (wx + wy) % 3 == 0:
                    fill(x + int(w * bx) + 3 + wx * 12, y + int(h * (0.98 - bh)) + 5 + wy * 9, 3, 4, (240, 200, 90))
    # church dome
    cx = x + int(w * 0.52)
    cy = y + int(h * 0.62)
    fill(cx - 2, cy - int(h * 0.30), 4, int(h * 0.30), (120, 120, 130))
    circle(cx, cy - int(h * 0.30), max(5, h // 12), (198, 148, 32))
    # smoke
    for i in range(5):
        circle(x + int(w * (0.20 + i * 0.03)), y + int(h * (0.30 - i * 0.04)),
               max(3, h // 16 - i), (120, 118, 128))


def scene_hormuz(x, y, w, h):
    _sky(x, y, w, h, (30, 42, 66), (120, 90, 70))
    circle(x + int(w * 0.82), y + int(h * 0.18), max(4, h // 16), (240, 228, 200))
    fill(x, y + int(h * 0.58), w, int(h * 0.42), (16, 34, 56))
    for i in range(6):
        line(x, y + int(h * (0.62 + i * 0.06)), x + w, y + int(h * (0.60 + i * 0.06)), (40, 70, 100))
    # tankers
    for tx, tw in ((0.06, 0.26), (0.38, 0.24), (0.68, 0.22)):
        bx = x + int(w * tx)
        by = y + int(h * 0.52)
        bw = int(w * tw)
        polyfill([(bx, by), (bx + bw, by), (bx + bw - 6, by + 8), (bx + 6, by + 8)], (8, 10, 18))
        fill(bx + int(bw * 0.55), by - 12, 10, 12, (8, 10, 18))
        fill(bx + int(bw * 0.55) + 3, by - 18, 3, 6, (8, 10, 18))
    # explosions, star scaled to the scene (old ±16px star poked past the
    # scene top at the new 34px scene height).
    for ex in (0.20, 0.50, 0.79):
        exx = x + int(w * ex)
        eyy = y + int(h * 0.44)
        polyfill([(exx, eyy - 12), (exx + 5, eyy - 3), (exx + 12, eyy - 6),
                  (exx + 6, eyy + 2), (exx + 9, eyy + 9), (exx, eyy + 5),
                  (exx - 9, eyy + 9), (exx - 6, eyy + 2), (exx - 12, eyy - 6),
                  (exx - 5, eyy - 3)], (242, 150, 40))
        circle(exx, eyy, 4, (250, 210, 90))


def scene_kospi(x, y, w, h):
    fill(x, y, w, h, (248, 246, 240))
    # gridlines
    for i in range(1, 4):
        gy = y + int(h * i / 4)
        line(x + 6, gy, x + w - 6, gy, (220, 216, 206))
    pts = [(0.04, 0.22), (0.16, 0.14), (0.30, 0.10), (0.44, 0.30),
           (0.58, 0.44), (0.72, 0.62), (0.86, 0.74), (0.96, 0.82)]
    prev = None
    for (fx, fy) in pts:
        px = x + int(w * fx)
        py = y + int(h * fy)
        if prev:
            line(prev[0], prev[1], px, py, RED)
            line(prev[0], prev[1] + 1, px, py + 1, RED)
        circle(px, py, 3, RED)
        prev = (px, py)
    txt(SANSB, 10, x + w - 6, y + 13, "5,682", RED, 'r')
    txt(SANSB, 10, x + w - 6, y + h - 12, "5,241", RED, 'r')
    txt(SANSB, 9, x + 6, y + h - 6, "OPEN 5,619", SOFT)


def scene_openai(x, y, w, h):
    _sky(x, y, w, h, (20, 24, 40), (40, 36, 60))
    # big screen with falling chart
    fill(x + int(w * 0.10), y + int(h * 0.14), int(w * 0.80), int(h * 0.56), (8, 10, 18))
    rect(x + int(w * 0.10), y + int(h * 0.14), int(w * 0.80), int(h * 0.56), (90, 100, 130), 2)
    pts = [(0.16, 0.30), (0.30, 0.26), (0.44, 0.34), (0.58, 0.48), (0.72, 0.58), (0.84, 0.62)]
    prev = None
    for (fx, fy) in pts:
        px = x + int(w * fx)
        py = y + int(h * fy)
        if prev:
            line(prev[0], prev[1], px, py, (240, 80, 70))
        prev = (px, py)
    txt(SANSB, 10, x + int(w * 0.68), y + 15, "$50bn", (240, 220, 180))
    # desk + figure silhouette
    fill(x, y + int(h * 0.78), w, int(h * 0.22), (14, 16, 28))
    circle(x + int(w * 0.50), y + int(h * 0.74), 6, (200, 190, 170))
    polyfill([(x + int(w * 0.44), y + h), (x + int(w * 0.46), y + int(h * 0.80)),
              (x + int(w * 0.54), y + int(h * 0.80)), (x + int(w * 0.56), y + h)], (60, 60, 78))


def scene_rbi(x, y, w, h):
    _sky(x, y, w, h, (170, 205, 230), (235, 228, 200))
    # Mumbai skyline
    fill(x, y + int(h * 0.62), w, int(h * 0.38), (70, 80, 100))
    for bx, bw, bh in ((0.00, 0.14, 0.22), (0.16, 0.10, 0.30), (0.28, 0.16, 0.20),
                       (0.46, 0.12, 0.34), (0.60, 0.14, 0.24), (0.76, 0.12, 0.30),
                       (0.88, 0.12, 0.18)):
        fill(x + int(w * bx), y + int(h * (1.0 - bh)), int(w * bw), int(h * bh), (44, 52, 70))
    # gauge
    cx = x + int(w * 0.50)
    cy = y + int(h * 0.52)
    r = int(h * 0.30)
    for a in range(180, 361, 6):
        rad = math.radians(a)
        x1 = cx + int(r * math.cos(rad))
        y1 = cy - int(r * math.sin(rad))
        x2 = cx + int((r - 7) * math.cos(rad))
        y2 = cy - int((r - 7) * math.sin(rad))
        col = GREEN if a < 270 else (GOLD if a < 315 else RED)
        line(x1, y1, x2, y2, col)
    na = math.radians(320)
    line(cx, cy, cx + int((r - 2) * math.cos(na)), cy - int((r - 2) * math.sin(na)), INK)
    circle(cx, cy, 4, INK)
    txt(SANSB, 11, cx, cy + int(h * 0.16), "6.00%", INK, 'c')


def scene_jobs(x, y, w, h):
    fill(x, y, w, h, (240, 238, 230))
    # bars: Oct +144 green up, Nov -6 red down. Axis at 0.58h; all three
    # labels share one baseline below it (y+h-2) so none is struck by
    # the axis line -- old layout put "-6k"/"OCT"/"NOV" on the axis.
    base = y + int(h * 0.58)
    bw = int(w * 0.20)
    bx1 = x + int(w * 0.20)
    bx2 = x + int(w * 0.58)
    fill(bx1, base - int(h * 0.28), bw, int(h * 0.28), GREEN)
    fill(bx2, base, bw, int(h * 0.10), RED)
    hline(bx1 - 8, base, int(w * 0.72), INK, 2)
    txt(SANSB, 10, bx1 + bw + 4, base - 5, "+144k", GREEN)
    txt(SANSB, 10, bx2 + bw + 4, y + h - 2, "-6k", RED)
    txt(SANSB, 9, bx1 + bw // 2, y + h - 2, "OCT", SOFT, 'c')
    txt(SANSB, 9, bx2 + bw // 2, y + h - 2, "NOV", SOFT, 'c')
    # factory silhouette top-right
    fx = x + int(w * 0.78)
    fill(fx, y + int(h * 0.30), 4, int(h * 0.25), (90, 90, 96))
    polyfill([(fx + 4, y + int(h * 0.34)), (fx + 22, y + int(h * 0.34)),
              (fx + 22, y + int(h * 0.55)), (fx + 4, y + int(h * 0.55))], (90, 90, 96))


def scene_sarov(x, y, w, h):
    _sky(x, y, w, h, (14, 18, 32), (60, 50, 60))
    # explosion glow, radii scaled to the scene so it cannot bleed past
    # the scene rect onto the kicker line (old r=26 bled 8px over it).
    gx = x + int(w * 0.62)
    gy = y + int(h * 0.55)
    for r, c in ((int(h * 0.33), (120, 60, 30)), (int(h * 0.23), (200, 100, 40)),
                 (int(h * 0.13), (250, 190, 80))):
        circle(gx, gy, r, c)
    # pines
    for tx in (0.08, 0.20, 0.86):
        bx = x + int(w * tx)
        by = y + int(h * 0.92)
        polyfill([(bx, by - int(h * 0.42)), (bx - 9, by), (bx + 9, by)], (12, 26, 16))
        polyfill([(bx, by - int(h * 0.30)), (bx - 7, by - int(h * 0.10)),
                  (bx + 7, by - int(h * 0.10))], (16, 34, 20))
    # fence + warning triangle
    for fx in range(0, w, 14):
        vline(x + fx, y + int(h * 0.78), int(h * 0.14), (120, 120, 124), 1)
    hline(x, y + int(h * 0.80), w, (120, 120, 124), 1)
    hline(x, y + int(h * 0.88), w, (120, 120, 124), 1)
    tx = x + int(w * 0.38)
    ty = y + int(h * 0.66)
    polyfill([(tx, ty - 12), (tx + 12, ty + 8), (tx - 12, ty + 8)], (240, 200, 40))
    rect(tx - 12, ty - 12, 24, 20, INK, 1)
    txt(SANSB, 10, tx, ty + 6, "!", INK, 'c')


def scene_kim(x, y, w, h):
    _sky(x, y, w, h, (250, 190, 120), (240, 150, 140))
    circle(x + int(w * 0.72), y + int(h * 0.26), max(5, h // 12), (250, 120, 60))
    # mountains
    polyfill([(x, y + h), (x + int(w * 0.25), y + int(h * 0.45)),
              (x + int(w * 0.50), y + h)], (90, 80, 110))
    polyfill([(x + int(w * 0.40), y + h), (x + int(w * 0.68), y + int(h * 0.52)),
              (x + w, y + h)], (70, 62, 92))
    # bridge + train
    by = y + int(h * 0.72)
    hline(x, by, w, (60, 50, 60), 3)
    for bx in range(0, w, 18):
        vline(x + bx, by, int(h * 0.16), (60, 50, 60), 2)
    tx = x + int(w * 0.08)
    fill(tx, by - 14, int(w * 0.62), 14, (24, 24, 34))
    for i in range(6):
        fill(tx + 6 + i * int(w * 0.10), by - 11, int(w * 0.06), 8, (250, 220, 140))
    circle(tx + int(w * 0.62) + 4, by - 4, 4, (24, 24, 34))


def scene_gonzalez(x, y, w, h):
    _sky(x, y, w, h, (200, 220, 235), (240, 232, 210))
    # terminal
    fill(x, y + int(h * 0.42), w, int(h * 0.30), (120, 128, 140))
    for i in range(7):
        fill(x + 6 + i * int(w * 0.14), y + int(h * 0.48), int(w * 0.09), int(h * 0.16), (40, 60, 90))
    # flag bands
    fy = y + int(h * 0.16)
    fill(x + int(w * 0.06), fy, int(w * 0.30), 5, (250, 200, 40))
    fill(x + int(w * 0.06), fy + 5, int(w * 0.30), 5, (30, 80, 180))
    fill(x + int(w * 0.06), fy + 10, int(w * 0.30), 5, (200, 40, 40))
    # crowd, compressed to stay inside the scene (old rows bled past the
    # scene bottom onto the kicker line).
    for i in range(14):
        cx = x + int(w * (0.06 + i * 0.065))
        cy = y + int(h * (0.68 + (i % 3) * 0.04))
        circle(cx, cy, 3, (30, 30, 40))
        fill(cx - 3, cy + 3, 6, 4, (30 + (i * 13) % 90, 40 + (i * 29) % 80, 90))
    # plane tail
    polyfill([(x + int(w * 0.86), y + int(h * 0.30)), (x + int(w * 0.98), y + int(h * 0.30)),
              (x + int(w * 0.94), y + int(h * 0.52)), (x + int(w * 0.86), y + int(h * 0.52))],
             (200, 40, 40))


def scene_forthood(x, y, w, h):
    _sky(x, y, w, h, (190, 205, 225), (235, 230, 215))
    # US flag
    fx = x + int(w * 0.08)
    fy = y + int(h * 0.14)
    fw = int(w * 0.44)
    fh = int(h * 0.30)
    for i in range(7):
        fill(fx, fy + i * (fh // 7), fw, fh // 7 + 1,
             (178, 34, 52) if i % 2 == 0 else (245, 245, 240))
    fill(fx, fy, fw // 2, (fh // 7) * 4, (28, 48, 100))
    for r in range(2):
        for c in range(4):
            circle(fx + 4 + c * 8, fy + 1 + r * 3, 1, (245, 245, 240))
    # courthouse columns
    cx = x + int(w * 0.62)
    for i in range(3):
        colx = cx + i * int(w * 0.12)
        fill(colx, y + int(h * 0.52), 8, int(h * 0.34), (200, 196, 184))
        fill(colx - 3, y + int(h * 0.48), 14, 5, (200, 196, 184))
    fill(cx - 8, y + int(h * 0.44), int(w * 0.40), 6, (170, 164, 150))
    fill(cx - 8, y + int(h * 0.82), int(w * 0.40), 5, (170, 164, 150))


def scene_gaza(x, y, w, h):
    _sky(x, y, w, h, (60, 66, 78), (110, 110, 118))
    # storm clouds, sized to stay inside the scene (old r=16-20 bled
    # 16px past the scene top into the card row above).
    for cx, cy, cr in ((0.22, 0.30, 8), (0.45, 0.32, 9), (0.72, 0.30, 8)):
        circle(x + int(w * cx), y + int(h * cy), cr, (52, 56, 66))
        circle(x + int(w * cx) + cr, y + int(h * cy) + 4, cr - 4, (52, 56, 66))
    # rain, clamped so no drop crosses the scene bottom
    for i in range(26):
        rx = x + (i * 37) % w
        ry = y + int(h * 0.28) + (i * 23) % int(h * 0.30)
        line(rx, ry, rx - 3, ry + 12, (180, 190, 205))
    # tents
    for tx, tw in ((0.06, 0.26), (0.36, 0.26), (0.66, 0.26)):
        bx = x + int(w * tx)
        by = y + int(h * 0.86)
        bw = int(w * tw)
        polyfill([(bx, by), (bx + bw // 2, by - int(h * 0.26)), (bx + bw, by)],
                 (225, 222, 210))
        polyfill([(bx + bw // 2 - 6, by), (bx + bw // 2, by - 12),
                  (bx + bw // 2 + 6, by)], (90, 80, 70))
        line(bx + bw // 2, by - int(h * 0.26), bx + bw // 2, by - int(h * 0.26) - 8, (60, 60, 70))
    # puddle
    fill(x + int(w * 0.10), y + int(h * 0.90), int(w * 0.80), 3, (90, 120, 150))


def scene_chess(x, y, w, h):
    # board, top-down, full scene height (old h//8 rows left a 6px paper
    # band at the bottom) and pieces sized to the 30px scene so none
    # bleeds past the scene rect.
    rh = h / 8
    for r in range(8):
        for c in range(8):
            col = (240, 232, 214) if (r + c) % 2 == 0 else (60, 48, 40)
            x0 = int(x + c * w / 8)
            x1 = int(x + (c + 1) * w / 8)
            y0 = int(y + r * rh)
            y1 = int(y + (r + 1) * rh)
            fill(x0, y0, x1 - x0, y1 - y0, col)
    # pieces: white king + queen, black king + queen
    def piece(cx, cy, col, crown):
        circle(cx, cy, 5, col)
        circle(cx, cy - 4, 3, col)
        if crown:
            polyfill([(cx - 2, cy - 5), (cx, cy - 8), (cx + 2, cy - 5)], col)
    piece(int(x + 3.5 * w / 8), int(y + 6.5 * rh), (250, 248, 240), True)
    piece(int(x + 4.5 * w / 8), int(y + 2.5 * rh), (20, 16, 14), True)
    piece(int(x + 5.5 * w / 8), int(y + 5.5 * rh), (250, 248, 240), False)
    piece(int(x + 2.5 * w / 8), int(y + 3.5 * rh), (20, 16, 14), False)


def scene_football(x, y, w, h):
    # night stadium
    _sky(x, y, w, h, (16, 26, 48), (40, 60, 90))
    for lx in (0.08, 0.86):
        fill(x + int(w * lx), y + int(h * 0.10), 4, int(h * 0.34), (200, 200, 210))
        circle(x + int(w * lx) + 2, y + int(h * 0.20), 5, (255, 250, 220))
    # pitch
    fill(x, y + int(h * 0.52), w, int(h * 0.48), (38, 120, 60))
    for i in range(5):
        fill(x, y + int(h * (0.52 + i * 0.096)), w, int(h * 0.048), (44, 132, 68))
    line(x + int(w * 0.50), y + int(h * 0.52), x + int(w * 0.50), y + h, (245, 245, 240))
    circle(x + int(w * 0.50), y + int(h * 0.73), 7, (245, 245, 240), filled=False)
    # ball
    circle(x + int(w * 0.50), y + int(h * 0.70), 6, (250, 250, 245))
    circle(x + int(w * 0.50), y + int(h * 0.70), 2, INK)


SCENES = {
    'kyiv': scene_kyiv, 'hormuz': scene_hormuz, 'kospi': scene_kospi,
    'openai': scene_openai, 'rbi': scene_rbi, 'jobs': scene_jobs,
    'sarov': scene_sarov, 'kim': scene_kim, 'gonzalez': scene_gonzalez,
    'forthood': scene_forthood, 'gaza': scene_gaza, 'chess': scene_chess,
    'football': scene_football,
}


# ---------------------------------------------------------------- world map

MAP_LAND = [
    [(0.03, 0.20), (0.08, 0.08), (0.16, 0.06), (0.24, 0.10), (0.27, 0.20),
     (0.21, 0.27), (0.17, 0.38), (0.12, 0.36), (0.06, 0.28)],          # N America
    [(0.20, 0.43), (0.27, 0.40), (0.30, 0.50), (0.26, 0.63), (0.22, 0.55)],  # S America
    [(0.45, 0.13), (0.51, 0.09), (0.56, 0.15), (0.53, 0.22), (0.47, 0.20)],  # Europe
    [(0.46, 0.30), (0.54, 0.28), (0.58, 0.37), (0.55, 0.48), (0.50, 0.50),
     (0.47, 0.40)],                                                       # Africa
    [(0.56, 0.07), (0.72, 0.05), (0.86, 0.09), (0.93, 0.17), (0.87, 0.26),
     (0.77, 0.30), (0.66, 0.26), (0.58, 0.19)],                          # Asia
    [(0.80, 0.47), (0.88, 0.45), (0.92, 0.51), (0.87, 0.56), (0.80, 0.54)],  # Australia
]


def draw_map(x, y, w, h, pins):
    fill(x, y, w, h, NAVY)
    for cont in MAP_LAND:
        pts = [(x + int(fx * w), y + int(fy * h)) for (fx, fy) in cont]
        polyfill(pts, LAND)
    # SE Asia dots
    for (fx, fy) in ((0.76, 0.36), (0.79, 0.39), (0.82, 0.34)):
        circle(x + int(fx * w), y + int(fy * h), 3, LAND)
    # graticule
    for i in range(1, 4):
        vline(x + int(w * i / 4), y, h, (52, 62, 86), 1)
    for i in range(1, 3):
        hline(x, y + int(h * i / 3), w, (52, 62, 86), 1)
    for (fx, fy, num) in pins:
        px = x + int(fx * w)
        py = y + int(fy * h)
        circle(px, py, 8, RED)
        circle(px, py, 8, (245, 245, 240), filled=False)
        txt(SANSB, 8, px, py + 3, str(num), (245, 245, 240), 'c')

# ================= CHUNK 3: STORY DATA =================
# Every number verified to a source (see SOURCES.md). Status:
# OFFICIAL = primary source (KRX, BLS, RBI, FIDE, Premier League)
# CONFIRMED = Reuters / AP / Yonhap
# REPORTED = single wire / named outlet, not independently confirmed
# CLAIM = asserted by one party, explicitly unverified

HEROES = [
 dict(n=1, place="KYIV", region="RUSSIA-UKRAINE", field="WAR", badge="14 DEAD",
      status="CONFIRMED", src="Kyiv Prosecutor \u00b7 Reuters",
      title="Kyiv mourns its dead",
      body="Day of mourning on Friday as prosecutors put the toll of the 2\u20133 Dec strikes at 14 killed and 88 hurt; the German embassy was damaged.",
      why="WHY IT MATTERS: Three days of daytime strikes \u2014 Moscow\u2019s winter campaign.",
      scene=scene_kyiv),
 dict(n=2, place="STRAIT OF HORMUZ", region="MIDDLE EAST", field="ENERGY", badge="3 TANKERS \u00b7 CLAIM",
      status="CLAIM", src="Reuters \u00b7 Xinhua",
      title="Iran claims 3 tankers hit mines",
      body="Guards say three tankers struck mines overnight and caught fire; no ship named, Reuters could not verify. CENTCOM says lanes are clear.",
      why="WHY IT MATTERS: The claim alone, twice in four days, pressures the busiest oil lane.",
      scene=scene_hormuz),
 dict(n=3, place="SEOUL", region="E. ASIA", field="MARKETS", badge="\u22125.01%",
      status="OFFICIAL", src="KRX \u00b7 Yonhap",
      title="KOSPI crashes 5% on AI fears",
      body="Index closes at 5,241.55 after a WSJ report said OpenAI\u2019s revenue trails target by ~20%; Samsung \u22126.07%, SK hynix \u22126.28%.",
      why="WHY IT MATTERS: A six-session rally ends in one afternoon \u2014 the AI trade\u2019s wildest day.",
      scene=scene_kospi),
 dict(n=4, place="SAN FRANCISCO", region="N. AMERICA", field="TECH", badge="\u221220%",
      status="REPORTED", src="Wall Street Journal",
      title="OpenAI trails its own targets",
      body="WSJ: ChatGPT maker ended Nov at ~$50bn annualised revenue, ~20% below its Q4 target, flat since Sept; Nasdaq futures fell 2.3%.",
      why="WHY IT MATTERS: The report that sank Seoul, Tokyo and the Nasdaq overnight.",
      scene=scene_openai),
 dict(n=5, place="MUMBAI", region="SOUTH ASIA", field="ECONOMY", badge="+50 BPS",
      status="OFFICIAL", src="RBI \u00b7 Reuters",
      title="RBI hikes to 6% in jumbo move",
      body="Repo rate up 50bp to 6.00% \u2014 biggest since Sept 2022 \u2014 as Oct inflation hit 6.09%; GDP forecast raised to 7.5%.",
      why="WHY IT MATTERS: Five of six voted for the bigger hike.",
      scene=scene_rbi),
 dict(n=6, place="WASHINGTON", region="N. AMERICA", field="ECONOMY", badge="\u22126,000",
      status="OFFICIAL", src="BLS \u00b7 Reuters",
      title="US sheds jobs in November",
      body="Payrolls fell 6,000 \u2014 first drop of the year \u2014 vs +85,000 expected; jobless eased to 4.0% as 178,000 left the workforce.",
      why="WHY IT MATTERS: Weakest hiring print of 2026.",
      scene=scene_jobs),
 dict(n=7, place="SAROV", region="RUSSIA-UKRAINE", field="DISASTER", badge="5 DEAD",
      status="REPORTED", src="Reuters \u00b7 TASS",
      title="Blast kills 5 at arms centre",
      body="Gunpowder charge self-detonated at a munitions shop in the closed nuclear-weapons city; no radiation, officials say.",
      why="WHY IT MATTERS: The bomb heart, breached from inside.",
      scene=scene_sarov),
 dict(n=8, place="BEIJING", region="E. ASIA", field="DIPLOMACY", badge="1ST IN 40+ YRS",
      status="REPORTED", src="KCNA \u00b7 Reuters",
      title="Kim home after China visit",
      body="Kim Jong Un crossed back at dawn after his first state visit to China in over four decades; ties to a \u201cnew higher stage\u201d.",
      why="WHY IT MATTERS: Beijing\u2019s embrace, 21-gun salute.",
      scene=scene_kim),
 dict(n=9, place="CARACAS", region="LATIN AMERICA", field="POLITICS", badge="27 MONTHS",
      status="CONFIRMED", src="Associated Press",
      title="Gonz\u00e1lez comes home",
      body="Opposition leader Edmundo Gonz\u00e1lez lands at Maiquet\u00eda after 27 months in Spanish exile, greeted by Machado and crowds.",
      why="WHY IT MATTERS: The 67% winner returns home.",
      scene=scene_gonzalez),
 dict(n=10, place="FORT HOOD", region="N. AMERICA", field="JUSTICE", badge="1ST SINCE 1961",
      status="CONFIRMED", src="USA Today \u00b7 AP",
      title="Court clears firing squad",
      body="Supreme Court declines to stop the Dec 5 firing-squad execution of Nidal Hasan, killer of 13 in 2009 \u2014 first since 1961.",
      why="WHY IT MATTERS: 65 years without a military execution.",
      scene=scene_forthood),
 dict(n=11, place="GAZA", region="MIDDLE EAST", field="CLIMATE", badge="20,000 TENTS",
      status="REPORTED", src="WMO \u00b7 Reuters",
      title="Storm drowns Gaza\u2019s tents",
      body="Winter storm floods 20,000 tents at 67 sites, hitting 4,902 families; a boy of five drowned.",
      why="WHY IT MATTERS: Rain on ruins \u2014 49m more face hunger.",
      scene=scene_gaza),
 dict(n=12, place="GENEVA", region="EUROPE", field="SPORT", badge="5\u20133",
      status="OFFICIAL", src="FIDE \u00b7 ChessBase",
      title="Sindarov still leads Gukesh",
      body="Game 8 ends in a 41-move draw in Geneva; the challenger leads the world title match 5\u20133 with six games left. Game 9 today.",
      why="WHY IT MATTERS: The champion gambled 1.c4 \u2014 and lost.",
      scene=scene_chess),
 dict(n=13, place="LONDON", region="EUROPE", field="SPORT", badge="22 GOALS",
      status="OFFICIAL", src="Premier League",
      title="Spurs held as week ends 1\u20131",
      body="Bergvall rescues Tottenham against Fulham to close matchweek 13: 22 goals in 10 games; Newcastle beat Man Utd 2\u20131.",
      why="WHY IT MATTERS: Late goals, settled in stoppage time.",
      scene=scene_football),
]

# Small stories: (n, place, region, field, badge, headline, source, status)
SMALL = [
 (14, "TOKYO", "E. ASIA", "MARKETS", "\u22122.7%", "Nikkei falls below 60,000 as AI sell-off spreads", "Yonhap", "CONFIRMED"),
 (15, "SEOUL", "E. ASIA", "MARKETS", "\u22125.92%", "KOSDAQ sinks 5.92% in the Seoul rout", "KRX", "OFFICIAL"),
 (16, "TOKYO", "E. ASIA", "MARKETS", "\u22127%", "SoftBank tumbles 7% on OpenAI exposure", "WSJ", "REPORTED"),
 (17, "NEW YORK", "N. AMERICA", "MARKETS", "\u22122%", "Nasdaq slides over 2% in Friday tech rout", "WSJ", "REPORTED"),
 (18, "SYDNEY", "OCEANIA", "ECONOMY", "\u221211%", "Bitcoin falls 11% in quantum-security sell-off", "ABC", "REPORTED"),
 (19, "SEOUL", "E. ASIA", "MARKETS", "5 MIN", "Seoul halts program trades for five minutes", "KRX", "OFFICIAL"),
 (20, "CAPE TOWN", "SUB-SAHARAN", "CRIME", "122", "122 bodies found in funeral fraud probe", "Mail & Guardian", "REPORTED"),
 (21, "HORMUZ", "MIDDLE EAST", "ENERGY", "160+", "CENTCOM: 160+ ships turned back at Hormuz", "CENTCOM", "REPORTED"),
 (22, "HORMUZ", "MIDDLE EAST", "ENERGY", "1 SHIP", "LNG tanker Glasgow hit by projectile", "UKMTO", "REPORTED"),
 (23, "KYIV", "RUSSIA-UKRAINE", "WAR", "88", "88 drones fired at Ukraine overnight", "ISW", "REPORTED"),
 (24, "KYIV", "RUSSIA-UKRAINE", "WAR", "1 EMBASSY", "German embassy damaged in Kyiv strike", "AP", "CONFIRMED"),
 (25, "KHARKIV", "RUSSIA-UKRAINE", "WAR", "6 DEAD", "Missile kills 6 at Kharkiv bus station", "AP", "CONFIRMED"),
 (26, "KYIV", "RUSSIA-UKRAINE", "WAR", "33", "UN counts 33 dead in three days of strikes", "UN", "CONFIRMED"),
 (27, "SAROV", "E. EUROPE", "DISASTER", "400 KM", "Sarov: closed city 400km east of Moscow", "Reuters", "CONFIRMED"),
 (28, "MUMBAI", "SOUTH ASIA", "ECONOMY", "6.09%", "India Oct inflation 6.09%, above band", "RBI", "OFFICIAL"),
 (29, "WASHINGTON", "N. AMERICA", "ECONOMY", "+3.0%", "US wages up 3.0% on year", "BLS", "OFFICIAL"),
 (30, "WASHINGTON", "N. AMERICA", "ECONOMY", "\u221278k", "Prior two months revised down 78,000", "BLS", "OFFICIAL"),
 (31, "JOHANNESBURG", "SUB-SAHARAN", "MARKETS", "\u22121%", "Rand slips 1% to 17.44 ahead of US jobs data", "Reuters", "CONFIRMED"),
 (32, "BEIJING", "E. ASIA", "DIPLOMACY", "21-GUN", "Kim given 21-gun salute in Beijing", "KCNA", "REPORTED"),
 (33, "CARACAS", "LATIN AMERICA", "POLITICS", "67%", "Opposition says Gonz\u00e1lez won 67% in 2024", "AP", "CONFIRMED"),
 (34, "LAKE CHAD", "SUB-SAHARAN", "CONFLICT", "3 DEAD", "3 Navy men killed in Lake Chad ISWAP ambush", "Nigerian Navy", "REPORTED"),
 (35, "FORT HOOD", "N. AMERICA", "JUSTICE", "13", "Hasan killed 13, wounded 30+ in 2009", "AP", "CONFIRMED"),
 (36, "DAKAR", "AFRICA", "MIGRATION", "TIKTOK", "TikTok pulls migrant-boat videos after police request", "Senegal Police", "REPORTED"),
 (37, "GAZA", "MIDDLE EAST", "CLIMATE", "AGE 5", "Boy, 5, drowns in Gaza rain pool", "Gaza Govt", "REPORTED"),
 (38, "GAZA", "MIDDLE EAST", "CLIMATE", "4,902", "4,902 families hit at 67 Gaza sites", "Gaza Govt", "REPORTED"),
 (39, "GENEVA", "GLOBAL", "CLIMATE", "~100%", "El Ni\u00f1o near-100% to run past March", "WMO", "OFFICIAL"),
 (40, "GENEVA", "GLOBAL", "CLIMATE", "49m", "El Ni\u00f1o may push 49m into hunger by 2027", "WMO", "OFFICIAL"),
 (41, "GENEVA", "EUROPE", "SPORT", "GAME 9", "Game 9 today: Sindarov has White", "FIDE", "OFFICIAL"),
 (42, "NEWCASTLE", "EUROPE", "SPORT", "19TH", "Newcastle 2\u20131 Man Utd; United 19th", "Premier League", "OFFICIAL"),
 (43, "AUCKLAND", "OCEANIA", "SPORT", "FINAL", "Australia, NZ reach U15 Oceania Cup final", "FIBA", "OFFICIAL"),
 (44, "BUKAVU", "SUB-SAHARAN", "CONFLICT", "DRONES", "Drone war grows in South Kivu despite peace deals", "Africa Wire", "REPORTED"),
 (45, "SINGAPORE", "SE ASIA", "DISASTER", "7", "Jurong Island silo fire sends 7 to hospital", "Business Times", "REPORTED"),
 (46, "MANILA", "SE ASIA", "POLITICS", "TRIAL", "Sara Duterte testifies at her impeachment trial", "GMA News", "REPORTED"),
]

# Stat strip: (big number, superscript story n, label)
STRIP = [
 ("14", "1", "KYIV DEAD"),
 ("\u22125.01%", "3", "KOSPI"),
 ("\u22126,000", "6", "US JOBS"),
 ("+50 BPS", "5", "RBI HIKE"),
 ("122", "20", "BODIES, CAPE TOWN"),
]
# UTC timeline: (time, text)
TIMELINE = [
 ("00:00", "Seoul opens; KOSPI sell-off begins"),
 ("05:43", "KRX triggers 5-min sidecar halt"),
 ("06:03", "M4.0 quake, central Turkey"),
 ("06:30", "KOSPI closes 5,241.55, \u22125.01%"),
 ("13:30", "US jobs: \u22126,000, jobless 4.0%"),
]

# ================= CHUNK 4: LAYOUT (real API) =================
M = 14
WHITE = (255, 255, 255)
LTXT = (200, 205, 225)
SALMON = (255, 120, 90)

# Map pins as fractions of the stylised map in draw_map()
PINS = [(0.52, 0.14, 1), (0.60, 0.24, 2), (0.85, 0.16, 3), (0.68, 0.28, 5),
        (0.58, 0.10, 7), (0.24, 0.44, 9), (0.14, 0.28, 10), (0.48, 0.15, 12),
        (0.52, 0.48, 20), (0.46, 0.33, 36), (0.90, 0.55, 43), (0.77, 0.36, 45),
        (0.80, 0.32, 46)]


def trunc_ell(font, px, s, maxw):
    """Return s if it fits maxw, else s cut + '…' so the RESULT fits maxw.

    (Old _trunc cut to maxw and callers appended '…' after, so the
    ellipsis itself overflowed into the next column -- ALSO rows 34/36/44.)
    """
    if tw(font, px, s) <= maxw:
        return s
    ell = tw(font, px, '…')
    while s and tw(font, px, s) + ell > maxw:
        s = s[:-1]
    return s + '…'


def _trunc(font, px, s, maxw):
    while tw(font, px, s) > maxw and len(s) > 4:
        s = s[:-1]
    return s


def hero_card(x, y, w, h, hd, big=False):
    x, y, w, h = int(x), int(y), int(w), int(h)
    fill(x, y, w, h, PAPER)
    rect(x, y, w, h, RULE, 1)
    # Fixed baseline ladder, every gap measured from real font metrics
    # (cap ~7px at 10px, ~11px at 15px, descender ~2-3px). Nothing shares
    # a line: scene | kicker | title | body x2 | WHY | source, each on its
    # own baseline with >=2px clear ink gap. Old code put WHY at
    # body_end+2 while source sat at y+h-6, so WHY landed 1-2px BELOW the
    # source baseline in all 13 heroes -- two 10px texts on one line.
    # The scene had to shrink (44/38 -> 34/30) to pay for the extra line.
    if big:
        sh, kb, tb, b1, b2, wb = 34, 45, 63, 77, 89, 101
        tsz = 15
    else:
        sh, kb, tb, b1, b2, wb = 30, 41, 56, 70, 82, 93
        tsz = 12
    hd['scene'](x + 1, y + 1, w - 2, sh)
    kick = f"{hd['n']} \u00b7 {hd['place']} \u00b7 {hd['region']} \u00b7 {hd['field']}"
    txt(SANSB, 10, x + 6, y + kb, kick, RED)
    bw = tw(SANSB, 9, hd['badge']) + 10
    stw = tw(SANSB, 10, hd['status'])
    if tw(SANSB, 10, kick) + 6 + stw + bw + 16 <= w - 12:
        stcol = DARKRED if hd['status'] == 'CLAIM' else NAVY
        txt(SANSB, 10, x + 6 + tw(SANSB, 10, kick) + 6, y + kb, hd['status'], stcol)
    fill(x + w - bw - 5, y + kb - 8, bw, 10, RED)
    txt(SANSB, 9, x + w - bw - 5 + bw / 2, y + kb, hd['badge'], WHITE, 'c')
    title = trunc_ell(SERIFB, tsz, hd['title'], w - 12)
    txt(SERIFB, tsz, x + 6, y + tb, title, INK)
    bsz = 10
    lines = wrap(SANS, bsz, hd['body'], w - 12)[:2]
    for i, ln in enumerate(lines):
        txt(SANS, bsz, x + 6, y + (b1 if i == 0 else b2), ln, INK)
    why = trunc_ell(SANS, 10, hd['why'], w - 12)
    txt(SANS, 10, x + 6, y + wb, why, NAVY)
    txt(SANS, 10, x + w - 6, y + h - 6, hd['src'], SOFT, 'r')


def write_png(path):
    raw = bytearray()
    for yy in range(H):
        raw.append(0)
        raw += buf[yy * W * 3:(yy + 1) * W * 3]

    def chunk(tag, data):
        c = struct.pack('>I', len(data)) + tag + data
        return c + struct.pack('>I', zlib.crc32(tag + data) & 0xffffffff)

    ihdr = struct.pack('>IIBBBBB', W, H, 8, 2, 0, 0, 0)
    png = b'\x89PNG\r\n\x1a\n'
    png += chunk(b'IHDR', ihdr)
    png += chunk(b'IDAT', zlib.compress(bytes(raw), 6))
    png += chunk(b'IEND', b'')
    with open(path, 'wb') as f:
        f.write(png)


def main():
    fill(0, 0, W, H, CREAM)
    n_stories = len(HEROES) + len(SMALL)
    regions = sorted({h['region'] for h in HEROES} | {s[2] for s in SMALL})
    fields = sorted({h['field'] for h in HEROES} | {s[3] for s in SMALL})
    # ---- masthead ----
    txt(SANSB, 10, M, 26, "FRIDAY", INK)
    txt(SANSB, 10, W - M, 26, "PRICE $2", INK, 'r')
    txt(SERIFB, 58, W / 2, 66, "THE WORLD", INK, 'c')
    hline(M, 80, W - 2 * M, DARKRED, 2)
    spec = (f"{n_stories} STORIES \u00b7 {len(regions)} REGIONS \u00b7 {len(fields)} FIELDS "
            f"\u00b7 ALL DATED 4 DEC 2026")
    txt(SANSB, 11, W / 2, 94, spec, DARKRED, 'c')
    meta = ("FRIDAY, 4 DECEMBER 2026 \u00b7 EDITION No. 338 \u00b7 SEOUL \u00b7 WASHINGTON "
            "\u00b7 KYIV \u00b7 CARACAS")
    txt(SANS, 10, W / 2, 108, meta, SOFT, 'c')
    # ---- stat strip ----
    sy, sh2 = 118, 40
    fill(M, sy, W - 2 * M, sh2, NAVY)
    cw = (W - 2 * M) / len(STRIP)
    for i, (num, sup, lab) in enumerate(STRIP):
        cx = M + i * cw
        txt(SERIFB, 20, cx + 8, sy + 26, num, WHITE)
        txt(SANSB, 9, cx + 8 + tw(SERIFB, 20, num) + 1, sy + 18, sup, SALMON)
        txt(SANSB, 10, cx + 8, sy + 37, lab, LTXT)
        if i:
            vline(cx, sy + 5, sh2 - 10, (90, 100, 140), 1)
    # ---- UTC timeline ----
    ty = 170
    txt(SANSB, 10, M, ty, "UTC", RED)
    tx = M + 26
    for t, s in TIMELINE:
        txt(SANSB, 10, tx, ty, t, INK)
        tx += tw(SANSB, 10, t) + 4
        txt(SANS, 10, tx, ty, s, SOFT)
        tx += tw(SANS, 10, s) + 14
        if tx > W - M - 60:
            break
    # ---- heroes ----
    hy = 178
    hero_card(M, hy, 490, 118, HEROES[0], big=True)
    hero_card(M + 506, hy, 490, 118, HEROES[1], big=True)
    hy += 122
    hero_card(M, hy, 490, 118, HEROES[2], big=True)
    hero_card(M + 506, hy, 490, 118, HEROES[3], big=True)
    hy += 122
    colw = 320
    gap = (W - 2 * M - 3 * colw) / 2
    for row in range(3):
        for col in range(3):
            hd = HEROES[4 + row * 3 + col]
            hero_card(M + col * (colw + gap), hy, colw, 110, hd)
        hy += 114
    # ---- map + checks ----
    my = hy + 4
    draw_map(M, my, 620, 82, PINS)
    # Map title at the BOTTOM: the old top position shared its band with
    # pins 1/3/7/12 (centres on the title baseline) and pin 10 sat 1px
    # below the title glyphs. Bottom band is empty of pins and land.
    txt(SANSB, 9, M + 4, my + 79, "THE WORLD \u00b7 PINS MATCH STORY NUMBERS", LTXT)
    bx = M + 636
    bw = W - M - bx
    fill(bx, my, bw, 40, PAPER)
    rect(bx, my, bw, 40, RULE, 1)
    txt(SANSB, 10, bx + 6, my + 13, "DATE CHECK", DARKRED)
    para(SANS, 9, bx + 6, my + 25,
         "Every story dated 4 Dec 2026. EXCLUDED: Turkey M5.5 (3 Dec), UN Horn appeal "
         "(2 Dec), Kenya oil, Ghana 5.4%, US\u2013Philippines deal (3 Dec).",
         bw - 12, INK, leading=11)
    fill(bx, my + 42, bw, 40, PAPER)
    rect(bx, my + 42, bw, 40, RULE, 1)
    txt(SANSB, 10, bx + 6, my + 55, "HOW SURE", DARKRED)
    para(SANS, 9, bx + 6, my + 66,
         "OFFICIAL: KRX \u00b7 BLS \u00b7 RBI \u00b7 FIDE. CONFIRMED: Reuters \u00b7 AP \u00b7 "
         "Yonhap. REPORTED: single wire. CLAIM: one party, unverified.",
         bw - 12, INK, leading=11)
    # ---- ALSO ON list ----
    ay = my + 86
    txt(SANSB, 10, M, ay + 10, "ALSO ON THIS DAY \u2014 33 MORE STORIES", DARKRED)
    srcs = ("Sources: Reuters \u00b7 AP \u00b7 Yonhap \u00b7 KRX \u00b7 BLS \u00b7 RBI \u00b7 FIDE "
            "\u00b7 KCNA \u00b7 WMO \u00b7 FIBA")
    txt(SANS, 10, W - M, ay + 11, srcs, SOFT, 'r')
    hline(M, ay + 14, W - 2 * M, DARKRED, 1)
    ly = ay + 22
    colw2 = 320
    gap2 = (W - 2 * M - 3 * colw2) / 2
    for i, s in enumerate(SMALL):
        col = i // 11
        row = i % 11
        x = int(M + col * (colw2 + gap2))
        y = ly + row * 13
        n, place, region, field, badge, head, src, status = s
        fill(x, y, 15, 12, RED)
        txt(SANSB, 9, x + 7.5, y + 10, str(n), WHITE, 'c')
        tx2 = x + 19
        bw2 = tw(SANSB, 10, badge)
        txt(SANSB, 10, tx2, y + 10, badge, DARKRED)
        avail = colw2 - 19 - bw2 - 4 - tw(SANS, 10, src) - 8
        hh = trunc_ell(SANS, 10, head, avail)
        txt(SANS, 10, tx2 + bw2 + 4, y + 10, hh, INK)
        txt(SANS, 10, x + colw2, y + 10, src, SOFT, 'r')
    out = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out, exist_ok=True)
    write_png(os.path.join(out, "entry.png"))
    print(f"wrote {os.path.join(out, 'entry.png')}  stories={n_stories} "
          f"regions={len(regions)} fields={len(fields)}")


if __name__ == "__main__":
    main()
