{
  description = "autocrank-spools: reproducible corpus converters, tests, and full-corpus audit gate for autocrank .spool packs";

  inputs = {
    nixpkgs.url = "github:NixOS/nixpkgs/nixos-unstable";
  };

  outputs = { self, nixpkgs }:
    let
      systems = [ "x86_64-linux" "aarch64-linux" "aarch64-darwin" ];
      forAllSystems = f: nixpkgs.lib.genAttrs systems (system: f system nixpkgs.legacyPackages.${system});

      mkPython = pkgs:
        pkgs.python3.withPackages (ps: [
          ps.sympy
          ps.mpmath
          ps.numpy
          ps.scipy
        ]);
    in
    {
      devShells = forAllSystems (system: pkgs:
        let
          basePackages = [
            (mkPython pkgs)
            pkgs.nodejs
            pkgs.sqlite
            pkgs.duckdb
            pkgs.git
            pkgs.curl
          ];
        in
        {
          default = pkgs.mkShell {
            packages = basePackages;
            shellHook = ''
              if [ -t 1 ] && [ -t 2 ]; then
                echo "autocrank-spools shell ready (python3 + sympy/mpmath + nodejs + sqlite + duckdb)" >&2
              fi
            '';
          };
          qa = pkgs.mkShell {
            packages = basePackages ++ pkgs.lib.optionals pkgs.stdenv.hostPlatform.isLinux [ pkgs.chromium ];
            shellHook = ''
              if [ -t 1 ] && [ -t 2 ]; then
                echo "autocrank-spools QA shell ready (+ chromium for live browser checks)" >&2
              fi
            '';
          };
        });
    };
}
