{
  description = "Sketch Linux boot screen for Plymouth";

  inputs.nixpkgs.url = "github:NixOS/nixpkgs/nixos-unstable";

  outputs =
    { self, nixpkgs }:
    let
      systems = [
        "x86_64-linux"
        "aarch64-linux"
      ];
      forAllSystems = f: nixpkgs.lib.genAttrs systems (system: f nixpkgs.legacyPackages.${system});
    in
    {
      packages = forAllSystems (pkgs: {
        default = pkgs.callPackage ./nix/package.nix { };
        # The boot menu of an image, in the same drawing.
        grub-theme = pkgs.callPackage ./grub/package.nix { };
      });

      nixosModules.default = ./nix/module.nix;

      checks.x86_64-linux =
        let
          pkgs = nixpkgs.legacyPackages.x86_64-linux;
          # An aarch64 system with the module, evaluated but not built.
          aarch64 = nixpkgs.lib.nixosSystem {
            modules = [
              self.nixosModules.default
              {
                nixpkgs.hostPlatform = "aarch64-linux";
                boot.loader.grub.enable = false;
                fileSystems."/" = {
                  device = "/dev/disk/by-label/nixos";
                  fsType = "ext4";
                };
                system.stateVersion = "26.11";
              }
            ];
          };
        in
        import ./tests {
          inherit pkgs;
          module = self.nixosModules.default;
        }
        // {
          package = self.packages.x86_64-linux.default;
          grub-theme = self.packages.x86_64-linux.grub-theme;
          eval-aarch64 = pkgs.writeText "eval-aarch64" (
            builtins.unsafeDiscardStringContext aarch64.config.system.build.toplevel.drvPath
          );
        };

      formatter = forAllSystems (pkgs: pkgs.nixfmt-tree);
    };
}
