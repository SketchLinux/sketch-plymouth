{
  lib,
  stdenvNoCC,
  buildPackages,
  python3,
  resvg,
  barlow,
  b612,
  # Text drawn at the right of the head of the menu at build time.
  version ? "",
  machine ? "",
}:

# The Sketch boot menu: a GRUB theme (isoImage.grubTheme takes this
# directory) and, as splash.png in it, the background of the syslinux menu
# (isoImage.splashImage), whose layout and colours are in syslinuxTheme
# (isoImage.syslinuxTheme).
stdenvNoCC.mkDerivation {
  pname = "sketch-grub-theme";
  version = "0.2.0";

  src = lib.fileset.toSource {
    root = ./.;
    fileset = ./render.py;
  };

  nativeBuildInputs = [
    python3
    resvg
    buildPackages.grub2
  ];

  buildPhase = ''
    runHook preBuild
    python3 render.py \
      --out "$out" \
      --resvg ${lib.getExe resvg} \
      --mkfont grub-mkfont \
      --font medium=${barlow}/share/fonts/truetype/BarlowCondensed-Medium.ttf \
      --font semibold=${barlow}/share/fonts/truetype/BarlowCondensed-SemiBold.ttf \
      --font mono=${b612}/share/fonts/truetype/B612Mono-Regular.ttf \
      --version ${lib.escapeShellArg version} \
      --machine ${lib.escapeShellArg machine} \
      --splash "$out/splash.png"
    runHook postBuild
  '';

  dontInstall = true;

  passthru.syslinuxTheme = builtins.readFile ./syslinux.cfg;

  meta = {
    description = "Sketch Linux boot menu for GRUB and syslinux";
    homepage = "https://github.com/SketchLinux/sketch-plymouth";
    license = with lib.licenses; [
      mit
      asl20
    ];
    platforms = lib.platforms.linux;
  };
}
