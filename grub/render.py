"""Render the Sketch boot menu: a GRUB theme and a syslinux splash.

GRUB places every part of the theme by itself, in pixels and in percents of
the screen, so this script draws only the pieces: the grid, the sheet frame
(a box that GRUB stretches), the paper plane, the title block, the boxes of
the menu entries, their icons, and the fonts. theme.txt sets the layout; this
script writes it, so that the sizes of the pieces and the layout agree.

The colours are those of the boot screen (theme/render.py), so that the menu,
the boot screen and the installer look like one drawing.

Usage: render.py --out DIR --resvg PATH --mkfont PATH --font NAME=FILE...
                 [--version TEXT] [--machine TEXT] [--splash FILE]
"""

import argparse
import math
import os
import subprocess
import tempfile
from xml.sax.saxutils import escape

BACKGROUND = "#05080C"
GRID = "#0E1620"
INK = "#9FE6FF"
INK2 = "#5E8FA3"
ACCENT = "#FFB020"
SELECTED = "#0A141D"

DISPLAY = "Barlow Condensed"
MONO = "B612 Mono"

# The grid of the sheet. The background is square so that GRUB can crop it
# to any of the modes it tries, landscape or portrait, up to 1920 pixels.
GRID_STEP = 24
BACKGROUND_SIZE = 1920

# Distance of the sheet frame from the screen edge, and its line.
MARGIN = 24
LINE = 2
TICK = 10

# Boxes of the menu entries.
ITEM_HEIGHT = 46
ITEM_SPACING = 18
ITEM_PADDING = 12
ICON = 28
MENU_WIDTH = 680

# Title block, at the bottom right corner of the frame.
BLOCK_W, BLOCK_H, BLOCK_SPLIT = 400, 72, 280

# Fonts: GRUB name prefix, file key, size.
FONTS = [
    ("title", "display-bold", 44),
    ("subtitle", "display", 22),
    ("item", "display", 26),
    ("mono", "mono", 16),
    ("small", "mono", 14),
]
# Latin and the punctuation of the menu.
FONT_RANGE = "0x20-0x7E,0xA0-0x17F,0x2010-0x2027,0x2212-0x2212"

PLANE = [(34, 0), (-30, -20), (-14, 0), (-30, 20)]

# Entry classes of the NixOS image menu that get their own icon; the other
# classes get the generic one.
ICONS = ["installer", "submenu", "settings", "shutdown"]
GENERIC = [
    "copytoram",
    "debug",
    "hidpi",
    "nomodeset",
    "quirk-disable-displaymanager",
    "refind",
    "rotate-90cw",
    "rotate-180",
    "rotate-90ccw",
    "serial",
]


def svg(w, h, body, background=None):
    bg = f'<rect width="{w}" height="{h}" fill="{background}"/>' if background else ""
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" '
        f'viewBox="0 0 {w} {h}">{bg}{body}</svg>'
    )


def text(x, y, size, s, fill, family=DISPLAY, weight=400, anchor="start"):
    return (
        f'<text x="{x}" y="{y}" font-family="{family}" font-size="{size}" '
        f'font-weight="{weight}" fill="{fill}" text-anchor="{anchor}">{escape(s)}</text>'
    )


def rect(x, y, w, h, fill, opacity=1.0):
    if w <= 0 or h <= 0:
        return ""
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{fill}" fill-opacity="{opacity}"/>'


def grid(size):
    lines = "".join(
        f"M{i + 0.5} 0V{size}M0 {i + 0.5}H{size}" for i in range(0, size + 1, GRID_STEP)
    )
    return f'<path d="{lines}" stroke="{GRID}" stroke-width="1"/>'


def box(prefix, edge, line, colour, fill=None, opacity=1.0, west=""):
    """The nine pieces of a box that GRUB stretches: corners of `edge` pixels
    with a `line` wide border of `colour` on the outside, and an optional fill.
    `west` is extra SVG drawn on the west piece (the accent bar)."""
    inner = (lambda w, h: rect(0, 0, w, h, fill)) if fill else (lambda w, h: "")
    c = lambda w, h, body: svg(w, h, inner(w, h) + body)
    stroke = lambda x, y, w, h: rect(x, y, w, h, colour, opacity)
    e = edge
    return {
        f"{prefix}_nw": c(e, e, stroke(0, 0, e, line) + stroke(0, line, line, e - line)),
        f"{prefix}_n": c(1, e, stroke(0, 0, 1, line)),
        f"{prefix}_ne": c(e, e, stroke(0, 0, e, line) + stroke(e - line, line, line, e - line)),
        f"{prefix}_w": c(e, 1, stroke(0, 0, line, 1) + west),
        f"{prefix}_c": c(1, 1, ""),
        f"{prefix}_e": c(e, 1, stroke(e - line, 0, line, 1)),
        f"{prefix}_sw": c(e, e, stroke(0, e - line, e, line) + stroke(0, 0, line, e - line)),
        f"{prefix}_s": c(1, e, stroke(0, e - line, 1, line)),
        f"{prefix}_se": c(e, e, stroke(0, e - line, e, line) + stroke(e - line, 0, line, e - line)),
    }


