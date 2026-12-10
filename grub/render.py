"""Render the Sketch boot menu: a GRUB theme and a syslinux splash.

The menu is a sheet of grid paper with no frame. At its centre are the paper
plane, the title, the countdown and a ruled table of the entries, as on the
INDEX sheet of the control panel. The colours are the light "Vellum" ones of
the installer and the website; the grid of the dark boot screen does not
show on many panels.

GRUB places every part of the theme by itself, in pixels and in percents of
the screen, so this script draws only the pieces and writes theme.txt, so
that the sizes of the pieces and the layout agree. GRUB draws its fonts as
1-bit bitmaps, so every fixed piece of text is drawn here into a PNG with
smooth edges. GRUB's own fonts draw only what it fills in at boot: the
titles of the entries and the seconds of the countdown.

Usage: render.py --out DIR --resvg PATH --mkfont PATH --font NAME=FILE...
                 [--version TEXT] [--machine TEXT] [--splash FILE]
"""

import argparse
import math
import os
import subprocess
import tempfile
from xml.sax.saxutils import escape


def mix(a, b, t):
    """The colour `t` of the way from `a` to `b`."""
    pa = [int(a[i : i + 2], 16) for i in (1, 3, 5)]
    pb = [int(b[i : i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x + (y - x) * t):02X}" for x, y in zip(pa, pb))


# The "Vellum" colours of the installer and the website. The syslinux menu
# (syslinux.cfg) uses the same ones.
BACKGROUND = "#EEF3F6"
GRID = "#DCE4EA"
INK = "#1D3557"
INK2 = "#5F7591"
ACCENT = "#D1361B"
RULE = mix(BACKGROUND, INK, 0.45)
SHADE = mix(BACKGROUND, INK, 0.20)
# GRUB paints the console and the entry editor black, whatever the theme, so
# their box is black too and the two read as one screen.
CONSOLE = "#000000"

DISPLAY = "Barlow Condensed"
MONO = "B612 Mono"

# The grid of the sheet: the boot screen's grid at two pixels per unit. The
# background is square so that GRUB can crop it to any of the modes it
# tries, landscape or portrait, up to 1920 pixels; it is cropped about the
# centre, which is on a grid line.
GRID_STEP = 40
BACKGROUND_SIZE = 1920

LINE = 2

# The table of entries. GRUB draws a box around each entry and the icon of
# its class in front of the title; the icon is the TYPE cell.
TABLE_W = 600  # borders included
GUTTER = 16  # left of the table, for the pointer of the chosen entry
ROW = 44
TYPE_W = 60
ICON = 28
ICON_SPACE = 14
HEAD_H = 32
SCROLL_PAD = 8
SCROLL_W = 3
SCROLL_BOX = 12

# The countdown, as on the boot screen: a hatched mark over a dimension
# line. The mark takes rows 0 to MARK_H - 1, the line row LINE_Y.
BAR_H = 26
BAR_END = 10
MARK_H = 15
LINE_Y = 20
HATCH = 5  # distance between hatch lines, perpendicular to them

PLANE = [(34, 0), (-30, -20), (-14, 0), (-30, 20)]
PLANE_SCALE = 1.8
PLANE_W, PLANE_H = 124, 80

TITLE_H, SUBTITLE_H, HINTS_W, HINTS_H = 54, 26, 800, 22

# The group at the centre, from the top of the plane, which is TOP_PX pixels
# below TOP_PERCENT of the screen. The table takes the rest of the screen
# down to BOTTOM_ROOM pixels above the bottom, where the keys are.
TOP_PERCENT, TOP_PX = 40, -210
Y_TITLE, Y_SUBTITLE, Y_BAR, Y_LABEL, Y_HEAD = 86, 140, 178, 208, 242
Y_ROWS = Y_HEAD + HEAD_H
BOTTOM_ROOM = 84

# Fonts: GRUB name prefix, file key, size.
FONTS = [
    ("item", "medium", 25),
    ("count", "medium", 18),
    ("mono", "mono", 16),
]
# Latin and the punctuation of the menu.
FONT_RANGE = "0x20-0x7E,0xA0-0x17F,0x2010-0x2027,0x2212-0x2212"

# Icons of the entry classes of the NixOS image menu, on a 30 x 30 grid.
ICONS = {
    "installer": '<path d="M27 15L4 6L10 15L4 24Z"/><path d="M27 15H10"/>',
    "submenu": '<path d="M7 4H23V26H7Z"/><path d="M11 10H19M11 14H19M11 18H16"/>',
    "refind": (
        '<circle cx="6" cy="15" r="2.5"/><circle cx="24" cy="8" r="2.5"/>'
        '<circle cx="24" cy="22" r="2.5"/><path d="M8.5 15H13L21.5 8.6M13 15L21.5 21.4"/>'
    ),
    "settings": (
        '<path d="M8 8H22V22H8Z"/><path d="M12 12H18V18H12Z"/>'
        '<path d="M11 4V8M15 4V8M19 4V8M11 22V26M15 22V26M19 22V26'
        'M4 11H8M4 15H8M4 19H8M22 11H26M22 15H26M22 19H26"/>'
    ),
    "shutdown": '<path d="M9.4 8.2A9.6 9.6 0 1 0 20.6 8.2"/><path d="M15 3.5V14"/>',
    "copytoram": (
        '<path d="M3 10H27V20H3Z"/><path d="M7 20V24M11 20V24M15 20V24M19 20V24M23 20V24"/>'
        '<path d="M7 13H11V17H7ZM13 13H17V17H13ZM19 13H23V17H19Z"/>'
    ),
    "nomodeset": '<path d="M4 5H26V20H4Z"/><path d="M12 20V24M18 20V24M8 25H22"/><path d="M8 17L22 8"/>',
    "debug": '<path d="M4 6H26V24H4Z"/><path d="M8 11L12 15L8 19M14 19H21"/>',
    "quirk-disable-displaymanager": (
        '<circle cx="15" cy="10" r="5"/><path d="M5 26C6 20 10 17 15 17C20 17 24 20 25 26"/>'
    ),
    "rotate-90cw": (
        '<path d="M11 12H19V18H11Z"/><path d="M15 5A10 10 0 0 1 25 15"/>'
        '<path d="M22.4 12.6L25 15.4L27.6 12.6"/>'
    ),
    "rotate-180": (
        '<path d="M11 12H19V18H11Z"/><path d="M15 5A10 10 0 0 1 15 25"/>'
        '<path d="M17.6 22.4L14.8 25L17.6 27.6"/>'
    ),
    "rotate-90ccw": (
        '<path d="M11 12H19V18H11Z"/><path d="M15 5A10 10 0 0 0 5 15"/>'
        '<path d="M2.4 12.6L5 15.4L7.6 12.6"/>'
    ),
    "serial": (
        '<path d="M4 10H26L23 20H7Z"/><path d="M9.5 13.6h.01M13.2 13.6h.01M16.8 13.6h.01'
        'M20.5 13.6h.01M11.3 17h.01M15 17h.01M18.7 17h.01" stroke-width="2"/>'
    ),
    "hidpi": (
        '<path d="M4 5H26V20H4Z"/><path d="M12 20V24M18 20V24M8 25H22"/>'
        '<path d="M9 9H13M9 9V13M21 16H17M21 16V12"/>'
    ),
}


def svg(w, h, body, background=None):
    bg = f'<rect width="{w}" height="{h}" fill="{background}"/>' if background else ""
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" '
        f'viewBox="0 0 {w} {h}">{bg}{body}</svg>'
    )


