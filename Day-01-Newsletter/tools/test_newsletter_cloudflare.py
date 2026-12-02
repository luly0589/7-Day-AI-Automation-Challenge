"""Offline checks for Cloudflare images and newsletter email formatting."""
# 1. Imports
import base64
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import requests
import newsletter

JPEG = b"\xff\xd8\xff\xe0example-jpeg"
PNG = b"\x89PNG\r\n\x1a\nexample-png"
EDITION = {
    "subject": "Example", "preheader": "Preview", "title": "Example",
    "introduction": "Introduction [1]", "sections": [{"heading": "Details", "paragraphs": ["Text [1]"]}],
    "image_prompt": "A robot", "image_alt": "A robot", "sources": [{"title": "Source", "url": "https://example.com"}],
}


# 2. Mocked test cases
class CloudflareTests(unittest.TestCase):
    """Check generation and preview paths without contacting external services."""

    def setUp(self):
        """Create a disposable edition directory and dummy credentials."""
        self.temp = tempfile.TemporaryDirectory(dir=newsletter.ROOT / ".tmp")
        self.addCleanup(self.temp.cleanup)
        self.out = Path(self.temp.name)
        env = patch.dict(newsletter.os.environ, {"CLOUDFLARE_ACCOUNT_ID": "test-account", "CLOUDFLARE_API_TOKEN": "test-token", "GEMINI_API_KEY": "test-key"})
        env.start()
        self.addCleanup(env.stop)

    def test_jpeg_response_and_request(self):
        """Decode a JPEG response and use the documented model and timeout."""
        response = MagicMock()
        response.json.return_value = {"success": True, "result": {"image": base64.b64encode(JPEG).decode()}}
        with patch.object(newsletter.requests, "request", return_value=response) as request:
            path = newsletter.infographic("A robot", self.out)
        self.assertEqual(path.name, "infographic.jpg")
        self.assertEqual(path.read_bytes(), JPEG)
        self.assertIn("/accounts/test-account/ai/run/@cf/black-forest-labs/flux-1-schnell", request.call_args.args[1])
        self.assertEqual(request.call_args.kwargs["timeout"], 120)
        payload = request.call_args.kwargs["json"]
        self.assertEqual(payload["steps"], 4)
        self.assertIn("A robot", payload["prompt"])
        self.assertIn("16:9", payload["prompt"])
        self.assertIn("No text, numbers, charts", payload["prompt"])
        for color in newsletter.BRAND.values():
            self.assertIn(color, payload["prompt"])
        self.assertLessEqual(len(payload["prompt"]), 2048)

    def test_newsletter_template(self):
        """Render the brand palette, escaped text, section number and source links."""
        edition = {**EDITION, "title": "Technology <today>", "sections": [{"heading": "Overview", "paragraphs": ["Details [1]"]}]}
        result = newsletter.render(edition, "cid:newsletter-infographic")
        for color in newsletter.BRAND.values():
            self.assertIn(color, result)
        self.assertIn("Technology &lt;today&gt;", result)
        self.assertIn("NEWSLETTER", result)
        self.assertIn("SECTION 01", result)
        self.assertIn('href="https://example.com"', result)
        self.assertIn("max-width:640px", result)
        self.assertIn('src="cid:newsletter-infographic"', result)

    def test_long_prompt_is_bounded(self):
        """Keep Cloudflare prompts within the model's documented length limit."""
        response = {"success": True, "result": {"image": base64.b64encode(JPEG).decode()}}
        with patch.object(newsletter, "api", return_value=response) as request:
            newsletter.infographic("x" * 5000, self.out)
        self.assertLessEqual(len(request.call_args.kwargs["json"]["prompt"]), 2048)

    def test_png_and_preview(self):
        """Keep the preview data URI consistent with actual PNG image bytes."""
        response = {"success": True, "result": {"image": base64.b64encode(PNG).decode()}}
        with patch.object(newsletter, "ROOT", self.out), patch.object(newsletter, "research", return_value=EDITION), patch.object(newsletter, "api", return_value=response):
            newsletter.prepare(SimpleNamespace(topic="topic", audience="readers", language="English"))
        edition_dir = next((self.out / ".tmp").iterdir())
        self.assertEqual((edition_dir / "infographic.png").read_bytes(), PNG)
        self.assertIn("data:image/png;base64," + base64.b64encode(PNG).decode(), (edition_dir / "preview.html").read_text(encoding="utf-8"))
        self.assertIn("cid:newsletter-infographic", (edition_dir / "email.html").read_text(encoding="utf-8"))

    def test_invalid_responses(self):
        """Reject provider failures, invalid Base64, and unsupported image data."""
        responses = [
            {"success": False}, {"result": {}}, {"result": {"image": "!invalid!"}},
            {"result": {"image": base64.b64encode(b"not an image").decode()}},
        ]
        for response in responses:
            with self.subTest(response=response), patch.object(newsletter, "api", return_value=response):
                with self.assertRaises((ValueError, RuntimeError)):
                    newsletter.infographic("topic", self.out)
        self.assertFalse(list(self.out.iterdir()))

    def test_timeout_propagates(self):
        """Propagate request timeouts without creating an image file."""
        with patch.object(newsletter.requests, "request", side_effect=requests.Timeout("timed out")):
            with self.assertRaises(requests.Timeout):
                newsletter.infographic("topic", self.out)
        self.assertFalse(list(self.out.iterdir()))

    def test_email_mime_without_sending(self):
        """Build a Gmail message with a matching inline JPEG MIME attachment."""
        from email import policy
        from email.parser import BytesParser
        (self.out / "edition.json").write_text(json.dumps(EDITION), encoding="utf-8")
        (self.out / "infographic.jpg").write_bytes(JPEG)
        (self.out / "email.html").write_text(newsletter.render(EDITION, "cid:newsletter-infographic"), encoding="utf-8")
        (self.out / "email.txt").write_text(newsletter.plain_text(EDITION), encoding="utf-8")
        credentials = MagicMock(valid=True)
        service = MagicMock()
        service.users().messages().send().execute.return_value = {"id": "mock-id"}
        with patch.object(Path, "exists", return_value=True), patch("google.oauth2.credentials.Credentials.from_authorized_user_file", return_value=credentials), patch("googleapiclient.discovery.build", return_value=service):
            newsletter.send(SimpleNamespace(edition=str(self.out), to=["reader@example.com"]))
        raw = service.users().messages().send.call_args.kwargs["body"]["raw"]
        message = BytesParser(policy=policy.default).parsebytes(base64.urlsafe_b64decode(raw))
        attachment = next(part for part in message.walk() if part.get_content_type() == "image/jpeg")
        self.assertEqual(attachment.get_payload(decode=True), JPEG)
        self.assertEqual(attachment["Content-ID"], "<newsletter-infographic>")
        self.assertEqual(message["To"], "reader@example.com")


# 3. Script entry point
if __name__ == "__main__":
    unittest.main()
