"""Dependency policy checks for the zero-third-party-runtime package."""

from __future__ import annotations

import ast
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
LOCAL_TOP_LEVEL_MODULES = {"opus", "main"}


class OPUSDependencyPolicyTests(unittest.TestCase):
    def test_application_imports_only_standard_library_or_local_modules(self) -> None:
        application_root = ROOT / "opus"
        violations: list[str] = []

        for source_path in sorted(application_root.rglob("*.py")):
            syntax_tree = ast.parse(source_path.read_text(encoding="utf-8"))
            for node in ast.walk(syntax_tree):
                module_name: str | None = None
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        module_name = alias.name.split(".", 1)[0]
                        if (
                            module_name not in sys.stdlib_module_names
                            and module_name not in LOCAL_TOP_LEVEL_MODULES
                        ):
                            violations.append(f"{source_path.relative_to(ROOT)}:{node.lineno}: {module_name}")
                elif isinstance(node, ast.ImportFrom):
                    if node.level == 0 and node.module:
                        module_name = node.module.split(".", 1)[0]
                        if (
                            module_name not in sys.stdlib_module_names
                            and module_name not in LOCAL_TOP_LEVEL_MODULES
                        ):
                            violations.append(f"{source_path.relative_to(ROOT)}:{node.lineno}: {module_name}")

        self.assertEqual(violations, [])

    def test_browser_assets_do_not_load_third_party_origins(self) -> None:
        html = (ROOT / "opus" / "static" / "index.html").read_text(encoding="utf-8")
        self.assertNotIn("https://", html)
        self.assertNotIn("http://", html)
        self.assertIn('href="/styles.css"', html)
        self.assertIn('src="/app.js"', html)

    def test_dependency_free_claim_is_documented(self) -> None:
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        inventory = (ROOT / "docs" / "SOFTWARE_INVENTORY.md").read_text(encoding="utf-8")
        self.assertIn("No third-party Python packages are required.", readme)
        self.assertIn("Runtime dependency policy", inventory)


if __name__ == "__main__":
    unittest.main()