def text(x, y, size, s, fill, family=DISPLAY, weight=500, anchor="start", spacing=0.0):
    sp = f' letter-spacing="{spacing:.2f}"' if spacing else ""
    return (
        f'<text x="{x}" y="{y}" font-family="{family}" font-size="{size}" '
        f'font-weight="{weight}" fill="{fill}" text-anchor="{anchor}"{sp}>{escape(s)}</text>'
    )


def rect(x, y, w, h, fill):
    if w <= 0 or h <= 0:
        return ""
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{fill}"/>'


def grid(w, h):
    lines = "".join(f"M{i + 0.5} 0V{h}" for i in range(0, w + 1, GRID_STEP)) + "".join(
        f"M0 {i + 0.5}H{w}" for i in range(0, h + 1, GRID_STEP)
    )
    return f'<path d="{lines}" stroke="{GRID}" stroke-width="1"/>'


def hatch(x, y, w, h, colour, step, width, clip_id):
    """Lines at 45 degrees, `step` apart, clipped to the box."""
    lines = []
    k = -h
    while k < w + h:
        lines.append(f"M{x + k:.2f} {y + h}L{x + k + h:.2f} {y}")
        k += step * math.sqrt(2)
    return (
        f'<clipPath id="{clip_id}"><rect x="{x}" y="{y}" width="{w}" height="{h}"/></clipPath>'
        f'<path d="{"".join(lines)}" stroke="{colour}" stroke-width="{width}" '
        f'clip-path="url(#{clip_id})"/>'
    )