def plane_svg(scale, w, h):
    cx, cy = w / 2 + 2 * scale, h / 2

    def path(points, closed=False):
        d = "M" + "L".join(f"{cx + x * scale:.2f} {cy + y * scale:.2f}" for x, y in points)
        return d + ("Z" if closed else "")

    ink = 1.6 * scale * 0.55
    return svg(
        w,
        h,
        f'<path d="{path(PLANE, True)}" fill="none" stroke="{INK}" stroke-width="{ink:.2f}" '
        f'stroke-linejoin="round"/>'
        f'<path d="{path([(34, 0), (-14, 0)])}" stroke="{INK}" stroke-width="{ink:.2f}" '
        f'stroke-linecap="round"/>'
        f'<path d="{path([(34, 0), (-24, -9)])}" stroke="{INK2}" stroke-width="{scale * 0.5:.2f}"/>'
        f'<path d="{path([(34, 0), (-24, 9)])}" stroke="{INK2}" stroke-width="{scale * 0.5:.2f}"/>',
    )


def icon(name, colour):
    s, w = ICON, 1.8
    common = f'fill="none" stroke="{colour}" stroke-width="{w}" stroke-linecap="round" stroke-linejoin="round"'
    if name == "installer":
        body = (
            f'<path d="M26 14L3 4L9 14L3 24Z" {common}/>'
            f'<path d="M26 14H9" {common}/>'
        )
    elif name == "submenu":
        body = (
            f'<path d="M6 4H22V24H6Z" {common}/>'
            f'<path d="M10 10H18M10 14H18M10 18H15" {common}/>'
        )
    elif name == "settings":
        teeth = "".join(
            f"M{14 + 8 * math.cos(a):.2f} {14 + 8 * math.sin(a):.2f}"
            f"L{14 + 12 * math.cos(a):.2f} {14 + 12 * math.sin(a):.2f}"
            for a in (i * math.pi / 4 for i in range(8))
        )
        body = f'<circle cx="14" cy="14" r="8" {common}/><circle cx="14" cy="14" r="3" {common}/><path d="{teeth}" {common}/>'
    elif name == "shutdown":
        body = f'<path d="M9 7.5A9 9 0 1 0 19 7.5" {common}/><path d="M14 3V13" {common}/>'
    else:
        body = (
            f'<path d="M4 14H24" {common}/>'
            f'<path d="M4 9V19M24 9V19" {common}/>'
            f'<path d="M4 14l5 -2.5v5zM24 14l-5 -2.5v5z" fill="{colour}"/>'
        )
    return svg(s, s, body)


def title_block(version, machine):
    w, h, split, line = BLOCK_W, BLOCK_H, BLOCK_SPLIT, LINE
    mid = h // 2
    body = (
        rect(0, 0, w, h, BACKGROUND)
        + f'<path d="M1 1H{w - 1}V{h - 1}H1ZM1 {mid}H{w - 1}M{split} 1V{h - 1}" '
        f'fill="none" stroke="{INK}" stroke-width="{line}"/>'
        + text(14, 27, 21, "SKETCH LINUX", INK, weight=700)
        + text(split + 14, 26, 14, "SHEET 0/1", INK2, family=MONO)
        + text(14, mid + 25, 14, f"live installer · {version}" if version else "live installer", INK2, family=MONO)
        + text(split + 14, mid + 25, 14, machine, INK2, family=MONO)
    )
    return svg(w, h, body)


def splash(version):
    """The 800 x 600 background of the syslinux menu (BIOS boot)."""
    w, h, m = 800, 600, 16
    body = (
        grid(800)
        + f'<rect x="{m}" y="{m}" width="{w - 2 * m}" height="{h - 2 * m}" fill="none" '
        f'stroke="{INK}" stroke-width="{LINE}"/>'
        + text(w / 2, 92, 34, "SKETCH LINUX", INK, weight=700, anchor="middle")
        + text(w / 2, 118, 16, "CHOOSE HOW TO START", INK2, anchor="middle")
    )
    return svg(w, h, body, BACKGROUND)


