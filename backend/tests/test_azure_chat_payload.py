"""OpenRouter chat payload must carry JSON mode + reasoning off for normalize."""

from __future__ import annotations

import unittest
from types import SimpleNamespace

from karma.azure_client import AzureClient, _json_response_format, _message_text, _parse_json


class ChatPayloadTests(unittest.TestCase):
    def test_openrouter_json_mode_not_dropped(self):
        settings = SimpleNamespace(
            uses_openrouter=True,
            chat_model="thinkingmachines/inkling-small:free",
        )
        client = AzureClient(settings, client=None)  # type: ignore[arg-type]
        payload = client._chat_payload(
            [{"role": "user", "content": "hi"}],
            temperature=0.0,
            max_tokens=500,
            response_format={"type": "json_object"},
            reasoning=False,
        )
        self.assertEqual(payload["response_format"], {"type": "json_object"})
        self.assertEqual(payload["reasoning"]["enabled"], False)
        self.assertEqual(payload["reasoning"].get("effort"), "none")

    def test_message_text_from_reasoning_fallback(self):
        text = _message_text(
            {
                "content": "",
                "reasoning": '{"normalized":"PRESENT","evidence":"sad"}',
            }
        )
        self.assertIn("PRESENT", text)

    def test_parse_json_tolerates_trailing_extra_data(self):
        raw = '{"normalized":"PRESENT","evidence":"sad"} Thanks!'
        data = _parse_json(raw)
        self.assertEqual(data["normalized"], "PRESENT")

    def test_json_schema_response_format(self):
        fmt = _json_response_format(
            {
                "name": "normalize_D02",
                "schema": {
                    "type": "object",
                    "properties": {
                        "normalized": {
                            "type": "string",
                            "enum": ["PRESENT", "ABSENT", "UNCERTAIN"],
                        },
                        "evidence": {"type": "string"},
                    },
                    "required": ["normalized", "evidence"],
                },
            }
        )
        self.assertEqual(fmt["type"], "json_schema")
        self.assertTrue(fmt["json_schema"]["strict"])
        self.assertEqual(fmt["json_schema"]["name"], "normalize_D02")
        self.assertEqual(
            fmt["json_schema"]["schema"]["properties"]["normalized"]["enum"],
            ["PRESENT", "ABSENT", "UNCERTAIN"],
        )

    def test_json_object_when_no_schema(self):
        self.assertEqual(_json_response_format(None), {"type": "json_object"})


if __name__ == "__main__":
    unittest.main()