def plane(scale, w, h):
    """The paper plane of the boot screen, centred in a `w` x `h` image."""
    cx, cy = w / 2 + 2 * scale, h / 2

    def path(points, closed=False):
        d = "M" + "L".join(f"{cx + x * scale:.2f} {cy + y * scale:.2f}" for x, y in points)
        return d + ("Z" if closed else "")

    thick = 0.95 * scale
    return svg(
        w,
        h,
        f'<path d="{path(PLANE, True)}" fill="{BACKGROUND}" stroke="{INK}" '
        f'stroke-width="{thick:.2f}" stroke-linejoin="round"/>'
        f'<path d="{path([(34, 0), (-14, 0)])}" stroke="{INK}" stroke-width="{thick:.2f}" '
        f'stroke-linecap="round"/>'
        f'<path d="{path([(34, 0), (-24, -9)])}" stroke="{INK2}" stroke-width="1"/>'
        f'<path d="{path([(34, 0), (-24, 9)])}" stroke="{INK2}" stroke-width="1"/>',
    )


def head(note):
    """The head of the table, TYPE | ENTRY, with `note` at the right."""
    w, h = TABLE_W, HEAD_H
    return svg(
        w,
        h,
        rect(0, 0, w, LINE, INK)
        + rect(0, h - LINE, w, LINE, INK)
        + rect(0, 0, LINE, h, INK)
        + rect(w - LINE, 0, LINE, h, INK)
        + rect(LINE + TYPE_W - 1, 0, 1, h, INK)
        + text(12, 21, 12.5, "TYPE", INK, weight=600, spacing=1.0)
        + text(LINE + TYPE_W + ICON_SPACE, 21, 12.5, "ENTRY", INK, weight=600, spacing=1.0)
        + text(w - 14, 21, 12.5, note.upper(), INK2, anchor="end", spacing=1.0),
    )


def hints():
    keys = [("ENTER", "START"), ("E", "EDIT"), ("C", "CONSOLE"), ("ESC", "BACK")]
    gap = f'<tspan fill="{INK2}">   ·   </tspan>'
    line = gap.join(
        f'<tspan fill="{INK}">{k}</tspan><tspan fill="{INK2}"> {v}</tspan>' for k, v in keys
    )
    return svg(
        HINTS_W,
        HINTS_H,
        f'<text x="{HINTS_W / 2}" y="16" font-family="{MONO}" font-size="13" '
        f'text-anchor="middle" xml:space="preserve">{line}</text>',
    )


