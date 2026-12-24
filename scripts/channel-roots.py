#!/usr/bin/env python3
"""What the binary cache has to keep for a Linux channel.

  channel-roots.py <mmu system> <nommu system> [--no-drvs] < pkgs.nix

Prints one "<pin name> <store path>" per line: both systems, and for each
package of the catalog its output and its .drv (`nix-env -iA` substitutes the
deriver first).

The catalog may be the published one, so it is data from elsewhere: every line
has to be exactly a package, and every path wholly a store path. The first that
is not ends the program with nothing printed.
"""

import re
import sys

# Nix's own alphabet and longest name: anything else is no store path to nix.
STORE_PATH = re.compile(
    r"/nix/store/[0-9abcdfghijklmnpqrsvwxyz]{32}-[0-9A-Za-z+._?=-]{1,211}", re.ASCII
)
PACKAGE = re.compile(
    r'  ([0-9A-Za-z][0-9A-Za-z._+-]*) = \{ type = "derivation"; name = "[^"\\$]*";'
    r' system = "[0-9a-z_-]+"; drvPath = "([^"]*)"; outPath = "([^"]*)";'
    r' out = \{ outPath = "([^"]*)"; \}; outputs = \[ "out" \]; \};',
    re.ASCII,
)


class Refused(Exception):
    pass


def store_path(text, ending=""):
    if not STORE_PATH.fullmatch(text) or not text.endswith(ending):
        raise Refused(f"not a store path: {text!r}")
    return text


def channel_roots(catalog, mmu, nommu, drvs=True):
    roots = [
        ("linux-system-mmu", store_path(mmu)),
        ("linux-system-nommu", store_path(nommu)),
    ]
    lines = catalog.strip("\n").split("\n")
    if len(lines) < 3 or lines[0] != "{" or lines[-1] != "}":
        raise Refused("pkgs.nix is not a list of packages")
    for line in lines[1:-1]:
        package = PACKAGE.fullmatch(line)
        if not package:
            raise Refused(f"not a package: {line!r}")
        name, drv, out, output = package.groups()
        store_path(drv, ".drv")
        if store_path(out) != store_path(output):
            raise Refused(f"two outputs for {name}")
        roots.append((f"linux-package-{name}", out))
        if drvs:
            roots.append((f"linux-package-{name}-drv", drv))
    return roots


if __name__ == "__main__":
    systems = [argument for argument in sys.argv[1:] if argument != "--no-drvs"]
    if len(systems) != 2:
        sys.exit(__doc__)
    try:
        found = channel_roots(sys.stdin.read(), *systems, "--no-drvs" not in sys.argv)
    except Refused as error:
        sys.exit(f"ERROR: {error}")
    for name, path in found:
        print(name, path)
