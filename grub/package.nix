{
  lib,
  stdenvNoCC,
  buildPackages,
  python3,
  resvg,
  barlow,
  b612,
  # Text drawn into the title block at build time.
  version ? "",
  machine ? "",
}:

# The Sketch boot menu: a GRUB theme (isoImage.grubTheme takes this
# directory) and, as splash.png in it, the background of the syslinux menu
# (isoImage.splashImage).
stdenvNoCC.mkDerivation {
  pname = "sketch-grub-theme";
  version = "0.1.0";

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
      --font display=${barlow}/share/fonts/truetype/BarlowCondensed-Regular.ttf \
      --font display-bold=${barlow}/share/fonts/truetype/BarlowCondensed-Bold.ttf \
      --font mono=${b612}/share/fonts/truetype/B612Mono-Regular.ttf \
      --version ${lib.escapeShellArg version} \
      --machine ${lib.escapeShellArg machine} \
      --splash "$out/splash.png"
    runHook postBuild
  '';

  dontInstall = true;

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
