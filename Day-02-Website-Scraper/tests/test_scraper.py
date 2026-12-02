"""Focused tests for request building and error handling."""

# 1. Imports
import io
import json
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

import scraper


# 2. Scraper behavior
class ScraperTests(unittest.TestCase):
    def test_request_includes_formats_and_structured_schema(self):
        response = io.BytesIO(b'{"success": true, "data": {"markdown": "Hello"}}')
        schema = {"type": "object", "properties": {"name": {"type": "string"}}}
        with patch("scraper.urlopen", return_value=response) as open_url:
            result = scraper.scrape_page("https://example.com", "test-key", prompt="Find name", schema=schema)
        request = open_url.call_args.args[0]
        payload = json.loads(request.data)
        self.assertEqual(payload["formats"][:3], ["markdown", "links", "images"])
        self.assertEqual(payload["formats"][3], {"type": "json", "prompt": "Find name", "schema": schema})
        self.assertEqual(result["data"]["markdown"], "Hello")

    def test_rejects_invalid_url_before_network_call(self):
        with patch("scraper.urlopen") as open_url:
            with self.assertRaises(ValueError):
                scraper.scrape_page("file:///secret", "")
        open_url.assert_not_called()

    def test_http_errors_do_not_expose_response_body(self):
        error = HTTPError("https://api.firecrawl.dev", 401, "Unauthorized", {}, io.BytesIO(b"secret"))
        with patch("scraper.urlopen", side_effect=error):
            with self.assertRaises(RuntimeError) as caught:
                scraper.scrape_page("https://example.com", "test-key")
        self.assertIn("401", str(caught.exception))
        self.assertNotIn("secret", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
