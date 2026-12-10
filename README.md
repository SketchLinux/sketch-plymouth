# Sketch Plymouth

The boot screen of [Sketch Linux](https://github.com/SketchLinux/sketch): a
small drawing sheet with the paper plane at its centre, a mark that moves
along a dimension line while the system starts or powers off, and the field
for the disk passphrase. It has no progress percentage, because boot progress
is only an estimate.

## Use

Add the flake as an input and import its module. The module turns on
Plymouth with this theme; set `sketch.plymouth.enable = false` to turn it off.

```nix
{
  inputs.sketch-plymouth.url = "github:SketchLinux/sketch-plymouth";

  outputs = { nixpkgs, sketch-plymouth, ... }: {
    nixosConfigurations.sketch = nixpkgs.lib.nixosSystem {
      modules = [
        sketch-plymouth.nixosModules.default
        {
          sketch.plymouth.label = "PASSPHRASE FOR rpool";
          sketch.plymouth.hint = "or insert the key stick";
        }
      ];
    };
  };
}
```

| Option | Default | Text |
| :--- | :--- | :--- |
| `sketch.plymouth.label` | `"PASSPHRASE"` | Above the passphrase field |
| `sketch.plymouth.hint` | `""` | Below the passphrase field |
| `sketch.plymouth.host` | `networking.hostName` | Title block |
| `sketch.plymouth.kernel` | kernel version | Title block |
| `sketch.plymouth.machine` | processor name | Title block |

An empty text is not shown.

Plymouth can draw only when the initrd has a graphics driver. Most UEFI
computers give it one through the firmware frame buffer. Otherwise, add the
driver of the graphics card to `boot.initrd.kernelModules`.

## How it works

The drawings are vectors in [`theme/render.py`](theme/render.py). At build
time they become PNG files at three scales (1x, 1.5x and 2x, that is 2, 3
and 4 pixels for each unit of a 640 by 400 sheet), with the text already
drawn in Barlow Condensed and B612 Mono. The text in the title block and
around the passphrase field comes from the module options, so a change to
them, or a new kernel, builds the theme again.

At boot, the Plymouth script [`theme/sketch.script`](theme/sketch.script)
picks the largest scale that fits the screen, loads the images and checks
their sizes. If an image is missing or the screen is too small, it shows a
plain text screen in the font of the initrd. Plymouth reads the keyboard and
sends the passphrase on, so the prompt continues to work when the theme
cannot draw.

The passphrase field shows at most as many marks as fit in it. After that,
the row stays full.

## Boot menu

`packages.<system>.grub-theme` is the boot menu of an image: a GRUB theme
for UEFI and, as `splash.png` in it, the background of the syslinux menu for
BIOS. It is a sheet of grid paper with the paper plane, the countdown and a
table of the entries at its centre, in the light colours of the installer and
the website. The countdown is the dimension line of the boot screen with a
hatched mark that shortens as the seconds run out.

`grub/render.py` draws the pieces with resvg, converts the fonts with
`grub-mkfont` and writes `theme.txt`, which places them in pixels and in
percents of the screen. GRUB draws its fonts without smoothing, so all fixed
text is drawn into the images; GRUB's fonts draw only the entry titles and
the seconds. The head of the table shows the `version` and `machine`
arguments of the package.

```nix
isoImage.grubTheme = theme;
isoImage.splashImage = "${theme}/splash.png";
isoImage.syslinuxTheme = theme.syslinuxTheme;
```

`syslinuxTheme` (from `grub/syslinux.cfg`) sets the layout and colours of
the syslinux menu to match the splash.

If GRUB cannot load the theme, it shows its own text menu, so the image
still boots.

## Tests

The VM tests need KVM:

```sh
nix build .#checks.x86_64-linux.boot            # starts, then powers off
nix build .#checks.x86_64-linux.zfs-passphrase  # root on an encrypted ZFS pool
nix build .#checks.x86_64-linux.broken-theme    # the same with an image missing
nix build .#checks.x86_64-linux.resolutions     # seven screen sizes
```

Each test keeps its screenshots in `result/`.

## License

Licensed under either of MIT ([LICENSE-MIT](LICENSE-MIT)) or Apache-2.0
([LICENSE-APACHE](LICENSE-APACHE)) at your option, without warranty of any
kind.
