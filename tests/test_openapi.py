"""Structural contract tests for the published OpenAPI document."""

from __future__ import annotations

import json
import unittest
from pathlib import Path


class OPUSOpenAPITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        spec_path = Path(__file__).resolve().parents[1] / "docs" / "openapi.json"
        cls.spec = json.loads(spec_path.read_text(encoding="utf-8"))

    def test_document_uses_openapi_31_and_local_server_only(self):
        self.assertEqual(self.spec["openapi"], "3.1.0")
        self.assertEqual(
            self.spec["servers"],
            [{"url": "http://127.0.0.1:8080", "description": "Local loopback development server only."}],
        )
        self.assertNotIn("securitySchemes", self.spec.get("components", {}))

    def test_document_describes_strict_json_request_parsing(self):
        description = self.spec["info"]["description"].lower()
        self.assertIn("strict utf-8 json objects", description)
        self.assertIn("duplicate object member names", description)
        self.assertIn("non-finite numbers", description)

    def test_document_covers_all_supported_api_paths(self):
        expected = {
            "/api/health",
            "/api/summary",
            "/api/incidents",
            "/api/incidents/page",
            "/api/incidents/{incidentId}",
            "/api/incidents/{incidentId}/status",
            "/api/incidents/{incidentId}/dispatch",
            "/api/incidents/{incidentId}/audit",
            "/api/units",
            "/api/units/{unitId}/status",
            "/api/dispatches",
            "/api/dispatches/page",
            "/api/dispatches/{dispatchId}/status",
            "/api/audit",
            "/api/audit/page",
        }
        self.assertEqual(set(self.spec["paths"]), expected)

    def test_summary_contract_includes_aggregate_dispatch_states(self):
        summary = self.spec["components"]["schemas"]["SummaryResponse"]
        self.assertIn("dispatches", summary["required"])
        dispatch_statuses = summary["properties"]["dispatches"]["properties"]
        self.assertEqual(
            set(dispatch_statuses),
            {"assigned", "en_route", "on_scene", "completed", "cancelled"},
        )
        self.assertTrue(all(item["minimum"] == 0 for item in dispatch_statuses.values()))

    def test_dispatch_history_page_documents_status_and_cursor_filters(self):
        operation = self.spec["paths"]["/api/dispatches/page"]["get"]
        parameters = {item["name"]: item for item in operation["parameters"]}
        self.assertEqual(set(parameters), {"limit", "status", "cursor"})
        self.assertEqual(
            set(parameters["status"]["schema"]["enum"]),
            {"assigned", "en_route", "on_scene", "completed", "cancelled"},
        )
        self.assertEqual(
            operation["responses"]["200"]["content"]["application/json"]["schema"]["$ref"],
            "#/components/schemas/DispatchPage",
        )

    def test_every_operation_documents_request_correlation_header(self):
        for path, path_item in self.spec["paths"].items():
            for method, operation in path_item.items():
                if method not in {"get", "post", "patch"}:
                    continue
                with self.subTest(path=path, method=method):
                    success = operation["responses"]["200"] if method == "get" or path.endswith("/status") else operation["responses"]["201"]
                    self.assertEqual(
                        success["headers"]["X-Request-ID"]["schema"]["pattern"],
                        "^[0-9a-f]{32}$",
                    )

    def test_all_local_schema_references_resolve(self):
        schemas = self.spec["components"]["schemas"]
        missing: list[str] = []

        def visit(value):
            if isinstance(value, dict):
                reference = value.get("$ref")
                if isinstance(reference, str) and reference.startswith("#/components/schemas/"):
                    name = reference.rsplit("/", 1)[-1]
                    if name not in schemas:
                        missing.append(name)
                for child in value.values():
                    visit(child)
            elif isinstance(value, list):
                for child in value:
                    visit(child)

        visit(self.spec)
        self.assertEqual(missing, [])

    def test_pagination_schemas_are_bounded_and_cursors_are_opaque(self):
        page = self.spec["components"]["schemas"]["IncidentPage"]["properties"]["page"]
        properties = page["properties"]
        self.assertEqual(properties["limit"]["minimum"], 1)
        self.assertEqual(properties["limit"]["maximum"], 100)
        self.assertEqual(properties["next_cursor"]["type"], ["string", "null"])
        self.assertLessEqual(properties["next_cursor"]["maxLength"], 512)


if __name__ == "__main__":
    unittest.main()
