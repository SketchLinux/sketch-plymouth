# VM tests of the boot screen. Each test takes screenshots of the states it
# goes through; they are in the test's output.
{ pkgs, module }:

let
  inherit (pkgs) lib;

  helpers = builtins.readFile ./screen.py;

  label = "PASSPHRASE FOR rpool";
  hint = "or insert the ZFSKEY stick";
  passphrase = "supersecret";

  # QEMU's standard VGA tells the guest its screen size through EDID; the
  # width must be a multiple of 8.
  screen = width: height: {
    virtualisation.qemu.options = [
      "-vga none"
      "-device VGA,edid=on,xres=${toString width},yres=${toString height},vgamem_mb=64"
    ];
  };

  common =
    { pkgs, ... }:
    {
      imports = [ module ];
      networking.hostName = "sketch";
      sketch.plymouth = { inherit label hint; };
      boot.initrd.kernelModules = [ "bochs" ];
      # The test machines also have a serial console, on which Plymouth would
      # show the boot messages in place of the theme.
      boot.kernelParams = [ "plymouth.ignore-serial-consoles" ];
      virtualisation.memorySize = 1024;

      # Keep the boot screen up until the test has taken its pictures, and
      # keep the power-off screen up for a few seconds.
      systemd.services.hold-boot-screen = {
        wantedBy = [ "multi-user.target" ];
        before = [
          "plymouth-quit.service"
          "plymouth-quit-wait.service"
        ];
        serviceConfig = {
          Type = "oneshot";
          RemainAfterExit = true;
          ExecStart = pkgs.writeShellScript "hold-boot-screen" ''
            for _ in $(seq 600); do
              [ -e /run/release-boot-screen ] && exit 0
              sleep 0.5
            done
          '';
          ExecStop = "${pkgs.coreutils}/bin/sleep 8";
          TimeoutStartSec = 400;
        };
      };
    };

  runTest =
    test:
    pkgs.testers.runNixOSTest (
      test
      // {
        extraPythonPackages = p: [
          p.numpy
          p.pillow
        ];
        testScript =
          if lib.isFunction test.testScript then
            lib.setFunctionArgs (args: helpers + test.testScript args) (lib.functionArgs test.testScript)
          else
            helpers + test.testScript;
      }
    );

  # A machine that boots once from its disk, makes an encrypted ZFS pool
  # and then boots with its root file system on that pool.
  zfsRoot =
    { name, theme }:
    runTest {
      inherit name;
      nodes.machine =
        { lib, ... }:
        {
          imports = [
            common
            (screen 1920 1080)
          ];
          sketch.plymouth.package = lib.mkIf (theme != null) theme;
          virtualisation = {
            emptyDiskImages = [ 1024 ];
            useBootLoader = true;
            useEFIBoot = true;
            # The new root file system is empty; the store comes from the host.
            mountHostNixStore = true;
          };
          boot.loader.systemd-boot.enable = true;
          boot.loader.timeout = 0;
          boot.supportedFilesystems = [ "zfs" ];
          networking.hostId = "8425e349";
          boot.zfs.devNodes = "/dev/disk/by-uuid";
          specialisation.zfsroot.configuration = {
            virtualisation.fileSystems."/" = lib.mkForce {
              device = "rpool/root";
              fsType = "zfs";
            };
          };
        };
      testScript =
        { nodes, ... }:
        let
          zfsroot = nodes.machine.specialisation.zfsroot.configuration.system.build.toplevel;
          themed = theme == null;
        in
        ''
          themed = ${if themed then "True" else "False"}

          machine.start()
          machine.wait_for_unit("multi-user.target")
          machine.succeed(
              "echo -n ${passphrase} | zpool create -O encryption=on -O keyformat=passphrase "
              + "-O keylocation=prompt -O mountpoint=none rpool /dev/vdb",
              "zfs create -o mountpoint=legacy rpool/root",
              "${zfsroot}/bin/switch-to-configuration boot",
              "sync",
              "zpool export rpool",
          )
          machine.crash()
          machine.start()

          with subtest("the prompt appears"):
              wait_for_screen(machine, "passphrase", shows_field if themed else shows_text_only)

          with subtest("the marks stay in the field"):
              machine.send_chars("x" * 20)
              if themed:
                  wait_for_screen(machine, "passphrase-full", lambda img: dots_in_field(img, 13))
              else:
                  # Let the keys arrive before the picture.
                  time.sleep(2)
                  img = wait_for_screen(machine, "passphrase-full", shows_text_only)
                  text = find(img, is_ink)
                  assert text[0] > 0 and text[2] < img.width, "the text prompt is wider than the screen"
              for _ in range(20):
                  machine.send_key("backspace")
              if themed:
                  wait_for_screen(machine, "passphrase-empty", lambda img: shows_field(img) and find(img, is_amber) is None)

          with subtest("the passphrase unlocks the pool"):
              machine.send_chars("${passphrase}")
              if themed:
                  wait_for_screen(machine, "passphrase-typed", lambda img: dots_in_field(img, ${toString (lib.stringLength passphrase)}))
              machine.send_chars("\n")
              if themed:
                  wait_for_screen(machine, "starting", shows_progress)
              release_boot_screen(machine)
              machine.wait_for_unit("multi-user.target")
              machine.succeed(
                  "findmnt -no FSTYPE / | grep -x zfs",
                  "zfs get -Ho value keystatus rpool | grep -x available",
              )
        '';
    };

  # The theme with one of its drawings missing.
  brokenTheme =
    (pkgs.callPackage ../nix/package.nix {
      inherit label hint;
      host = "sketch";
    }).overrideAttrs
      {
        postBuild = ''
          rm "$themeDir"/*/plane.png
        '';
      };

  resolutions = [
    [
      1024
      768
    ]
    # The nearest size to 1366 x 768 that the standard VGA can show.
    [
      1360
      768
    ]
    [
      1920
      1080
    ]
    [
      2560
      1600
    ]
    [
      3840
      2160
    ]
    [
      1200
      1920
    ]
    # Too small for the drawing: the plain screen.
    [
      640
      480
    ]
  ];
  nodeName = r: "screen_${toString (lib.elemAt r 0)}x${toString (lib.elemAt r 1)}";
in
{
  # Boots with the theme to multi-user, then powers off.
  boot = runTest {
    name = "sketch-plymouth-boot";
    nodes.machine = {
      imports = [
        common
        (screen 1920 1080)
      ];
    };
    testScript = ''
      machine.start()
      img = wait_for_screen(machine, "starting", shows_progress)
      assert plane_faces(img) == "right"
      release_boot_screen(machine)
      machine.wait_for_unit("multi-user.target")
      machine.wait_until_fails("pidof plymouthd")
      machine.succeed("grep -x Theme=sketch /etc/plymouth/plymouthd.conf")

      machine.execute("systemctl --no-block poweroff")
      img = wait_for_screen(machine, "power-off", lambda img: shows_progress(img) and plane_faces(img) == "left")
      machine.wait_for_shutdown()
    '';
  };

  zfs-passphrase = zfsRoot {
    name = "sketch-plymouth-zfs-passphrase";
    theme = null;
  };

  broken-theme = zfsRoot {
    name = "sketch-plymouth-broken-theme";
    theme = brokenTheme;
  };

  # Every state on screens of several sizes, one machine after the other.
  resolutions = runTest {
    name = "sketch-plymouth-resolutions";
    nodes = lib.listToAttrs (
      map (r: {
        name = nodeName r;
        value = {
          imports = [
            common
            (screen (lib.elemAt r 0) (lib.elemAt r 1))
          ];
          virtualisation.memorySize = lib.mkForce 768;
        };
      }) resolutions
    );
    testScript = ''
      screens = [${
        lib.concatMapStringsSep ", " (
          r: "(${nodeName r}, ${toString (lib.elemAt r 0)}, ${toString (lib.elemAt r 1)})"
        ) resolutions
      }]
      for m, w, h in screens:
          size = f"{w}x{h}"
          themed = unit_for(w, h) is not None
          with subtest(size):
              m.start()
              img = wait_for_screen(m, f"{size}-starting", shows_progress if themed else (lambda img: find(img, is_amber) is None))
              assert (img.width, img.height) == (w, h), f"screen is {img.width}x{img.height}"

              m.succeed("systemd-run --unit=ask -p StandardOutput=file:/run/answer plymouth ask-for-password --prompt='Enter key for rpool:'")
              wait_for_screen(m, f"{size}-passphrase", shows_field if themed else shows_text_only)
              m.send_chars("x" * 20)
              if themed:
                  wait_for_screen(m, f"{size}-passphrase-full", lambda img: dots_in_field(img, 13))
              else:
                  time.sleep(2)
                  grab(m, f"{size}-passphrase-full")
              m.send_chars("\n")
              m.wait_until_succeeds("grep -x xxxxxxxxxxxxxxxxxxxx /run/answer")

              release_boot_screen(m)
              m.wait_for_unit("multi-user.target")
              m.execute("systemctl --no-block poweroff")
              if themed:
                  wait_for_screen(m, f"{size}-power-off", lambda img: shows_progress(img) and plane_faces(img) == "left")
              m.wait_for_shutdown()
    '';
  };
}
