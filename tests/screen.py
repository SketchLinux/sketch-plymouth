# Helpers for the boot screen tests: screenshots, and checks of where the
# theme's colours are on them. Positions follow the layout in theme/render.py.

import os
import time

import numpy
from PIL import Image


def is_amber(a):
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    return (r > 200) & (g > 130) & (g < 210) & (b < 90)


def is_ink(a):
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    return (r > 110) & (r < 200) & (g > 190) & (b > 220)


class Shot:
    def __init__(self, path):
        self.pixels = numpy.asarray(Image.open(path).convert("RGB")).astype(int)
        self.height, self.width = self.pixels.shape[:2]


def grab(machine, name):
    machine.screenshot(name)
    return Shot(os.path.join(machine.out_dir, name + ".png"))


def unit_for(w, h):
    """Pixels per drawing unit that the script picks for a w x h screen."""
    ratio = min(w / 640, h / 400)
    units = [4, 3, 2]
    for i, k in enumerate(units):
        if (k <= ratio or i == len(units) - 1) and w >= 288 * k and h >= 244 * k:
            return k
    return None


def find(img, test, box=None):
    """Bounding box (x0, y0, x1, y1) of the pixels that pass `test`, or None."""
    x0, y0, x1, y1 = box or (0, 0, img.width, img.height)
    x0, y0 = max(0, x0), max(0, y0)
    x1, y1 = min(img.width, x1), min(img.height, y1)
    if x0 >= x1 or y0 >= y1:
        return None
    ys, xs = numpy.nonzero(test(img.pixels[y0:y1, x0:x1]))
    if len(xs) == 0:
        return None
    return (x0 + xs.min(), y0 + ys.min(), x0 + xs.max() + 1, y0 + ys.max() + 1)


def runs(img, test, y):
    """Number of runs of pixels that pass `test` along row y."""
    row = test(img.pixels[y]).astype(int)
    return int(numpy.count_nonzero(numpy.diff(numpy.concatenate(([0], row))) == 1))


def region(img, k, x0, y0, w, h):
    """A box in drawing units relative to the screen centre, in pixels."""
    cx, cy = img.width // 2, img.height // 2
    return (cx + x0 * k, cy + y0 * k, cx + (x0 + w) * k, cy + (y0 + h) * k)


def inside(inner, outer):
    return (
        inner[0] >= outer[0]
        and inner[1] >= outer[1]
        and inner[2] <= outer[2]
        and inner[3] <= outer[3]
    )


def wait_for_screen(machine, name, check, timeout=180):
    """Take screenshots until `check(img)` is true; return that screenshot."""
    end = time.monotonic() + timeout
    while True:
        img = grab(machine, name)
        if check(img):
            return img
        if time.monotonic() > end:
            raise Exception(f"{machine.name}: screen '{name}' did not appear")
        time.sleep(1)


# The drawn states of the theme.


def shows_progress(img):
    """The mark runs along the dimension line, and nothing else is amber."""
    k = unit_for(img.width, img.height)
    mark = find(img, is_amber)
    return k is not None and mark is not None and inside(mark, region(img, k, -122, 44, 248, 13))


def shows_field(img):
    """The passphrase field is drawn, without the mark."""
    k = unit_for(img.width, img.height)
    if k is None:
        return False
    field = find(img, is_ink, region(img, k, -104, 42, 208, 40))
    return field is not None and field[2] - field[0] > 150 * k and find(img, is_amber, region(img, k, -130, 40, 260, 20)) is None


def dots_in_field(img, expected):
    """`expected` dots, all inside the field box."""
    k = unit_for(img.width, img.height)
    field = region(img, k, -102, 44, 204, 36)
    dots = find(img, is_amber)
    row = img.height // 2 + 61 * k
    return dots is not None and inside(dots, field) and runs(img, is_amber, row) == expected


def shows_text_only(img):
    """The plain screen: some text in the ink colour, and nothing amber."""
    return find(img, is_amber) is None and find(img, is_ink) is not None


def release_boot_screen(machine):
    machine.succeed("touch /run/release-boot-screen")


def plane_faces(img):
    """'right' at start-up, 'left' at power-off: the nose reaches further
    from the centre than the tail."""
    k = unit_for(img.width, img.height)
    plane = find(img, is_ink, region(img, k, -80, -84, 160, 104))
    if plane is None:
        return None
    cx = img.width // 2
    return "right" if plane[2] - cx > cx - plane[0] else "left"