def rows():
    """The boxes of the entries. The west piece holds the gutter and the
    left border, the south piece the rule under the entry. There is no north
    piece, so the rule is the 1 pixel of item_spacing."""
    west_w = GUTTER + LINE
    centre_w = TABLE_W - 2 * LINE
    d = {}
    for prefix, chosen in (("item", False), ("select", True)):
        west = rect(GUTTER, 0, LINE, ROW, INK)
        if chosen:
            cy = ROW / 2
            west += f'<path d="M3 {cy - 6}L12 {cy}L3 {cy + 6}Z" fill="{ACCENT}"/>'
        d[f"{prefix}_w"] = svg(west_w, ROW, west)
        d[f"{prefix}_e"] = svg(LINE, ROW, rect(0, 0, LINE, ROW, INK))
        d[f"{prefix}_s"] = svg(1, 1, rect(0, 0, 1, 1, RULE))
        d[f"{prefix}_sw"] = svg(west_w, 1, rect(GUTTER, 0, LINE, 1, INK))
        d[f"{prefix}_se"] = svg(LINE, 1, rect(0, 0, LINE, 1, INK))
    # The chosen entry is hatched, drawn at the size GRUB gives the centre
    # piece, so that it is not stretched.
    d["select_c"] = svg(centre_w, ROW, hatch(0, 0, centre_w, ROW, SHADE, 7, 1.2, "row"))
    return d


def countdown():
    """The countdown is a progress bar. Its frame is the dimension line under
    a hatched mark that spans it; the highlight covers the mark from the left
    as the seconds run out, so what stays is the time left."""
    track = TABLE_W - 2 * BAR_END
    tick = lambda x: rect(x, MARK_H - 1, 1, BAR_H - MARK_H + 1, INK2)
    d = {
        "bar_w": svg(
            BAR_END,
            BAR_H,
            tick(0)
            + rect(0, LINE_Y, BAR_END, 1, INK2)
            + f'<path d="M1 {LINE_Y + 0.5}l9 -3.2v6.4z" fill="{INK2}"/>',
        ),
        "bar_e": svg(
            BAR_END,
            BAR_H,
            tick(BAR_END - 1)
            + rect(0, LINE_Y, BAR_END, 1, INK2)
            + f'<path d="M{BAR_END - 1} {LINE_Y + 0.5}l-9 -3.2v6.4z" fill="{INK2}"/>',
        ),
        # The mark lies on a strip of plain paper, so that the paper looks
        # the same where the highlight has covered it.
        "bar_c": svg(
            track,
            BAR_H,
            rect(0, 0, track, MARK_H, BACKGROUND)
            + hatch(1, 1, track - 2, MARK_H - 2, ACCENT, HATCH, 1.0, "mark")
            + f'<rect x="0.5" y="0.5" width="{track - 1}" height="{MARK_H - 1}" '
            f'fill="none" stroke="{ACCENT}" stroke-width="1"/>'
            + rect(0, LINE_Y, track, 1, INK2),
        ),
        # The highlight: paper over the mark, with the end of the mark at
        # its right edge. The south pieces leave the dimension line alone.
        "cover_c": svg(1, 1, rect(0, 0, 1, 1, BACKGROUND)),
        "cover_e": svg(1, MARK_H, rect(0, 0, 1, MARK_H, ACCENT)),
        "cover_s": svg(1, BAR_H - MARK_H, ""),
        "cover_se": svg(1, BAR_H - MARK_H, ""),
    }
    return d


