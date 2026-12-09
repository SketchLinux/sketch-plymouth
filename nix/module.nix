{
  config,
  lib,
  pkgs,
  ...
}:

let
  cfg = config.sketch.plymouth;
in
{
  options.sketch.plymouth = {
    enable = lib.mkEnableOption "the Sketch boot screen" // {
      default = true;
      example = false;
    };

    label = lib.mkOption {
      type = lib.types.str;
      default = "PASSPHRASE";
      example = "PASSPHRASE FOR rpool";
      description = "Text above the passphrase field.";
    };

    hint = lib.mkOption {
      type = lib.types.str;
      default = "";
      example = "or insert the key stick";
      description = "Text below the passphrase field. Empty to show none.";
    };

    host = lib.mkOption {
      type = lib.types.str;
      default = config.networking.hostName;
      defaultText = lib.literalExpression "config.networking.hostName";
      description = "Host name in the title block. Empty to show none.";
    };

    kernel = lib.mkOption {
      type = lib.types.str;
      default = config.boot.kernelPackages.kernel.version;
      defaultText = lib.literalExpression "config.boot.kernelPackages.kernel.version";
      description = "Kernel version in the title block. Empty to show none.";
    };

    machine = lib.mkOption {
      type = lib.types.str;
      default = pkgs.stdenv.hostPlatform.uname.processor;
      defaultText = lib.literalExpression "pkgs.stdenv.hostPlatform.uname.processor";
      description = "Processor name in the title block. Empty to show none.";
    };

    package = lib.mkOption {
      type = lib.types.package;
      default = pkgs.callPackage ./package.nix {
        inherit (cfg)
          label
          hint
          host
          kernel
          machine
          ;
      };
      defaultText = lib.literalMD "the theme, drawn with the text options above";
      description = "Theme package. It must provide the `sketch` Plymouth theme.";
    };
  };

  config = lib.mkIf cfg.enable {
    boot.plymouth = {
      enable = true;
      theme = "sketch";
      themePackages = [ cfg.package ];
      # The theme picks its own scale from the screen size, so Plymouth must
      # give it the screen in physical pixels.
      extraConfig = ''
        DeviceScale=1
      '';
    };
  };
}
