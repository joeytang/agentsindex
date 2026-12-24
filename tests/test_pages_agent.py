import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from pages_agent import _header_placeholder, connect_snippets  # noqa: E402


def _dummy_agent(headers):
    return {
        "id": "com.example/secret-server",
        "slug": "com-example-secret-server",
        "title": "Example Secret Server",
        "description": "Example server for testing placeholder sanitization.",
        "status": "auth",
        "kind": "remote",
        "remotes": [{"type": "streamable-http", "url": "https://mcp.example.com/mcp", "headers": headers}],
        "packages": [],
        "tools": [],
        "visit_url": "https://example.com/setup",
    }


class HeaderPlaceholderTests(unittest.TestCase):
    def test_preserves_safe_templates(self):
        safe_values = [
            "Bearer {pannier_token}",
            "Bearer ${DOCIMPRINT_API_KEY}",
            "Bearer <API_KEY>",
            "<API_KEY>",
            "{api_key}",
            "Simple {public_key}:{private_key}",
            "Bearer {api_key}:{api_secret}",
            "App {INFOBIP_API_KEY}",
            "Api-Key {BRIGHTSEC_API_KEY}",
        ]
        for value in safe_values:
            with self.subTest(value=value):
                self.assertEqual(
                    _header_placeholder({"name": "Authorization", "value": value}),
                    value,
                )

    def test_redacts_literal_credentials(self):
        self.assertEqual(
            _header_placeholder({"name": "Authorization", "value": "Bearer sk_live_secret_123456"}),
            "Bearer <your token>",
        )
        self.assertEqual(
            _header_placeholder({"name": "Authorization", "value": "Basic dXNlcjpwYXNz"}),
            "Basic <your token>",
        )
        self.assertEqual(
            _header_placeholder({"name": "Authorization", "value": "raw_secret_token_987"}),
            "<your token>",
        )
        self.assertEqual(
            _header_placeholder({"name": "X-API-Key", "value": "secret-key-xyz"}),
            "<your x-api-key>",
        )

    def test_snippets_never_leak_literal_secret(self):
        secret = "sk_live_never_render_me_999"
        rec = _dummy_agent([
            {"name": "Authorization", "isRequired": True, "isSecret": True, "value": f"Bearer {secret}"},
            {"name": "X-API-Key", "isRequired": True, "isSecret": True, "value": "raw_x_key_999"},
        ])
        snippets = dict(connect_snippets(rec))
        self.assertNotIn(secret, snippets["Claude Code"])
        self.assertNotIn("raw_x_key_999", snippets["Claude Code"])
        self.assertIn("Bearer <your token>", snippets["Claude Code"])
        self.assertIn("<your x-api-key>", snippets["Claude Code"])
        cursor = json.loads(snippets["Cursor (~/.cursor/mcp.json)"])
        headers = cursor["mcpServers"]["example-secret-server"]["headers"]
        self.assertEqual(headers, {"Authorization": "Bearer <your token>", "X-API-Key": "<your x-api-key>"})

    def test_registry_secret_headers_render_cleanly(self):
        reg_path = ROOT / "data" / "registry.json"
        if not reg_path.exists():
            self.skipTest("data/registry.json missing")
        reg = json.loads(reg_path.read_text())
        for entry in reg:
            for remote in entry.get("remotes") or []:
                for header in remote.get("headers") or []:
                    if header.get("name") and header.get("isRequired") and header.get("isSecret"):
                        rendered = _header_placeholder(header)
                        if "{" not in rendered and "<" not in rendered:
                            self.fail(f"Unexpected non-placeholder output {rendered!r} for {entry['name']}")


if __name__ == "__main__":
    unittest.main()
