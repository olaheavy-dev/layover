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


# make echoes each recipe line, so the marker is split with '' in the recipe: the shell prints
# REACHED, but the echoed recipe text does not contain that word.
AFTER = "echo REAC''HED"
SIMULATED_381 = ("MAKE_VERSION=3.81", ".SHELLFLAGS=-c")  # -c only: what Make 3.81 effectively runs
GOOD_RECIPE = """true; echo "it's ok: $$HOME" | cat; for i in 1 2; do echo $$i; done"""


class FailingCommandsFailTheTarget(unittest.TestCase):
    def assert_fails(self, recipe: str, *args: str, make: str = "make") -> None:
        result = run_recipe(recipe, *args, make=make)
        output = result.stdout + result.stderr
        self.assertNotEqual(result.returncode, 0, f"`{recipe}` passed:\n{output}")
        self.assertNotIn("REACHED", output, f"`{recipe}` kept going after the failure")

    def assert_passes(self, *args: str, make: str = "make") -> None:
        result = run_recipe(GOOD_RECIPE, *args, make=make)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("it's ok:", result.stdout)

    def test_a_failing_first_command_fails_the_target(self) -> None:
        # Working: `false` exits 1; with -e the shell stops there, so REACHED never prints and make fails.
        # Source: the Makefile's SHELL and .SHELLFLAGS (-e), on whichever make runs the suite.
        self.assert_fails(f"false; {AFTER}")

    def test_the_381_guard_fails_a_failing_first_command(self) -> None:
        # Make 4 takes the guard when MAKE_VERSION is overridden on the command line. A command-line
        # .SHELLFLAGS=-c beats the Makefile's :=, as Make 3.81 (which ignores it) effectively does,
        # so only the guard's SHELL can stop the recipe: without mk/make-381.mk this test fails.
        self.assert_fails(f"false; {AFTER}", *SIMULATED_381)

    def test_a_failing_pipe_fails_the_target(self) -> None:
        # Working: in `false | true` the last command succeeds; only pipefail makes the pipe fail.
        for label, args in (("default", ()), ("simulated 3.81", SIMULATED_381)):
            with self.subTest(label):
                self.assert_fails(f"false | true; {AFTER}", *args)

    def test_a_good_recipe_still_passes(self) -> None:
        # The guard must not break quoting, pipes or loops.
        for label, args in (("default", ()), ("simulated 3.81", SIMULATED_381)):
            with self.subTest(label):
                self.assert_passes(*args)

    @unittest.skipUnless(
        Path(MACOS_MAKE).exists() and "3.81" in make_version(MACOS_MAKE),
        "needs the real GNU Make 3.81 at /usr/bin/make (macOS); CI and the agent sandbox have Make 4",
    )
    def test_real_make_381_fails_a_failing_first_command(self) -> None:
        for recipe in ("false", "false | true", "echo $$MAKE_381_UNSET_VARIABLE"):
            with self.subTest(recipe=recipe):
                self.assert_fails(f"{recipe}; {AFTER}", make=MACOS_MAKE)
        with self.subTest("a good recipe"):
            self.assert_passes(make=MACOS_MAKE)

    @unittest.skipUnless(
        shutil.which("gmake") and "GNU Make 4" in make_version("gmake"),
        "needs GNU Make 4 as gmake (Homebrew on macOS)",
    )
    def test_real_make_4_fails_a_failing_first_command(self) -> None:
        for recipe in ("false", "false | true", "echo $$MAKE_4_UNSET_VARIABLE"):
            with self.subTest(recipe=recipe):
                self.assert_fails(f"{recipe}; {AFTER}", make="gmake")
        with self.subTest("a good recipe"):
            self.assert_passes(make="gmake")


if __name__ == "__main__":
    unittest.main()
