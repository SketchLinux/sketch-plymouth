{
  lib,
  stdenvNoCC,
  python3,
  resvg,
  barlow,
  b612,
  # Text drawn into the images at build time.
  label ? "PASSPHRASE",
  hint ? "",
  host ? "",
  kernel ? "",
  machine ? "",
}:

stdenvNoCC.mkDerivation {
  pname = "sketch-plymouth";
  version = "0.1.0";

  src = lib.fileset.toSource {
    root = ../theme;
    fileset = ../theme;
  };

  nativeBuildInputs = [
    python3
    resvg
  ];

  buildPhase = ''
    runHook preBuild
    themeDir=$out/share/plymouth/themes/sketch
    python3 render.py \
      --out "$themeDir" \
      --script sketch.script \
      --resvg ${lib.getExe resvg} \
      --font ${barlow}/share/fonts/truetype/BarlowCondensed-Regular.ttf \
      --font ${barlow}/share/fonts/truetype/BarlowCondensed-Bold.ttf \
      --font ${b612}/share/fonts/truetype/B612Mono-Regular.ttf \
      --label ${lib.escapeShellArg label} \
      --hint ${lib.escapeShellArg hint} \
      --host ${lib.escapeShellArg host} \
      --kernel ${lib.escapeShellArg kernel} \
      --machine ${lib.escapeShellArg machine}
    substitute sketch.plymouth "$themeDir/sketch.plymouth" --subst-var themeDir
    runHook postBuild
  '';

  dontInstall = true;

  meta = {
    description = "Sketch Linux boot screen for Plymouth";
    homepage = "https://github.com/SketchLinux/sketch-plymouth";
    license = with lib.licenses; [
      mit
      asl20
    ];
    platforms = lib.platforms.linux;
  };
}
