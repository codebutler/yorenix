"""python3 -m unittest channel_roots_test   (in scripts/)"""

import os
import pathlib
import re
import subprocess
import sys
import tempfile
import unittest

HERE = pathlib.Path(__file__).parent
MMU = "/nix/store/" + "1" * 32 + "-wasm-system"
NOMMU = "/nix/store/" + "2" * 32 + "-wasm-system"
DRV = "/nix/store/" + "3" * 32 + "-guest-cc.drv"
OUT = "/nix/store/" + "4" * 32 + "-guest-cc"


def package(name="guest-cc", drv=DRV, out=OUT, output=None):
    return (
        f'  {name} = {{ type = "derivation"; name = "guest-cc"; system = "wasm32-linux";'
        f' drvPath = "{drv}"; outPath = "{out}"; out = {{ outPath = "{output or out}"; }};'
        ' outputs = [ "out" ]; };'
    )


def run(*lines, args=()):
    return subprocess.run(
        [sys.executable, HERE / "channel-roots.py", MMU, NOMMU, *args],
        input="\n".join(["{", *lines, "}"]) + "\n",
        capture_output=True,
        text=True,
    )


class ChannelRoots(unittest.TestCase):
    def test_lists_systems_and_packages(self):
        self.assertEqual(
            run(package()).stdout.splitlines(),
            [
                f"linux-system-mmu {MMU}",
                f"linux-system-nommu {NOMMU}",
                f"linux-package-guest-cc {OUT}",
                f"linux-package-guest-cc-drv {DRV}",
            ],
        )
        self.assertNotIn(".drv", run(package(), args=["--no-drvs"]).stdout)

    def test_refuses_the_whole_catalog_for_one_path(self):
        with tempfile.TemporaryDirectory() as folder:
            mark = os.path.join(folder, "mark")
            for text in (
                f"{OUT}'; touch {mark}; '",
                f'{OUT}"; touch {mark}; "',
                f"{OUT};touch",
                f"{OUT}$(touch {mark})",
                f"{OUT}`touch {mark}`",
                f"{OUT}\ntouch {mark}",
                f"{OUT}\n",
                f"{OUT} --option",
                "--option",
                "/nix/store/../../etc/passwd",
                "/nix/store/" + "e" * 32 + "-guest-cc",
                "/nix/store/" + "4" * 32 + "-" + "a" * 212,
                "",
            ):
                for line in (
                    package(out=text),
                    package(output=text or " "),
                    package(drv=text + ".drv"),
                    package(name=text),
                ):
                    with self.subTest(line=line):
                        result = run(package("good"), line)
                        self.assertNotEqual(result.returncode, 0)
                        self.assertEqual(result.stdout, "")
            self.assertFalse(os.path.exists(mark))

    def test_a_deriver_ends_in_drv(self):
        self.assertNotEqual(run(package(drv=OUT)).returncode, 0)

    def test_the_publish_evaluates_no_text(self):
        script = (HERE / "publish-linux-channel.sh").read_text()
        code = [line for line in script.splitlines() if not line.lstrip().startswith("#")]
        self.assertEqual(
            [line for line in code if re.search(r'(^|[\s(;&|])(eval\s+["\'$]|(ba)?sh\s+-c)', line)],
            [],
        )


if __name__ == "__main__":
    unittest.main()
