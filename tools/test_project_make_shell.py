"""Recipes stop at their first failing command, on GNU Make 3.81 (macOS) as on Make 4 (#339).
Make 3.81 ignores .SHELLFLAGS (new in 3.82), so the template's `-eu -o pipefail` never applied.
Run with: make check-design."""

from __future__ import annotations

import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MACOS_MAKE = "/usr/bin/make"


def make_version(make: str) -> str:
    out = subprocess.run([make, "--version"], capture_output=True, text=True, check=False)
    return out.stdout.splitlines()[0] if out.stdout else ""


def run_recipe(recipe: str, *args: str, make: str = "make") -> subprocess.CompletedProcess[str]:
    """Run `make target` on a temporary makefile that includes the repository's own Makefile
    (so its SHELL settings and mk/*.mk apply) and adds one target with the given recipe."""
    with tempfile.TemporaryDirectory() as tmp:
        makefile = Path(tmp) / "recipe.mk"
        makefile.write_text(f"include {ROOT / 'Makefile'}\n\ntarget:\n\t{recipe}\n", "utf-8")
        return subprocess.run(
            [make, "-f", str(makefile), *args, "target"],
            cwd=ROOT, capture_output=True, text=True, check=False,
        )


class FailingCommandsFailTheTarget(unittest.TestCase):
    def assert_fails(self, recipe: str, *args: str, make: str = "make") -> None:
        result = run_recipe(recipe, *args, make=make)
        self.assertNotEqual(result.returncode, 0, f"`{recipe}` passed:\n{result.stdout}{result.stderr}")

    def test_a_failing_first_command_fails_the_target(self) -> None:
        # Working: `false` exits 1; with -e the shell stops there, so `true` never runs and make fails.
        # Source: the Makefile's SHELL and .SHELLFLAGS (-e), on whichever make runs the suite.
        self.assert_fails("false; true")

    def test_the_381_guard_fails_a_failing_first_command(self) -> None:
        # Make 4 takes the 3.81 guard when MAKE_VERSION is overridden on the command line.
        self.assert_fails("false; true", "MAKE_VERSION=3.81")

    def test_a_failing_pipe_fails_the_target(self) -> None:
        # Working: in `false | true` the last command succeeds; only pipefail makes the pipe fail.
        self.assert_fails("false | true")
        self.assert_fails("false | true", "MAKE_VERSION=3.81")

    @unittest.skipUnless(
        Path(MACOS_MAKE).exists() and "3.81" in make_version(MACOS_MAKE),
        "needs the real GNU Make 3.81 at /usr/bin/make (macOS); CI and the agent sandbox have Make 4",
    )
    def test_real_make_381_fails_a_failing_first_command(self) -> None:
        for recipe in ("false; true", "false | true", "echo $$MAKE_381_UNSET_VARIABLE"):
            with self.subTest(recipe=recipe):
                self.assert_fails(recipe, make=MACOS_MAKE)

    @unittest.skipUnless(
        shutil.which("gmake") and "GNU Make 4" in make_version("gmake"),
        "needs GNU Make 4 as gmake (Homebrew on macOS)",
    )
    def test_real_make_4_fails_a_failing_first_command(self) -> None:
        for recipe in ("false; true", "false | true", "echo $$MAKE_4_UNSET_VARIABLE"):
            with self.subTest(recipe=recipe):
                self.assert_fails(recipe, make="gmake")


if __name__ == "__main__":
    unittest.main()
