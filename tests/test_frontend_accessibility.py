"""Accessibility contract checks for the static OPUS dashboard."""

from __future__ import annotations

import unittest
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path


class DashboardInspector(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.lang = ""
        self.ids: list[str] = []
        self.labels_for: set[str] = set()
        self.controls: list[dict[str, object]] = []
        self.buttons: list[dict[str, str]] = []
        self.table_headers: list[dict[str, str]] = []
        self.nav_labels: list[str] = []
        self.label_depth = 0
        self.active_button: dict[str, str] | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = {key: value or "" for key, value in attrs}
        if tag == "html":
            self.lang = attributes.get("lang", "")
        if attributes.get("id"):
            self.ids.append(attributes["id"])
        if tag == "label":
            self.label_depth += 1
            if attributes.get("for"):
                self.labels_for.add(attributes["for"])
        if tag in {"input", "select", "textarea"}:
            self.controls.append({
                "id": attributes.get("id", ""),
                "aria_label": attributes.get("aria-label", ""),
                "aria_labelledby": attributes.get("aria-labelledby", ""),
                "inside_label": self.label_depth > 0,
            })
        if tag == "button":
            self.active_button = {
                "text": "",
                "aria_label": attributes.get("aria-label", ""),
                "type": attributes.get("type", ""),
            }
        if tag == "th":
            self.table_headers.append(attributes)
        if tag == "nav":
            self.nav_labels.append(attributes.get("aria-label", ""))

    def handle_endtag(self, tag: str) -> None:
        if tag == "label" and self.label_depth:
            self.label_depth -= 1
        if tag == "button" and self.active_button is not None:
            self.buttons.append(self.active_button)
            self.active_button = None

    def handle_data(self, data: str) -> None:
        if self.active_button is not None:
            self.active_button["text"] += data


class OPUSDashboardAccessibilityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        root = Path(__file__).resolve().parents[1]
        cls.html = (root / "opus" / "static" / "index.html").read_text(encoding="utf-8")
        cls.inspector = DashboardInspector()
        cls.inspector.feed(cls.html)
        cls.inspector.close()

    def test_document_declares_language_and_main_landmark(self) -> None:
        self.assertEqual(self.inspector.lang, "en")
        self.assertIn('<main id="main-content"', self.html)
        self.assertIn('href="#main-content"', self.html)

    def test_element_ids_are_unique(self) -> None:
        counts = Counter(self.inspector.ids)
        duplicates = sorted(identifier for identifier, count in counts.items() if count > 1)
        self.assertEqual(duplicates, [])

    def test_every_form_control_has_an_accessible_label(self) -> None:
        unlabelled = [
            control for control in self.inspector.controls
            if not (
                control["inside_label"]
                or control["aria_label"]
                or control["aria_labelledby"]
                or (control["id"] and control["id"] in self.inspector.labels_for)
            )
        ]
        self.assertEqual(unlabelled, [])

    def test_every_button_has_an_accessible_name_and_explicit_type(self) -> None:
        unnamed = [
            button for button in self.inspector.buttons
            if not button["text"].strip() and not button["aria_label"]
        ]
        missing_type = [
            button for button in self.inspector.buttons
            if button["type"] not in {"button", "submit", "reset"}
        ]
        self.assertEqual(unnamed, [])
        self.assertEqual(missing_type, [])

    def test_theme_toggle_has_accessible_name_and_persistent_preference_contract(self) -> None:
        self.assertIn('id="theme-toggle"', self.html)
        self.assertIn('aria-pressed="false"', self.html)
        self.assertIn('aria-label="Switch to dark theme"', self.html)
        script = (Path(__file__).resolve().parents[1] / "opus" / "static" / "app.js").read_text(encoding="utf-8")
        stylesheet = (Path(__file__).resolve().parents[1] / "opus" / "static" / "styles.css").read_text(encoding="utf-8")
        self.assertIn('const THEME_STORAGE_KEY = "opus-theme-preference";', script)
        self.assertIn("localStorage.getItem(THEME_STORAGE_KEY)", script)
        self.assertIn('localStorage.setItem(THEME_STORAGE_KEY, selected)', script)
        self.assertIn(':root[data-theme="dark"]', stylesheet)

    def test_dispatch_history_filter_and_pagination_are_accessible(self) -> None:
        self.assertIn('id="dispatch-status-filter"', self.html)
        self.assertIn('aria-label="Dispatch pages"', self.html)
        self.assertIn('id="dispatch-page-indicator" aria-live="polite"', self.html)

    def test_table_headers_and_navigation_landmarks_are_named(self) -> None:
        self.assertGreater(len(self.inspector.table_headers), 0)
        self.assertTrue(all(header.get("scope") == "col" for header in self.inspector.table_headers))
        self.assertTrue(all(label.strip() for label in self.inspector.nav_labels))


if __name__ == "__main__":
    unittest.main()
