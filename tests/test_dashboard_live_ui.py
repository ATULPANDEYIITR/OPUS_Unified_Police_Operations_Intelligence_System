"""Static UI contract tests for the live OPUS dashboard."""

from __future__ import annotations

import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
HTML = (ROOT / "opus" / "static" / "index.html").read_text(encoding="utf-8")
SCRIPT = (ROOT / "opus" / "static" / "app.js").read_text(encoding="utf-8")
STYLES = (ROOT / "opus" / "static" / "styles.css").read_text(encoding="utf-8")


class OPUSLiveDashboardTests(unittest.TestCase):
    def test_connection_status_exposes_live_state_and_last_sync(self):
        self.assertIn('id="connection-status"', HTML)
        self.assertIn('role="status" aria-live="polite"', HTML)
        self.assertIn('id="connection-label"', HTML)
        self.assertIn('id="last-updated"', HTML)
        self.assertIn('id="refresh-cadence"', HTML)
        for state in ("syncing", "online", "offline"):
            self.assertIn(f'data-state="{state}"', HTML + SCRIPT + STYLES)

    def test_incident_and_unit_distribution_panels_have_accessible_progress_bars(self):
        incident_states = ("reported", "acknowledged", "dispatched", "resolved", "closed")
        unit_states = ("available", "assigned", "out_of_service")
        dispatch_states = ("assigned", "en_route", "on_scene", "completed", "cancelled")
        for state in incident_states:
            with self.subTest(group="incident", state=state):
                self.assertIn(f'id="incident-distribution-{state}"', HTML)
                self.assertIn(f'aria-label="{state.title()} incidents"', HTML)
        for state in unit_states:
            with self.subTest(group="unit", state=state):
                self.assertIn(f'id="unit-distribution-{state}"', HTML)
                self.assertIn('role="progressbar"', HTML)
        for state in dispatch_states:
            with self.subTest(group="dispatch", state=state):
                self.assertIn(f'id="dispatch-distribution-{state}"', HTML)
                self.assertIn('role="progressbar"', HTML)
        self.assertIn('aria-valuemin="0"', HTML)
        self.assertIn('aria-valuenow="0"', HTML)

    def test_distribution_widths_are_calculated_from_live_api_counts(self):
        self.assertIn('request("/api/summary")', SCRIPT)
        self.assertIn("function renderDistribution(prefix, values, totalId, noun)", SCRIPT)
        self.assertIn("bar.style.width = percentage.toFixed(1) + \"%\";", SCRIPT)
        self.assertIn('summary.incidents.closed', SCRIPT)
        self.assertIn('summary.units.out_of_service', SCRIPT)
        for state in ("assigned", "en_route", "on_scene", "completed", "cancelled"):
            self.assertIn(f'key:"{state}", count:summary.dispatches.{state}', SCRIPT)

    def test_bounded_form_fields_have_reset_aware_character_counters(self):
        counter_pairs = (
            ("kind", "kind-counter"),
            ("location", "location-counter"),
            ("description", "description-counter"),
            ("name", "unit-name-counter"),
            ("notes", "dispatch-notes-counter"),
        )
        for field_name, counter_id in counter_pairs:
            with self.subTest(field=field_name):
                self.assertIn(f'aria-describedby="{counter_id}"', HTML)
                self.assertIn(f'id="{counter_id}"', HTML)
        self.assertIn("function bindCharacterCounter(field, counter)", SCRIPT)
        self.assertIn('field.addEventListener("input", update)', SCRIPT)
        self.assertIn('field.form.addEventListener("reset"', SCRIPT)
        self.assertIn('counter.classList.toggle("near-limit"', SCRIPT)

    def test_unit_roster_filter_is_labeled_and_filters_current_records(self):
        self.assertIn('id="unit-status-filter"', HTML)
        self.assertIn('Unit status<select id="unit-status-filter"', HTML)
        self.assertIn('id="unit-results" aria-live="polite"', HTML)
        self.assertIn("function visibleUnits()", SCRIPT)
        self.assertIn('currentUnits.filter((unit) => unit.status === status)', SCRIPT)
        self.assertIn('byId("unit-status-filter").addEventListener("change"', SCRIPT)
        self.assertIn("No units match this status.", SCRIPT)

    def test_auto_refresh_is_visibility_aware_and_does_not_poll_hidden_tabs(self):
        self.assertIn("const AUTO_REFRESH_INTERVAL_MS = 30000;", SCRIPT)
        self.assertIn("window.setInterval(", SCRIPT)
        self.assertIn("if (!document.hidden) refresh(false)", SCRIPT)
        self.assertIn('document.addEventListener("visibilitychange"', SCRIPT)

    def test_refresh_state_reports_failures_without_faking_success(self):
        self.assertIn('setConnectionState("syncing")', SCRIPT)
        self.assertIn('setConnectionState("online", true)', SCRIPT)
        self.assertIn('setConnectionState("offline")', SCRIPT)
        self.assertIn('throw error;', SCRIPT)


if __name__ == "__main__":
    unittest.main()
