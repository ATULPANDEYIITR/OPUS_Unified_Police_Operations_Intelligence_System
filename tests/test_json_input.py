"""Regression tests for strict JSON ingress."""

from __future__ import annotations

import unittest

from opus.json_input import decode_json_object


class StrictJSONInputTests(unittest.TestCase):
    def test_decodes_valid_object_with_nested_values_and_unicode(self):
        self.assertEqual(
            decode_json_object('{"name":"OPUS – demo","metadata":{"count":2},"flags":[true,null]}'.encode()),
            {"name": "OPUS – demo", "metadata": {"count": 2}, "flags": [True, None]},
        )

    def test_rejects_duplicate_top_level_member(self):
        with self.assertRaisesRegex(ValueError, "strict UTF-8 JSON"):
            decode_json_object(b'{"name":"first","name":"second"}')

    def test_rejects_duplicate_nested_member(self):
        with self.assertRaisesRegex(ValueError, "strict UTF-8 JSON"):
            decode_json_object(b'{"metadata":{"role":"operator","role":"admin"}}')

    def test_rejects_non_standard_numeric_constants(self):
        for value in (b"NaN", b"Infinity", b"-Infinity"):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, "strict UTF-8 JSON"):
                decode_json_object(b'{"value":' + value + b"}")

    def test_rejects_float_overflow_to_infinity(self):
        with self.assertRaisesRegex(ValueError, "strict UTF-8 JSON"):
            decode_json_object(b'{"value":1e9999}')

    def test_rejects_unpaired_surrogate_escape(self):
        with self.assertRaisesRegex(ValueError, "strict UTF-8 JSON"):
            decode_json_object(b'{"value":"\\ud800"}')

    def test_rejects_invalid_utf8(self):
        with self.assertRaisesRegex(ValueError, "strict UTF-8 JSON"):
            decode_json_object(b'{"value":"\xff"}')

    def test_rejects_malformed_json_and_trailing_data(self):
        for raw in (b'{"value":', b'{"value":true} trailing'):
            with self.subTest(raw=raw), self.assertRaisesRegex(ValueError, "strict UTF-8 JSON"):
                decode_json_object(raw)

    def test_rejects_non_object_top_level_values(self):
        for raw in (b"[]", b'"text"', b"17", b"null"):
            with self.subTest(raw=raw), self.assertRaisesRegex(ValueError, "must be an object"):
                decode_json_object(raw)

    def test_rejects_deeply_nested_input_without_leaking_recursion_error(self):
        raw = b"[" * 2000 + b"0" + b"]" * 2000
        with self.assertRaisesRegex(ValueError, "strict UTF-8 JSON"):
            decode_json_object(raw)

    def test_rejects_non_bytes_input(self):
        with self.assertRaisesRegex(TypeError, "supplied as bytes"):
            decode_json_object('{"value":1}')  # type: ignore[arg-type]


if __name__ == "__main__":
    unittest.main()
