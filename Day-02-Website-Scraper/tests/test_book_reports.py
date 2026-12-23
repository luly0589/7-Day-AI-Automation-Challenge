"""Regressions for saved mixed-symbol book reports and evidence-based ratings."""
import csv
import io
import json
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from webapp import product, report, server
from webapp.currency import normalize_currency
from webapp.rating import html_rating
from webapp.currency import currency_from_markdown


def saved_books():
    return json.loads((Path(__file__).parent / "fixtures/books_saved.json").read_text())


class BookReportTests(unittest.TestCase):
    def test_google_brand_styles_all_tabs_without_changing_saved_values(self):
        rows = saved_books()
        original = json.dumps(rows)
        requests, dashboard_id = report.report_requests({}, rows, [])
        grids = [item["updateCells"] for item in requests if "updateCells" in item]
        products = next(item for item in grids if item["range"]["sheetId"] == dashboard_id + 1)
        self.assertEqual(products["rows"][1]["values"], report.product_cells(rows[0]))
        properties = [item["updateSheetProperties"]["properties"] for item in requests
                      if "updateSheetProperties" in item]
        self.assertEqual([item["tabColorStyle"]["rgbColor"] for item in properties],
                         [report.BLACK, report.SAND, report.SAND])
        formats = [item["repeatCell"] for item in requests if "repeatCell" in item]
        for sheet in properties:
            self.assertTrue(any(item["range"]["sheetId"] == sheet["sheetId"] and
                                item["cell"]["userEnteredFormat"].get("textFormat", {}).get("fontFamily") == "Arial"
                                for item in formats))
        cards = next(item for item in formats if item["range"]["sheetId"] == dashboard_id
                     and item["range"]["startRowIndex"] == 3)
        self.assertEqual(cards["cell"]["userEnteredFormat"]["backgroundColor"], report.SAND)
        self.assertEqual(cards["range"]["endColumnIndex"], 6)
        for item in requests:
            if "addChart" in item:
                spec = item["addChart"]["chart"]["spec"]
                self.assertEqual(spec["backgroundColor"], report.WARM_WHITE)
                self.assertTrue(all(series["color"] in (report.BLACK, report.SAND)
                                    for series in spec["basicChart"]["series"]))
        self.assertEqual(json.dumps(rows), original)

    def test_latest_responses_recover_currency_without_inventing_ratings(self):
        fixture = Path(__file__).parent / "fixtures/books_latest_responses.json"
        records = json.loads(fixture.read_text(encoding="utf-8"))
        responses = [record["response"] for record in records]
        with patch("webapp.product.load_api_key", return_value=""), patch(
            "webapp.product.scrape_page", side_effect=responses
        ):
            rows, _ = product.extract_products([record["url"] for record in records])
        self.assertEqual(len(rows), 5)
        self.assertTrue(all(row["currency"] == "GBP" and row["rating"] is None for row in rows))
        self.assertEqual([row["main_image_url"] for row in rows],
                         [response["data"]["json"]["main_image_url"] for response in responses])
        self.assertAlmostEqual(report.metrics_for(rows)[1][1], 51.532)

    def test_price_evidence_requires_matching_product_amount_and_currency(self):
        for markdown in ("# Another book\n£53.74", "# Book\n£50.00",
                         "# Book\n$53.74", "# Book\n£53.74\n€53.74",
                         "# Book\n---\n£53.74"):
            with self.subTest(markdown=markdown):
                self.assertIsNone(currency_from_markdown(markdown, "Book", 53.74))

    def test_saved_job_recovers_currency_only_from_matching_price_evidence(self):
        rows = [
            {"product_name": "Book", "current_price": 53.74, "currency": None},
            {"product_name": "Other book", "current_price": 53.74, "currency": None},
        ]
        response = {"data": {"markdown": "# Book\n&pound;53.74"}}
        job = {"rows_json": json.dumps(rows), "raw_json": json.dumps([response, response])}

        self.assertEqual([row["currency"] for row in server.store.saved_rows(job)], ["GBP", None])
        self.assertEqual(json.loads(job["rows_json"]), rows)

    def test_currency_symbols_codes_and_ambiguity(self):
        for value, expected in (("£", "GBP"), ("€", "EUR"), (" gbp ", "GBP"),
                                ("&pound;", "GBP"), ("ｅｕｒ", "EUR"), ("$", None), ("¥", None)):
            with self.subTest(value=value):
                self.assertEqual(normalize_currency(value), expected)
                result = {"data": {"markdown": "Product", "json": {"product_name": "Book", "currency": value}}}
                self.assertEqual(product.product_from_result(result, "https://example.com")["currency"], expected)

    def test_five_saved_books_share_price_metrics_and_chart(self):
        rows = saved_books()
        self.assertEqual(len(rows), 5)
        metrics = report.metrics_for(rows)
        self.assertAlmostEqual(metrics[1][1], 51.532)
        self.assertEqual(metrics[2][1], 47.82)
        self.assertEqual(metrics[3][1], 54.23)
        self.assertIn("GBP", metrics[1][2]["pattern"])
        values, charts = report.dashboard(rows, [], 1)
        price_charts = [item["addChart"]["chart"]["spec"] for item in charts
                        if "Current vs original price" in item["addChart"]["chart"]["spec"]["title"]]
        self.assertEqual(len(price_charts), 1)
        spec = price_charts[0]
        self.assertIn("GBP", spec["title"])
        domain = spec["basicChart"]["domains"][0]["domain"]["sourceRange"]["sources"][0]
        self.assertEqual(domain["endRowIndex"] - domain["startRowIndex"], 6)
        self.assertEqual(len(values[domain["startRowIndex"] + 1:domain["endRowIndex"]]), 5)
        self.assertTrue(all(row["rating"] is None for row in rows))

    def test_csv_sheets_and_saved_interface_use_iso_codes(self):
        rows = saved_books()
        csv_rows = list(csv.DictReader(io.StringIO(server.csv_bytes(rows).decode("utf-8-sig"))))
        self.assertEqual({row["Currency"] for row in csv_rows}, {"GBP"})
        self.assertEqual({report.product_cells(row)[6]["userEnteredValue"]["stringValue"] for row in rows}, {"GBP"})
        handler = object.__new__(server.Handler)
        handler.path = "/api/jobs/books"
        handler.respond = Mock()
        job = {"id": "books", "demo": False, "destination": "none", "destination_url": "",
               "rows_json": json.dumps(rows), "raw_json": "{}"}
        with patch.object(server.store, "get", return_value=job), patch.object(server.store, "options", return_value={}), patch.object(server.store, "report_link", return_value=""):
            handler.do_GET()
        self.assertEqual({row["currency"] for row in handler.respond.call_args.args[1]["rows"]}, {"GBP"})
        self.assertEqual(rows[0]["currency"], "£")

    def test_generic_rating_evidence(self):
        for html, expected in (
            ('<p class="star-rating Three"></p>', 3),
            ('<div class="rating Five"></div>', 5),
            ('<meta itemprop="ratingValue" content="4.5">', 4.5),
            ('<span itemprop="ratingValue">4.2</span>', 4.2),
            ('<div data-rating="3.5"></div>', 3.5),
            ('<div aria-label="4 out of 5 stars"></div>', 4),
            ('<p class="Three">No rating context</p>', None),
            ('<div data-rating="4" data-rating-max="10"></div>', None),
            ('<div data-rating="9"></div>', None),
            ('<meta itemprop="ratingValue" content="4"><meta itemprop="bestRating" content="10">', None),
            ('<p class="star-rating Three"></p><p class="star-rating Five"></p>', None),
            ('<p>No rating evidence</p>', None),
        ):
            with self.subTest(html=html):
                self.assertEqual(html_rating(html), expected)

    def test_requests_html_and_only_fills_missing_rating(self):
        result = {"data": {"rawHtml": '<p class="star-rating Two"></p>', "json": {"product_name": "Book"}}}
        with patch("webapp.product.load_api_key", return_value="test"), patch("webapp.product.scrape_page", return_value=result) as request:
            rows, _ = product.extract_products(["https://example.com"])
        self.assertIn("rawHtml", request.call_args.kwargs["formats"])
        self.assertEqual(rows[0]["rating"], 2)
        result["data"]["json"]["rating"] = 4.5
        self.assertEqual(product.product_from_result(result, "https://example.com")["rating"], 4.5)
