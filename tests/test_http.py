"""HTTP API integration tests using the standard library."""

from __future__ import annotations

import json
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from opus.server import create_server
from opus.store import OPUSStore


class OPUSHTTPTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        store = OPUSStore(Path(self.temp_dir.name) / "http.sqlite3")
        self.server = create_server(store, "127.0.0.1", 0)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)
        self.temp_dir.cleanup()

    def call(self, path, method="GET", payload=None, content_type="application/json"):
        data = None if payload is None else json.dumps(payload).encode("utf-8")
        request = Request(self.base + path, data=data, method=method)
        if data is not None: request.add_header("Content-Type", content_type)
        try:
            with urlopen(request, timeout=5) as response:
                return response.status, response.headers, json.loads(response.read())
        except HTTPError as error:
            return error.code, error.headers, json.loads(error.read())

    def call_raw_json(self, path, body):
        request = Request(
            self.base + path,
            data=body,
            method="POST",
            headers={"Content-Type": "application/json"},
        )
        try:
            with urlopen(request, timeout=5) as response:
                return response.status, response.headers, json.loads(response.read())
        except HTTPError as error:
            return error.code, error.headers, json.loads(error.read())

    def test_health_and_security_headers(self):
        status, headers, body = self.call("/api/health")
        self.assertEqual(status, 200)
        self.assertEqual(body["status"], "ok")
        self.assertEqual(headers["X-Content-Type-Options"], "nosniff")
        self.assertIn("frame-ancestors 'none'", headers["Content-Security-Policy"])
        first_request_id = headers["X-Request-ID"]
        self.assertRegex(first_request_id, r"^[0-9a-f]{32}$")
        second_status, second_headers, _ = self.call("/api/health")
        self.assertEqual(second_status, 200)
        self.assertRegex(second_headers["X-Request-ID"], r"^[0-9a-f]{32}$")
        self.assertNotEqual(first_request_id, second_headers["X-Request-ID"])

    def test_dashboard_assets_are_served(self):
        with urlopen(self.base + "/", timeout=5) as response:
            html = response.read().decode("utf-8")
            self.assertEqual(response.status, 200)
            self.assertIn("Demonstration environment", html)

    def test_incident_and_unit_dispatch_flow(self):
        status, _, incident = self.call("/api/incidents", "POST", {
            "kind":"Synthetic event", "severity":"low",
            "description":"Generated test data.", "location":"TEST-ZONE-1",
        })
        self.assertEqual(status, 201)
        status, _, unit = self.call("/api/units", "POST", {"name":"UNIT-HTTP-1", "unit_type":"patrol"})
        self.assertEqual(status, 201)
        status, _, acknowledged = self.call(
            f"/api/incidents/{incident['id']}/status", "PATCH", {"status":"acknowledged"}
        )
        self.assertEqual(status, 200)
        self.assertEqual(acknowledged["status"], "acknowledged")
        status, _, dispatch = self.call(
            f"/api/incidents/{incident['id']}/dispatch", "POST", {"unit_id":unit["id"]}
        )
        self.assertEqual(status, 201)
        status, _, summary = self.call("/api/summary")
        self.assertEqual(status, 200)
        self.assertEqual(summary["incidents"]["dispatched"], 1)
        self.assertEqual(summary["units"]["assigned"], 1)
        self.assertEqual(summary["dispatches"]["assigned"], 1)
        self.assertEqual(summary["dispatches"]["en_route"], 0)
        self.assertEqual(dispatch["status"], "assigned")

    def test_active_dispatch_must_end_before_incident_resolution(self):
        _, _, incident = self.call("/api/incidents", "POST", {
            "kind":"Synthetic event", "severity":"low",
            "description":"Generated test data.", "location":"TEST-ZONE-2",
        })
        _, _, unit = self.call("/api/units", "POST", {"name":"UNIT-HTTP-2", "unit_type":"patrol"})
        self.call(f"/api/incidents/{incident['id']}/status", "PATCH", {"status":"acknowledged"})
        _, _, dispatch = self.call(
            f"/api/incidents/{incident['id']}/dispatch", "POST", {"unit_id":unit["id"]}
        )
        status, _, body = self.call(
            f"/api/incidents/{incident['id']}/status", "PATCH", {"status":"resolved"}
        )
        self.assertEqual(status, 409)
        self.assertIn("Active dispatches", body["error"])
        self.call(f"/api/dispatches/{dispatch['id']}/status", "PATCH", {"status":"cancelled"})
        status, _, resolved = self.call(
            f"/api/incidents/{incident['id']}/status", "PATCH", {"status":"resolved"}
        )
        self.assertEqual(status, 200)
        self.assertEqual(resolved["status"], "resolved")

    def test_dispatch_history_page_filters_and_returns_next_cursor(self):
        dispatches = []
        for index in range(3):
            _, _, incident = self.call("/api/incidents", "POST", {
                "kind":f"HTTP dispatch page {index}", "severity":"low",
                "description":"Generated dispatch history fixture.", "location":"TEST-DISPATCH-PAGE",
            })
            _, _, unit = self.call("/api/units", "POST", {
                "name":f"UNIT-DISPATCH-PAGE-{index}", "unit_type":"patrol",
            })
            self.call(f"/api/incidents/{incident['id']}/status", "PATCH", {"status":"acknowledged"})
            _, _, dispatch = self.call(
                f"/api/incidents/{incident['id']}/dispatch", "POST", {"unit_id":unit["id"]}
            )
            dispatches.append(dispatch)
        for dispatch in dispatches[:2]:
            self.call(f"/api/dispatches/{dispatch['id']}/status", "PATCH", {"status":"en_route"})

        status, _, first = self.call("/api/dispatches/page?status=en_route&limit=1")
        self.assertEqual(status, 200)
        self.assertEqual(len(first["items"]), 1)
        self.assertTrue(first["page"]["has_more"])
        self.assertIsNotNone(first["page"]["next_cursor"])

        status, _, second = self.call(
            "/api/dispatches/page?status=en_route&limit=1&cursor="
            + first["page"]["next_cursor"]
        )
        self.assertEqual(status, 200)
        self.assertEqual(len(second["items"]), 1)
        self.assertNotEqual(first["items"][0]["id"], second["items"][0]["id"])
        self.assertFalse(second["page"]["has_more"])

        for path in (
            "/api/dispatches/page?status=unknown",
            "/api/dispatches/page?limit=101",
            "/api/dispatches/page?cursor=invalid",
        ):
            with self.subTest(path=path):
                error_status, _, body = self.call(path)
                self.assertEqual(error_status, 400)
                self.assertIn("error", body)

    def test_unsupported_http_methods_return_safe_json(self):
        status, headers, body = self.call("/api/health", "TRACE")
        self.assertEqual(status, 501)
        self.assertEqual(body["error"], "HTTP method is not supported.")
        self.assertRegex(headers["X-Request-ID"], r"^[0-9a-f]{32}$")
        self.assertEqual(headers["X-Content-Type-Options"], "nosniff")

    def test_invalid_json_and_content_type_are_rejected(self):
        status, _, body = self.call("/api/incidents", "POST", {"kind":"x"}, "text/plain")
        self.assertEqual(status, 400)
        self.assertIn("Content-Type", body["error"])

    def test_malformed_json_is_rejected(self):
        request = Request(self.base + "/api/incidents", data=b"{bad json", method="POST",
                          headers={"Content-Type":"application/json"})
        try:
            urlopen(request, timeout=5)
        except HTTPError as error:
            self.assertEqual(error.code, 400)
            self.assertIn("valid UTF-8 JSON", json.loads(error.read())["error"])
        else:
            self.fail("Malformed JSON unexpectedly succeeded")

    def test_unknown_route_and_traversal_are_not_served(self):
        self.assertEqual(self.call("/not-a-route")[0], 404)
        self.assertEqual(self.call("/../../README.md")[0], 404)
        self.assertEqual(self.call("/api/incidents/not-a-uuid/status")[0], 404)

    def test_delete_is_disabled(self):
        status, _, body = self.call("/api/incidents", "DELETE")
        self.assertEqual(status, 405)
        self.assertIn("Deletion is disabled", body["error"])

    def test_oversized_request_body_is_rejected(self):
        request = Request(self.base + "/api/incidents", data=b" " * (64 * 1024 + 1), method="POST",
                          headers={"Content-Type":"application/json"})
        try:
            urlopen(request, timeout=5)
        except HTTPError as error:
            self.assertEqual(error.code, 413)
            self.assertIn("must not exceed", json.loads(error.read())["error"])
        else:
            self.fail("Oversized request unexpectedly succeeded")

    def test_strict_json_ingress_rejects_ambiguous_and_pathological_bodies(self):
        valid_fields = (
            b'"severity":"low","description":"Generated strict JSON test.",'
            b'"location":"TEST-STRICT-JSON"'
        )
        cases = [
            b'{"kind":"First","kind":"Second",' + valid_fields + b"}",
            b'{"kind":"Synthetic",' + valid_fields + b',"extra":NaN}',
            b'{"kind":"Synthetic",' + valid_fields + b',"extra":1e9999}',
            b'{"kind":"\\ud800",' + valid_fields + b"}",
            b'{"extra":' + b"[" * 2000 + b"0" + b"]" * 2000 + b"}",
        ]
        for raw_body in cases:
            with self.subTest(body_prefix=raw_body[:60]):
                status, _, body = self.call_raw_json("/api/incidents", raw_body)
                self.assertEqual(status, 400)
                self.assertIn("valid UTF-8 JSON", body["error"])

    def test_remote_bind_is_rejected(self):
        with self.assertRaises(ValueError):
            create_server(OPUSStore(Path(self.temp_dir.name) / "remote.sqlite3"), "0.0.0.0", 8080)


    def test_incident_page_route_filters_and_returns_cursor_metadata(self):
        for severity in ("low", "high", "medium"):
            status, _, _ = self.call("/api/incidents", "POST", {
                "kind": "Synthetic " + severity,
                "severity": severity,
                "description": "Generated API page test.",
                "location": "TEST-PAGE",
            })
            self.assertEqual(status, 201)

        status, _, page = self.call("/api/incidents/page?limit=1&severity=high")
        self.assertEqual(status, 200)
        self.assertEqual(len(page["items"]), 1)
        self.assertEqual(page["items"][0]["severity"], "high")
        self.assertIn("has_more", page["page"])
        self.assertIn("next_cursor", page["page"])

    def test_incident_page_route_rejects_invalid_parameters(self):
        status, _, body = self.call("/api/incidents/page?limit=101")
        self.assertEqual(status, 400)
        self.assertIn("limit", body["error"])

        status, _, body = self.call(
            "/api/incidents/page?status=reported&status=acknowledged"
        )
        self.assertEqual(status, 400)
        self.assertIn("Only one status value", body["error"])

        status, _, body = self.call("/api/incidents/page?cursor=invalid")
        self.assertEqual(status, 400)
        self.assertIn("cursor is invalid", body["error"])


    def test_audit_page_route_paginates_and_filters_by_record(self):
        _, _, incident = self.call("/api/incidents", "POST", {
            "kind": "Audit page event",
            "severity": "low",
            "description": "Generated audit route test.",
            "location": "TEST-AUDIT",
        })
        for index in range(3):
            self.call("/api/units", "POST", {
                "name": f"AUDIT-UNIT-{index}",
                "unit_type": "support",
            })

        status, _, page = self.call("/api/audit/page?limit=2")
        self.assertEqual(status, 200)
        self.assertEqual(len(page["items"]), 2)
        self.assertTrue(page["page"]["has_more"])
        self.assertIsNotNone(page["page"]["next_cursor"])

        status, _, filtered = self.call("/api/incidents/" + incident["id"] + "/audit")
        self.assertEqual(status, 200)
        self.assertGreaterEqual(len(filtered["items"]), 1)
        self.assertTrue(all(item["entity_id"] == incident["id"] for item in filtered["items"]))

    def test_audit_page_route_rejects_bad_filters(self):
        status, _, body = self.call("/api/audit/page?limit=101")
        self.assertEqual(status, 400)
        self.assertIn("limit", body["error"])
        status, _, body = self.call(
            "/api/audit/page?entity_id=00000000-0000-4000-8000-000000000000"
        )
        self.assertEqual(status, 400)
        self.assertIn("entity_type is required", body["error"])

    def test_incident_audit_route_returns_not_found_for_unknown_incident(self):
        status, _, body = self.call(
            "/api/incidents/00000000-0000-4000-8000-000000000000/audit"
        )
        self.assertEqual(status, 404)
        self.assertIn("Incident was not found", body["error"])


if __name__ == "__main__":
    unittest.main()
