"""Offline tests for web search, Gemini generation and citation validation."""
# 1. Imports
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
import newsletter

RESULTS = [{"href": "https://example.org/news", "title": "Example", "body": "Verified report."}]
EDITION = {"subject": "News", "preheader": "Details", "title": "Topic", "introduction": "A report. [1]", "sections": [{"heading": "Update", "paragraphs": ["Details. [1]"]}], "image_prompt": "An illustration", "image_alt": "Illustration"}

# 2. Mocked test cases
class ResearchTests(unittest.TestCase):
    """Exercise requests and validation without network access."""
    def setUp(self):
        """Prepare mock SDK modules, search results and a temporary directory."""
        import google
        self.tmp = tempfile.TemporaryDirectory(dir=newsletter.ROOT / ".tmp")
        self.addCleanup(self.tmp.cleanup)
        self.out = Path(self.tmp.name)
        self.client = MagicMock()
        self.client.models.generate_content.return_value.model_dump.return_value = {"candidates": [{"finish_reason": "STOP", "content": {"parts": [{"text": json.dumps(EDITION)}]}}]}
        self.search = MagicMock()
        self.search.text.return_value = RESULTS
        self.ddgs_error = type("DDGSException", (Exception,), {})
        ddgs = SimpleNamespace(DDGS=MagicMock(return_value=self.search))
        sdk = SimpleNamespace(Client=MagicMock(return_value=self.client), types=SimpleNamespace(HttpOptions=lambda **kw: SimpleNamespace(**kw), HttpRetryOptions=lambda **kw: SimpleNamespace(**kw), GenerateContentConfig=lambda **kw: SimpleNamespace(**kw)))
        for obj in (patch.object(google, "genai", sdk, create=True), patch.dict(sys.modules, {"google.genai": sdk, "ddgs": ddgs, "ddgs.exceptions": SimpleNamespace(DDGSException=self.ddgs_error)}), patch.dict(newsletter.os.environ, {"GEMINI_API_KEY": "dummy-key", "GEMINI_MODEL": "gemini-3.5-flash-lite"})):
            obj.start()
            self.addCleanup(obj.stop)
        self.sdk, self.ddgs = sdk, ddgs

    def test_research(self):
        """Pass source URLs to Gemini and use only search results for links."""
        edition = newsletter.research("oceans", "teachers", "Spanish", self.out)
        self.assertEqual(edition["sources"], [{"title": "Example", "url": "https://example.org/news"}])
        call = self.client.models.generate_content.call_args.kwargs
        self.assertEqual(call["model"], "gemini-3.5-flash-lite")
        self.assertIn("https://example.org/news", call["contents"])
        self.assertIn("teachers", call["contents"])
        self.assertIn("Spanish", call["contents"])
        self.assertEqual(call["config"].response_mime_type, "application/json")
        self.assertEqual(self.ddgs.DDGS.call_args.kwargs["timeout"], 10)
        self.assertEqual(self.sdk.Client.call_args.kwargs["http_options"].timeout, 120000)
        self.assertTrue((self.out / "search_results.json").exists())

    def test_invalid_citations(self):
        """Reject missing citations, invented citation numbers, and invented URLs."""
        sources = newsletter.search_sources("topic")
        for text in ("No citation", "Unknown [2]", "URL https://invented.invalid [1]"):
            with self.subTest(text=text), self.assertRaises(ValueError):
                newsletter.validate_edition({**EDITION, "introduction": text}, sources)

    def test_search_retry_and_bad_urls(self):
        """Retry a failed search and remove bad or duplicate source URLs."""
        self.search.text.side_effect = [self.ddgs_error("temporary"), RESULTS + RESULTS + [{"href": "javascript:bad", "title": "bad", "body": "bad"}]]
        with patch.object(newsletter.time, "sleep"):
            sources = newsletter.search_sources("topic")
        self.assertEqual(len(sources), 1)
        self.assertEqual(self.search.text.call_count, 2)

    def test_search_failure(self):
        """Use a validated Wikipedia fallback after both DDGS attempts fail."""
        self.search.text.side_effect = self.ddgs_error("failure")
        response = MagicMock()
        response.json.return_value = {"query": {"pages": {"1": {"title": "Example", "fullurl": "https://en.wikipedia.org/wiki/Example", "extract": "A relevant example."}}}}
        with patch.object(newsletter.time, "sleep"), patch.object(newsletter.requests, "get", return_value=response) as get:
            sources = newsletter.search_sources("topic")
        self.assertEqual(sources[0]["url"], "https://en.wikipedia.org/wiki/Example")
        self.assertEqual(get.call_args.kwargs["timeout"], 10)
        self.assertEqual(self.search.text.call_count, 2)

    def test_both_search_providers_fail(self):
        """Stop after bounded retries when both free providers fail."""
        self.search.text.side_effect = self.ddgs_error("No results found.")
        with patch.object(newsletter.time, "sleep"), patch.object(newsletter.requests, "get", side_effect=newsletter.requests.Timeout("timed out")) as get:
            with self.assertRaisesRegex(RuntimeError, "Wikipedia fallback failed"):
                newsletter.search_sources("topic")
        self.assertEqual(get.call_count, 2)

    def test_search_error_sanitization(self):
        """Show the provider error while hiding credentials and URL parameters."""
        message = newsletter.sanitize_search_error("No results for https://example.org/search?api_key=dummy-key token=dummy-key")
        self.assertIn("No results", message)
        self.assertNotIn("dummy-key", message)

    def test_gemini_failure_redacted(self):
        """Do not reveal the API key from a provider error."""
        error = Exception()
        error.code, error.message = 429, "API key=dummy-key"
        self.client.models.generate_content.side_effect = error
        with self.assertRaises(RuntimeError) as caught:
            newsletter.research("topic", "readers", "English", self.out)
        self.assertIn("429", str(caught.exception))
        self.assertNotIn("dummy-key", str(caught.exception))

# 3. Script entry point
if __name__ == "__main__":
    unittest.main()
