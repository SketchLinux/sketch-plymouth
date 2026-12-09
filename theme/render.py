"""Render the Sketch boot screen drawings to PNG files.

The drawing is specified in "units" of a 640 x 400 sheet. Each scale renders
the drawing with a whole number of pixels per unit, so every edge and every
offset that the script uses is a whole pixel. The script receives the
position and size of each image (in units, relative to the sheet centre or to
the bottom-right corner of the screen) from a generated header, so this file
is the only place where the layout is set.

Usage: render.py --out DIR --script BODY --resvg PATH --font FILE... [text options]
"""

import argparse
import math
import os
import subprocess
import tempfile
from xml.sax.saxutils import escape

# Colours of the "Plotter" dark scheme.
BACKGROUND = "#05080C"
GRID = "#0E1620"
INK = "#9FE6FF"
INK2 = "#5E8FA3"
ACCENT = "#FFB020"

DISPLAY = "Barlow Condensed"
MONO = "B612 Mono"

# Scale directory name -> pixels per unit.
SCALES = {"1x": 2, "1.5x": 3, "2x": 4}

# Sheet centre: positions of centred images are relative to it.
CX, CY = 320, 200
# Bottom-right corner of the sheet: the title block is anchored to it.
RIGHT, BOTTOM = 640, 400

PLANE = [(34, 0), (-30, -20), (-14, 0), (-30, 20)]
PLANE_SCALE = 2.1
PLANE_Y = 168
BOB = 3

# Dimension line along which the mark shuttles.
DIM_X0, DIM_X1, DIM_Y = 200, 440, 262
MARK_X0, MARK_W, MARK_H, MARK_Y = DIM_X0, 56, 9, 246
HATCH = 5  # distance between hatch lines, perpendicular to them
HATCH_FRAMES = 8

# Passphrase field.
FIELD_X, FIELD_Y, FIELD_W, FIELD_H = 220, 246, 200, 32
DOT, DOT_STEP, DOT_INSET = 7, 13, 12
CARET_W, CARET_H = 2, 18

# Title block.
TITLE_X, TITLE_Y, TITLE_W, TITLE_H, TITLE_SPLIT = 396, 318, 210, 50, 530


class Image:
    """One image: a box in units and an SVG body drawn in units."""

    def __init__(self, name, x0, y0, x1, y1, body, anchor="centre"):
        self.name, self.anchor, self.body = name, anchor, body
        self.x0, self.y0, self.x1, self.y1 = x0, y0, x1, y1

    def svg(self, k):
        w, h = (self.x1 - self.x0) * k, (self.y1 - self.y0) * k
        return (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" '
            f'viewBox="{self.x0} {self.y0} {self.x1 - self.x0} {self.y1 - self.y0}">'
            f"{self.body(k)}</svg>"
        )

    def header(self):
        """Box relative to the anchor, as the script reads it."""
        if self.anchor == "centre":
            ox, oy = CX, CY
        else:
            ox, oy = RIGHT, BOTTOM
        return (
            f'layout["{self.name}"] = [{self.x0 - ox}, {self.y0 - oy}, '
            f"{self.x1 - self.x0}, {self.y1 - self.y0}];"
        )


def width(units, k):
    """Stroke width in units for a line of `units` in the prototype.

    Lines are thinner than in the prototype, which is drawn for a small
    preview; they are rounded to whole pixels so that straight lines are
    sharp.
    """
    return max(1, round(units * k * 0.6)) / k


def crisp(v, w, k):
    """Move a straight line so that its pixels fill whole pixel columns."""
    px = round(v * k)
    if round(w * k) % 2:
        px += 0.5
    return px / k


def text(x, y, size, s, fill, family=DISPLAY, weight=400, anchor="start", spacing=0.08):
    spacing_attr = f' letter-spacing="{spacing * size:.3f}"' if spacing else ""
    return (
        f'<text x="{x}" y="{y}" font-family="{family}" font-size="{size}" '
        f'font-weight="{weight}" fill="{fill}" text-anchor="{anchor}"{spacing_attr}>'
        f"{escape(s)}</text>"
    )


def plane(angle):
    def body(k):
        def tf(points):
            c, s = math.cos(angle), math.sin(angle)
            return [
                (CX + (x * c - y * s) * PLANE_SCALE, PLANE_Y + (x * s + y * c) * PLANE_SCALE)
                for x, y in points
            ]

        def path(points, closed=False):
            d = "M" + "L".join(f"{x:.3f} {y:.3f}" for x, y in points)
            return d + ("Z" if closed else "")

        ink, thin = 1.6 * 0.6, width(1, k)
        return (
            f'<path d="{path(tf(PLANE), True)}" fill="{BACKGROUND}" stroke="{INK}" '
            f'stroke-width="{ink}" stroke-linejoin="round"/>'
            f'<path d="{path(tf([(34, 0), (-14, 0)]))}" stroke="{INK}" '
            f'stroke-width="{ink}" stroke-linecap="round"/>'
            f'<path d="{path(tf([(34, 0), (-24, -9)]))}" stroke="{INK2}" stroke-width="{thin}"/>'
            f'<path d="{path(tf([(34, 0), (-24, 9)]))}" stroke="{INK2}" stroke-width="{thin}"/>'
        )

    reach = math.ceil(34 * PLANE_SCALE) + 4
    half_h = math.ceil(20 * PLANE_SCALE) + 4
    name = "plane" if angle == 0 else "plane-back"
    return Image(name, CX - reach, PLANE_Y - half_h, CX + reach, PLANE_Y + half_h, body)


