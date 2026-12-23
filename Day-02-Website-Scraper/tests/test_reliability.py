"""Offline validation, bounded extraction retry and uncertain export regressions."""
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, call
from urllib.error import HTTPError, URLError

import scraper
from webapp import extraction, integrations, product, server, store


def response(**fields):
    return {"data": {"markdown": "Product details", "json": {"product_name": "Desk lamp", **fields}}}


class ReliabilityTests(unittest.TestCase):
    def test_normalizes_text_and_currency_preserving_missing_and_zero(self):
        row = product.product_from_result(response(product_name="  Desk\u00a0 lamp &amp; shade  ",
            brand=" \t ", currency=" usd ", current_price=0, review_count=12.0), "https://example.com")
        self.assertEqual(row["product_name"], "Desk lamp & shade")
        self.assertIsNone(row["brand"])
        self.assertEqual(row["currency"], "USD")
        self.assertEqual(row["current_price"], 0)
        self.assertEqual(row["review_count"], 12)
        self.assertIsInstance(row["review_count"], int)

    def test_invalid_numeric_values_and_currencies_are_rejected(self):
        invalid = {"current_price": [-1, float("nan"), float("inf"), 10**400, True, "19.5"],
                   "original_price": [-1], "rating": [-1, 5.1],
                   "discount_percentage": [-1, 101], "review_count": [-1, 1.5],
                   "currency": ["US", "123", "ZZZ", "ＵＳＤＸ"]}
        for field, values in invalid.items():
            for value in values:
                with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                    product.product_from_result(response(**{field: value}), "https://example.com")

    def test_malformed_payload_and_blank_name_have_clear_errors(self):
        for value in ([], {"data": []}, {"data": {"metadata": [1]}}, response(product_name=" \t ")):
            with self.subTest(value=value), self.assertRaises(ValueError):
                product.product_from_result(value, "https://example.com")

    def test_http_status_classification_and_attempt_limit(self):
        for code in (400, 401, 403, 404, 408, 429, 500, 502, 503, 504):
            with self.subTest(code=code), patch("scraper.time.sleep") as sleep, patch(
                "webapp.extraction.load_api_key", return_value="test"
            ), patch("scraper.urlopen", side_effect=HTTPError("https://example.com", code, "error", {}, io.BytesIO(b"private"))) as request:
                with self.assertRaises(RuntimeError):
                    extraction.extract("https://example.com", ["markdown"], "")
                count = 3 if code in scraper.TRANSIENT_HTTP else 1
                self.assertEqual(request.call_count, count)
                self.assertEqual(sleep.call_count, count - 1)

    def test_product_retries_transient_source_failure_then_succeeds(self):
        bad = {"data": {"metadata": {"statusCode": 503}}}
        with patch("webapp.product.load_api_key", return_value="test"), patch(
            "webapp.product.scrape_page", side_effect=[bad, response()]
        ) as request, patch("scraper.time.sleep") as sleep:
            rows, raw = product.extract_products(["https://example.com"])
        self.assertEqual(len(rows), 1)
        self.assertEqual(len(raw), 1)
        self.assertEqual(request.call_count, 2)
        sleep.assert_called_once_with(.5)

    def test_product_transport_retries_are_bounded_and_batch_is_not_exported(self):
        error = RuntimeError("Service unavailable")
        error.__cause__ = URLError("timeout")
        with patch("webapp.product.load_api_key", return_value="test"), patch(
            "webapp.product.scrape_page", side_effect=[response(), error, error, error]
        ) as request, patch("scraper.time.sleep") as sleep:
            with self.assertRaisesRegex(ValueError, "Product 2 of 2 failed. No products"):
                product.extract_products(["https://example.com/one", "https://example.com/two"])
        self.assertEqual(request.call_count, 4)
        self.assertEqual(sleep.call_args_list, [call(.5), call(1.0)])

    def test_product_validation_failure_does_not_retry(self):
        with patch("webapp.product.load_api_key", return_value="test"), patch(
            "webapp.product.scrape_page", return_value=response(rating=9)
        ) as request, patch("scraper.time.sleep") as sleep:
            with self.assertRaises(ValueError):
                product.extract_products(["https://example.com"])
        request.assert_called_once()
        sleep.assert_not_called()

    def test_partial_notion_export_counts_confirmed_rows_and_does_not_retry(self):
        database = {"url": "https://example.com", "properties": {"Name": {"type": "title"}}}
        for completed in (0, 1):
            with self.subTest(completed=completed), patch("webapp.integrations.setting", return_value="test"), patch(
                "webapp.integrations.request_json", side_effect=[database] + [{}] * completed + [RuntimeError("unavailable")]
            ) as request:
                with self.assertRaises(integrations.PartialExportError) as caught:
                    integrations.notion_export("id", [{"name": "A"}, {"name": "B"}], {"Name": "name"})
                self.assertIn(f"{completed} of 2 rows confirmed", str(caught.exception))
                self.assertEqual(caught.exception.status, "partial_export" if completed else "export_uncertain")
                self.assertEqual(request.call_count, completed + 2)

    def test_partial_export_status_keeps_preview_and_blocks_repeat_product_export(self):
        for product_mode in (False, True):
            with self.subTest(product_mode=product_mode), tempfile.TemporaryDirectory() as folder, patch.object(
                store, "DATA_DIR", Path(folder)
            ), patch("webapp.server.extract", return_value=([{"name": "A"}], {})), patch(
                "webapp.server.notion_export", side_effect=integrations.PartialExportError(1, 2)
            ) as export:
                store.create("job", "https://example.com", "notion", False)
                options = {"mode": "product" if product_mode else "general", "url": "https://example.com",
                           "formats": ["markdown"], "prompt": "", "demo": False,
                           "destination": "notion", "destination_id": "id", "mapping": {}}
                if product_mode:
                    store.save_options("job", options)
                    store.update("job", status="ready", rows_json=json.dumps([{"product_name": "Lamp"}]))
                    server.export_product_job("job")
                    with self.assertRaises(ValueError):
                        server.export_product_job("job")
                else:
                    server.process("job", options)
                self.assertEqual(store.get("job")["status"], "partial_export")
                self.assertTrue(json.loads(store.get("job")["rows_json"]))
                self.assertIsNone(store.exported("job"))
                export.assert_called_once()
