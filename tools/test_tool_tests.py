"""Every tools/test_*.py holds a unittest.TestCase (#352). Run with: make check-design.

`python -m unittest discover` (mk/design.mk) runs only TestCase classes, so a file of bare test
functions shows "NO TESTS RAN" and never fails.
"""

from __future__ import annotations

import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path

TOOLS = Path(__file__).parent


def files_with_no_test_case(folder: Path) -> list[str]:
    """The names of the test files in `folder` that define no unittest.TestCase with a test."""
    missing = []
    loader = unittest.TestLoader()
    for path in sorted(folder.glob("test_*.py")):
        spec = importlib.util.spec_from_file_location(f"_guard_{path.stem}", path)
        assert spec and spec.loader
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        try:
            spec.loader.exec_module(module)
            if not loader.loadTestsFromModule(module).countTestCases():
                missing.append(path.name)
        finally:
            del sys.modules[spec.name]
    return missing


class ToolTests(unittest.TestCase):
    def test_every_tools_test_file_has_a_test_case(self) -> None:
        self.assertEqual(files_with_no_test_case(TOOLS), [])

    def test_a_file_of_bare_functions_is_found(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "test_bare.py").write_text("def test_never_run():\n    assert False\n")
            self.assertEqual(files_with_no_test_case(Path(tmp)), ["test_bare.py"])


if __name__ == "__main__":
    unittest.main()