def dimension():
    def body(k):
        w = width(1, k)
        y = crisp(DIM_Y, w, k)
        xa, xb = crisp(DIM_X0, w, k), crisp(DIM_X1, w, k)
        line = f'stroke="{INK2}" stroke-width="{w}"'
        return (
            f'<path d="M{xa} {y}H{xb}M{xa} {DIM_Y - 8}v16M{xb} {DIM_Y - 8}v16" {line}/>'
            f'<path d="M{DIM_X0} {DIM_Y}l8 -3v6zM{DIM_X1} {DIM_Y}l-8 -3v6z" fill="{INK2}"/>'
        )

    return Image("dimension", DIM_X0 - 4, DIM_Y - 12, DIM_X1 + 4, DIM_Y + 12, body)


def mark(frame):
    """The hatched mark, with its hatch moved by `frame` / HATCH_FRAMES of a period.

    The hatch stays still on the screen while the mark moves, as in the
    prototype: the script picks the frame from the mark's position.
    """

    def body(k):
        w = width(1.2, k)
        period = HATCH * math.sqrt(2)  # along x, for lines at 45 degrees
        shift = -frame * period / HATCH_FRAMES
        x0 = crisp(MARK_X0, w, k)
        y0 = crisp(MARK_Y, w, k)
        x1 = crisp(MARK_X0 + MARK_W, w, k)
        y1 = crisp(MARK_Y + MARK_H, w, k)
        lines = []
        n = int((MARK_W + MARK_H) / period) + 3
        for i in range(-1, n):
            # A line x + y = c, from the bottom edge to the top edge.
            c = MARK_X0 + MARK_Y + MARK_H + shift + i * period
            lines.append(f"M{c - (MARK_Y + MARK_H):.3f} {MARK_Y + MARK_H}L{c - MARK_Y:.3f} {MARK_Y}")
        return (
            f'<clipPath id="c"><rect x="{x0}" y="{y0}" width="{x1 - x0}" height="{y1 - y0}"/></clipPath>'
            f'<path d="{"".join(lines)}" stroke="{ACCENT}" stroke-width="{1.3 * 0.6}" clip-path="url(#c)"/>'
            f'<rect x="{x0}" y="{y0}" width="{x1 - x0}" height="{y1 - y0}" fill="none" '
            f'stroke="{ACCENT}" stroke-width="{w}"/>'
        )

    return Image(f"mark-{frame}", MARK_X0 - 1, MARK_Y - 1, MARK_X0 + MARK_W + 1, MARK_Y + MARK_H + 1, body)



def status(name, label):
    return Image(
        f"status-{name}",
        DIM_X0,
        274,
        DIM_X1,
        292,
        lambda k: text((DIM_X0 + DIM_X1) / 2, 286, 12.5, label, INK2, anchor="middle"),
    )


def title(host_line, machine):
    def body(k):
        w = width(1.6, k)
        xa, xb = crisp(TITLE_X, w, k), crisp(TITLE_X + TITLE_W, w, k)
        ya, yb = crisp(TITLE_Y, w, k), crisp(TITLE_Y + TITLE_H, w, k)
        ym = crisp(TITLE_Y + TITLE_H / 2, w, k)
        xm = crisp(TITLE_SPLIT, w, k)
        out = (
            f'<rect x="{xa}" y="{ya}" width="{xb - xa}" height="{yb - ya}" fill="{BACKGROUND}" '
            f'stroke="{INK}" stroke-width="{w}"/>'
            f'<path d="M{xa} {ym}H{xb}M{xm} {ya}V{yb}" stroke="{INK}" stroke-width="{w}"/>'
            + text(404, 337, 15, "SKETCH LINUX", INK, weight=700)
            + text(538, 336, 10, "SHEET 0/1", INK2, family=MONO, spacing=0)
        )
        # Long names are cut at the cell edge.
        cells = [(404, TITLE_SPLIT - 4, host_line), (538, TITLE_X + TITLE_W - 4, machine)]
        for i, (x, right, s) in enumerate(cells):
            if s:
                out += (
                    f'<clipPath id="t{i}"><rect x="{x}" y="{ym}" width="{right - x}" '
                    f'height="{TITLE_H / 2}"/></clipPath><g clip-path="url(#t{i})">'
                    + text(x, 361, 10, s, INK2, family=MONO, spacing=0)
                    + "</g>"
                )
        return out

    return Image(
        "title",
        TITLE_X - 2,
        TITLE_Y - 2,
        TITLE_X + TITLE_W + 2,
        TITLE_Y + TITLE_H + 2,
        body,
        anchor="bottom-right",
    )