def terminal_box():
    """The box of the console and the entry editor: black, with a border."""
    e = 12
    piece = lambda w, h, body: svg(w, h, rect(0, 0, w, h, CONSOLE) + body)
    return {
        "terminal_nw": piece(e, e, rect(0, 0, e, LINE, INK) + rect(0, 0, LINE, e, INK)),
        "terminal_n": piece(1, e, rect(0, 0, 1, LINE, INK)),
        "terminal_ne": piece(e, e, rect(0, 0, e, LINE, INK) + rect(e - LINE, 0, LINE, e, INK)),
        "terminal_w": piece(e, 1, rect(0, 0, LINE, 1, INK)),
        "terminal_c": piece(1, 1, ""),
        "terminal_e": piece(e, 1, rect(e - LINE, 0, LINE, 1, INK)),
        "terminal_sw": piece(e, e, rect(0, e - LINE, e, LINE, INK) + rect(0, 0, LINE, e, INK)),
        "terminal_s": piece(1, e, rect(0, e - LINE, 1, LINE, INK)),
        "terminal_se": piece(
            e, e, rect(0, e - LINE, e, LINE, INK) + rect(e - LINE, 0, LINE, e, INK)
        ),
    }


def drawings(note):
    d = {
        "background": svg(
            BACKGROUND_SIZE, BACKGROUND_SIZE, grid(BACKGROUND_SIZE, BACKGROUND_SIZE), BACKGROUND
        ),
        "plane": plane(PLANE_SCALE, PLANE_W, PLANE_H),
        "title": svg(
            TABLE_W,
            TITLE_H,
            text(TABLE_W / 2, 44, 46, "SKETCH LINUX", INK, weight=600, anchor="middle", spacing=0.8),
        ),
        "subtitle": svg(
            TABLE_W,
            SUBTITLE_H,
            text(TABLE_W / 2, 19, 17, "CHOOSE HOW TO START", INK2, anchor="middle", spacing=1.6),
        ),
        "head": head(note),
        "hints": hints(),
        # The menu box only makes room at the right for the scrollbar. Only
        # the thumb shows: the track would run on below the last entry.
        "menu_e": svg(SCROLL_BOX, 1, ""),
        "track_c": svg(1, 1, ""),
        "thumb_c": svg(1, 1, rect(0, 0, 1, 1, INK2)),
    }
    d |= rows()
    d |= countdown()
    d |= terminal_box()
    # The TYPE cell: the icon of the entry class and the column line.
    for name, body in ICONS.items():
        icon = (
            f'<g transform="translate({(TYPE_W - ICON) / 2} {(ROW - ICON) / 2}) '
            f'scale({ICON / 30})" fill="none" stroke="{INK}" stroke-width="1.6" '
            f'stroke-linecap="round" stroke-linejoin="round">{body}</g>'
        )
        d[f"icons/{name}"] = svg(TYPE_W, ROW, icon + rect(TYPE_W - 1, 0, 1, ROW, INK))
    return d


def splash():
    """The 800 x 600 background of the syslinux menu (BIOS boot), which draws
    its menu from the ninth text row (128 pixels) down."""
    w, h = 800, 600
    body = (
        grid(w, h)
        + plane(1.0, 72, 48).replace("<svg ", '<svg x="364" y="12" ', 1)
        + text(w / 2, 92, 34, "SKETCH LINUX", INK, weight=600, anchor="middle", spacing=0.6)
        + text(w / 2, 115, 14, "CHOOSE HOW TO START", INK2, anchor="middle", spacing=1.4)
    )
    return svg(w, h, body, BACKGROUND)


def spec(percent, pixels):
    """A GRUB position: `percent` of the screen plus `pixels`."""
    sign = "+" if pixels >= 0 else "-"
    return f"{percent}%{sign}{abs(round(pixels))}"