def spec(percent, pixels):
    """A GRUB position: `percent` of the screen plus `pixels`."""
    sign = "+" if pixels >= 0 else "-"
    return f"{percent}%{sign}{abs(round(pixels))}"


def theme_txt(fonts):
    f = {key: f"{family} {style} {size}" for key, (family, style, size) in fonts.items()}
    frame_w = f"100%-{2 * MARGIN}"
    # The frame of the sheet: four lines, images that GRUB scales to their box.
    ticks = [
        (str(MARGIN), str(MARGIN), "line.png", frame_w, LINE),
        (str(MARGIN), spec(100, -MARGIN - LINE), "line.png", frame_w, LINE),
        (str(MARGIN), str(MARGIN), "line.png", LINE, f"100%-{2 * MARGIN}"),
        (spec(100, -MARGIN - LINE), str(MARGIN), "line.png", LINE, f"100%-{2 * MARGIN}"),
    ]
    # Ticks on the frame, as on the boot screen: sixths across, quarters down.
    for i in range(1, 6):
        p = round(100 * i / 6)
        left = spec(p, MARGIN - 2 * MARGIN * p / 100 - LINE / 2)
        ticks.append((left, str(MARGIN), "tick_v.png", LINE, TICK))
        ticks.append((left, spec(100, -MARGIN - TICK), "tick_v.png", LINE, TICK))
    for i in range(1, 4):
        p = 25 * i
        top = spec(p, MARGIN - 2 * MARGIN * p / 100 - LINE / 2)
        ticks.append((str(MARGIN), top, "tick_h.png", TICK, LINE))
        ticks.append((spec(100, -MARGIN - TICK), top, "tick_h.png", TICK, LINE))

    plane_top = 7
    head = f"""# Sketch boot menu. Generated by grub/render.py.
#
# GRUB draws the components below over the background, in this order. The
# drawings are PNG files next to this file; the fonts are the .pf2 files.

title-text: ""
desktop-color: "{BACKGROUND}"
desktop-image: "background.png"
desktop-image-scale-method: "crop"
desktop-image-h-align: "center"
desktop-image-v-align: "center"
message-font: "{f['mono']}"
message-color: "{INK}"
message-bg-color: "{BACKGROUND}"
terminal-font: "{f['mono']}"
terminal-box: "terminal_*.png"

"""
    body = ""
    for left, top, png, w, h in ticks:
        body += f"""
+ image {{
	left = {left}
	top = {top}
	width = {w}
	height = {h}
	file = "{png}"
}}
"""
    menu_top = f"{plane_top}%+{PLANE_H + 108}"
    # Room under the menu: the title block and the countdown above it.
    bottom_room = MARGIN + 16 + BLOCK_H + 40
    body += f"""
+ image {{
	left = 50%-{PLANE_W // 2}
	top = {plane_top}%
	width = {PLANE_W}
	height = {PLANE_H}
	file = "plane.png"
}}

+ label {{
	left = 0
	width = 100%
	top = {plane_top}%+{PLANE_H + 14}
	height = 50
	align = "center"
	text = "SKETCH LINUX"
	font = "{f['title']}"
	color = "{INK}"
}}

+ label {{
	left = 0
	width = 100%
	top = {plane_top}%+{PLANE_H + 66}
	height = 28
	align = "center"
	text = "CHOOSE HOW TO START"
	font = "{f['subtitle']}"
	color = "{INK2}"
}}

+ boot_menu {{
	left = 50%-{MENU_WIDTH // 2}
	width = {MENU_WIDTH}
	top = {menu_top}
	height = 100%-{plane_top}%-{PLANE_H + 108}-{bottom_room}
	item_font = "{f['item']}"
	item_color = "{INK2}"
	selected_item_font = "{f['item']}"
	selected_item_color = "{INK}"
	item_height = {ITEM_HEIGHT}
	item_spacing = {ITEM_SPACING}
	item_padding = {ITEM_PADDING}
	item_icon_space = 14
	icon_width = {ICON}
	icon_height = {ICON}
	selected_item_pixmap_style = "select_*.png"
	scrollbar = true
	scrollbar_width = 3
	scrollbar_frame = "track_*.png"
	scrollbar_thumb = "thumb_*.png"
}}

# The countdown. (GRUB pads a progress bar to the height of a font, so
# the seconds stand alone.)
+ label {{
	id = "__timeout__"
	left = 50%-{MENU_WIDTH // 2}
	width = {MENU_WIDTH}
	top = 100%-{bottom_room - 18}
	height = 22
	align = "center"
	text = "STARTS IN %d S"
	font = "{f['mono']}"
	color = "{ACCENT}"
}}

+ label {{
	left = {MARGIN + 24}
	width = 100%-{2 * MARGIN + 48 + BLOCK_W + 24}
	top = 100%-{MARGIN + 24 + 22}
	height = 22
	text = "ENTER  START     E  EDIT     C  CONSOLE"
	font = "{f['small']}"
	color = "{INK2}"
}}

+ image {{
	left = 100%-{MARGIN + 16 + BLOCK_W}
	top = 100%-{MARGIN + 16 + BLOCK_H}
	width = {BLOCK_W}
	height = {BLOCK_H}
	file = "title-block.png"
}}
"""
    return head + body