def field():
    def body(k):
        w = width(1.6, k)
        xa, xb = crisp(FIELD_X, w, k), crisp(FIELD_X + FIELD_W, w, k)
        ya, yb = crisp(FIELD_Y, w, k), crisp(FIELD_Y + FIELD_H, w, k)
        return (
            f'<rect x="{xa}" y="{ya}" width="{xb - xa}" height="{yb - ya}" fill="{BACKGROUND}" '
            f'stroke="{INK}" stroke-width="{w}"/>'
        )

    return Image("field", FIELD_X - 2, FIELD_Y - 2, FIELD_X + FIELD_W + 2, FIELD_Y + FIELD_H + 2, body)


def field_label(label):
    return Image(
        "field-label",
        FIELD_X - 4,
        224,
        DIM_X1 + 40,
        242,
        lambda k: text(FIELD_X, 238, 13, label, INK2),
    )


def field_hint(hint):
    return Image(
        "field-hint",
        FIELD_X - 4,
        288,
        DIM_X1 + 40,
        302,
        lambda k: text(FIELD_X, 298, 10, hint, INK2, family=MONO, spacing=0),
    )


def solid(name, x, y, w, h, colour):
    return Image(
        name, x, y, x + w, y + h, lambda k: f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{colour}"/>'
    )


def images(args):
    host_line = " · ".join(s for s in (args.host, args.kernel) if s)
    out = [
        # Single pixels that the script stretches into lines.
        solid("grid-pixel", CX, CY, 1, 1, GRID),
        solid("ink2-pixel", CX, CY, 1, 1, INK2),
        plane(0),
        plane(math.pi),
        dimension(),
        status("boot", args.starting),
        status("shutdown", args.powering_off),
        status("reboot", args.restarting),
        title(host_line, args.machine),
        field(),
        field_label(args.label),
        solid("dot", FIELD_X + DOT_INSET, FIELD_Y + DOT_INSET, DOT, DOT, ACCENT),
        solid("caret", FIELD_X + DOT_INSET, FIELD_Y + 7, CARET_W, CARET_H, INK),
    ]
    if args.hint:
        out.append(field_hint(args.hint))
    out += [mark(f) for f in range(HATCH_FRAMES)]
    return out


def header(imgs):
    lines = [
        "# Generated by render.py. Boxes are [x, y, width, height] in drawing units,",
        "# relative to the screen centre or (for the title block) to its bottom-right",
        "# corner. A unit is a whole number of pixels at each scale.",
        "layout = [];",
    ]
    lines += [img.header() for img in imgs]
    scales = sorted(SCALES.items(), key=lambda kv: -kv[1])
    lines += [
        f"scale_dirs = [{', '.join(f'{chr(34)}{d}{chr(34)}' for d, _ in scales)}];",
        f"scale_units = [{', '.join(str(k) for _, k in scales)}];",
        f"scale_count = {len(scales)};",
        f"hatch_period = {HATCH * math.sqrt(2):.6f};",
        f"hatch_frames = {HATCH_FRAMES};",
        f"mark_travel = {DIM_X1 - DIM_X0 - MARK_W};",
        f"bob = {BOB};",
        f"dot_step = {DOT_STEP};",
        f"dot_room = {(FIELD_W - 30) // DOT_STEP};",
        "",
    ]
    return "\n".join(lines)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--out", required=True)
    p.add_argument("--script", required=True, help="script body to append to the header")
    p.add_argument("--resvg", default="resvg")
    p.add_argument("--font", action="append", default=[])
    p.add_argument("--label", default="PASSPHRASE")
    p.add_argument("--hint", default="")
    p.add_argument("--host", default="")
    p.add_argument("--kernel", default="")
    p.add_argument("--machine", default="")
    p.add_argument("--starting", default="STARTING")
    p.add_argument("--powering-off", default="POWERING OFF")
    p.add_argument("--restarting", default="RESTARTING")
    args = p.parse_args()

    imgs = images(args)
    font_args = ["--skip-system-fonts"]
    for f in args.font:
        font_args += ["--use-font-file", f]

    with tempfile.TemporaryDirectory() as tmp:
        for d, k in SCALES.items():
            os.makedirs(os.path.join(args.out, d), exist_ok=True)
            for img in imgs:
                src = os.path.join(tmp, f"{d}-{img.name}.svg")
                with open(src, "w") as f:
                    f.write(img.svg(k))
                dst = os.path.join(args.out, d, f"{img.name}.png")
                subprocess.run([args.resvg, *font_args, src, dst], check=True)

    with open(args.script) as f:
        body = f.read()
    with open(os.path.join(args.out, "sketch.script"), "w") as f:
        f.write(header(imgs) + "\n" + body)


if __name__ == "__main__":
    main()