def theme_txt(f):
    at = lambda y: spec(TOP_PERCENT, TOP_PX + y)
    centred = lambda w: f"50%-{w // 2}"
    menu_left = TABLE_W // 2 + GUTTER
    menu_height = spec(100 - TOP_PERCENT, -(TOP_PX + Y_ROWS) - BOTTOM_ROOM)
    return f"""# Sketch boot menu. Generated by grub/render.py.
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

+ image {{
	left = {centred(PLANE_W)}
	top = {at(0)}
	width = {PLANE_W}
	height = {PLANE_H}
	file = "plane.png"
}}

+ image {{
	left = {centred(TABLE_W)}
	top = {at(Y_TITLE)}
	width = {TABLE_W}
	height = {TITLE_H}
	file = "title.png"
}}

+ image {{
	left = {centred(TABLE_W)}
	top = {at(Y_SUBTITLE)}
	width = {TABLE_W}
	height = {SUBTITLE_H}
	file = "subtitle.png"
}}

# The countdown. GRUB hides both parts at the first key.
+ progress_bar {{
	id = "__timeout__"
	left = {centred(TABLE_W)}
	top = {at(Y_BAR)}
	width = {TABLE_W}
	height = {BAR_H}
	bar_style = "bar_*.png"
	highlight_style = "cover_*.png"
	highlight_overlay = false
}}

+ label {{
	id = "__timeout__"
	left = 0
	width = 100%
	top = {at(Y_LABEL)}
	height = 24
	align = "center"
	text = "STARTS IN %d S"
	font = "{f['count']}"
	color = "{INK2}"
}}

+ image {{
	left = {centred(TABLE_W)}
	top = {at(Y_HEAD)}
	width = {TABLE_W}
	height = {HEAD_H}
	file = "head.png"
}}

# The entries, under the head. The menu starts GUTTER pixels left of the
# table, for the pointer, and ends after the scrollbar.
+ boot_menu {{
	left = 50%-{menu_left}
	width = {GUTTER + TABLE_W + SCROLL_PAD + SCROLL_BOX}
	top = {at(Y_ROWS)}
	height = {menu_height}
	item_font = "{f['item']}"
	item_color = "{INK}"
	selected_item_font = "{f['item']}"
	selected_item_color = "{ACCENT}"
	item_height = {ROW}
	item_spacing = 1
	item_padding = 0
	item_icon_space = {ICON_SPACE}
	icon_width = {TYPE_W}
	icon_height = {ROW}
	item_pixmap_style = "item_*.png"
	selected_item_pixmap_style = "select_*.png"
	menu_pixmap_style = "menu_*.png"
	scrollbar = true
	scrollbar_width = {SCROLL_W}
	scrollbar_slice = "east"
	scrollbar_left_pad = {SCROLL_PAD}
	scrollbar_frame = "track_*.png"
	scrollbar_thumb = "thumb_*.png"
}}

+ image {{
	left = {centred(HINTS_W)}
	top = 100%-52
	width = {HINTS_W}
	height = {HINTS_H}
	file = "hints.png"
}}
"""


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

    # The version and the machine go at the right of the head of the table.
    note = " · ".join(s for s in (args.version, args.machine) if s)
    jobs = [(name, body, os.path.join(args.out, f"{name}.png")) for name, body in drawings(note).items()]
    if args.splash:
        jobs.append(("splash", splash(), args.splash))

    font_args = ["--skip-system-fonts"]
    for f in font_files.values():
        font_args += ["--use-font-file", f]
    with tempfile.TemporaryDirectory() as tmp:
        for name, body, dst in jobs:
            src = os.path.join(tmp, name.replace("/", "-") + ".svg")
            with open(src, "w") as f:
                f.write(body)
            subprocess.run([args.resvg, *font_args, src, dst], check=True)

    fonts = {}
    for key, file_key, size in FONTS:
        out = os.path.join(args.out, f"sketch-{key}.pf2")
        subprocess.run(
            [args.mkfont, "-s", str(size), "-r", FONT_RANGE, "-o", out, font_files[file_key]],
            check=True,
        )
        # GRUB finds a font by the name in its NAME section.
        with open(out, "rb") as f:
            data = f.read()
        i = data.index(b"NAME")
        n = int.from_bytes(data[i + 4 : i + 8], "big")
        fonts[key] = data[i + 8 : i + 8 + n].rstrip(b"\0").decode()

    with open(os.path.join(args.out, "theme.txt"), "w") as f:
        f.write(theme_txt(fonts))


if __name__ == "__main__":
    main()