PLANE_W, PLANE_H = 156, 100


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--out", required=True)
    p.add_argument("--resvg", default="resvg")
    p.add_argument("--mkfont", default="grub-mkfont")
    p.add_argument("--font", action="append", default=[], help="KEY=FILE")
    p.add_argument("--version", default="")
    p.add_argument("--machine", default="")
    p.add_argument("--splash", help="also write the syslinux splash to this file")
    args = p.parse_args()

    font_files = dict(f.split("=", 1) for f in args.font)
    os.makedirs(os.path.join(args.out, "icons"), exist_ok=True)

    drawings = {
        "background": svg(BACKGROUND_SIZE, BACKGROUND_SIZE, grid(BACKGROUND_SIZE), BACKGROUND),
        "line": svg(4, 4, rect(0, 0, 4, 4, INK)),
        "tick_v": svg(LINE, TICK, rect(0, 0, LINE, TICK, INK)),
        "tick_h": svg(TICK, LINE, rect(0, 0, TICK, LINE, INK)),
        "plane": plane_svg(2.0, PLANE_W, PLANE_H),
        "title-block": title_block(args.version, args.machine),
    }
    # GRUB draws the box of the selected entry around the entry, so its edge
    # must stay under half of ITEM_SPACING.
    drawings |= box(
        "select", 8, LINE, INK, fill=SELECTED, west=rect(LINE + 2, 0, 3, 1, ACCENT)
    )
    drawings |= box("terminal", 12, LINE, INK, fill=BACKGROUND)
    drawings |= box("track", 1, 1, GRID, fill=GRID)
    drawings |= box("thumb", 1, 1, INK2, fill=INK2)
    for name in ICONS:
        drawings[f"icons/{name}"] = icon(name, INK)
    for name in GENERIC:
        drawings[f"icons/{name}"] = icon("generic", INK)

    font_args = ["--skip-system-fonts"]
    for f in font_files.values():
        font_args += ["--use-font-file", f]

    with tempfile.TemporaryDirectory() as tmp:
        jobs = [(name, body, os.path.join(args.out, f"{name}.png")) for name, body in drawings.items()]
        if args.splash:
            jobs.append(("splash", splash(args.version), args.splash))
        for name, body, dst in jobs:
            src = os.path.join(tmp, name.replace("/", "-") + ".svg")
            with open(src, "w") as f:
                f.write(body)
            subprocess.run([args.resvg, *font_args, src, dst], check=True)

    fonts = {}
    for key, file_key, size in FONTS:
        name = f"sketch-{key}"
        out = os.path.join(args.out, f"{name}.pf2")
        subprocess.run(
            [args.mkfont, "-s", str(size), "-r", FONT_RANGE, "-o", out, font_files[file_key]],
            check=True,
        )
        # GRUB finds a font by the name in its NAME section.
        with open(out, "rb") as f:
            data = f.read()
        i = data.index(b"NAME")
        n = int.from_bytes(data[i + 4 : i + 8], "big")
        family_style_size = data[i + 8 : i + 8 + n].rstrip(b"\0").decode()
        family, style, sz = family_style_size.rsplit(" ", 2)
        fonts[key] = (family, style, sz)

    with open(os.path.join(args.out, "theme.txt"), "w") as f:
        f.write(theme_txt(fonts))


if __name__ == "__main__":
    main()
