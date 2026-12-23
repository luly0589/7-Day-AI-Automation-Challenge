"""Verify native report requests without contacting Google Sheets."""
import csv
import io
import unittest
from unittest.mock import Mock
from unittest.mock import patch


from webapp import integrations, report, server
from reportlab.lib.pagesizes import A4
from reportlab.platypus import Flowable, Paragraph

from webapp.report_pdf import BarChart, TrendChart, WIDTH, generate_pdf


def product(name="Desk lamp", code="USD", price=25, **fields):
    return {"product_name": name, "currency": code, "current_price": price,
            "product_url": "https://example.com/lamp", "asin_or_product_id": "LAMP1", **fields}


class ReportTests(unittest.TestCase):
    def test_report_endpoint_handles_success_authentication_and_failure(self):
        for error in (None, ValueError("Connect Google Sheets before exporting."), RuntimeError("Google API unavailable.")):
            with self.subTest(error=error):
                handler = object.__new__(server.Handler)
                handler.path = "/api/jobs/saved/report"
                handler.headers = {}
                handler.payload = Mock(return_value={"sheet_id": "test"})
                handler.respond = Mock()
                job = {"id": "saved", "demo": False, "raw_json": "[]",
                       "rows_json": '[{"product_name":"Lamp","product_url":"https://example.com"}]'}
                url = "https://docs.google.com/spreadsheets/d/test/edit#gid=51001"
                with patch.object(server.store, "get", return_value=job), patch.object(
                    server, "publish_saved_report", return_value=url, side_effect=error
                ) as publish:
                    handler.do_POST()
                self.assertEqual(handler.respond.call_args.args[0], 400 if error else 200)
                self.assertEqual(handler.respond.call_args.args[1], {"error": str(error)} if error else {"url": url})
                publish.assert_called_once()

    def test_mixed_currency_and_missing_values(self):
        rows = [product(rating=4.5), product(code="EUR", rating=None), product(price=None)]
        values, charts = report.dashboard(rows, [], 1)
        kpis = [cell["userEnteredValue"] for cell in values[3]]
        self.assertEqual(kpis[0], {"numberValue": 3})
        self.assertEqual(kpis[1:4], [{"stringValue": "Unavailable"}] * 3)
        self.assertEqual(kpis[4], {"numberValue": 4.5})
        titles = [item["addChart"]["chart"]["spec"]["title"] for item in charts]
        self.assertFalse(any("Current vs original" in title for title in titles))
        self.assertFalse(any("trend" in title for title in titles))

    def test_history_deduplicates_and_compares_only_like_currencies(self):
        first, second = product(), product(price=19)
        records = [
            {"id": "a", "created": "2026-01-01", "rows": [first, first]},
            {"id": "b", "created": "2026-01-02", "rows": [second, product(code="EUR", price=90)]},
        ]
        history = report.observations(records, {report.identity(first)})
        self.assertEqual([row[5] for row in history], [None, -6, None])
        _, charts = report.dashboard([second], history, 1)
        trends = [entry["addChart"]["chart"]["spec"] for entry in charts
                  if entry["addChart"]["chart"]["spec"]["basicChart"]["chartType"] == "LINE"]
        self.assertEqual(len(trends), 1)
        self.assertIn("(USD)", trends[0]["title"])

    def test_google_publish_batches_native_charts_and_product_formatting(self):
        connection = integrations.GoogleConnection()
        workbook = {"spreadsheetUrl": "https://docs.google.com/spreadsheets/d/test/edit",
                    "sheets": [{"properties": {"title": "Existing work", "sheetId": 3}}]}
        row = product(original_price=40, discount_percentage=10, rating=4.2, review_count=12,
                      main_image_url="https://example.com/photo.jpg")
        other = dict(row, product_name="Floor lamp", asin_or_product_id="LAMP2")
        with patch.object(connection, "access_token", return_value="test"), patch(
            "webapp.integrations.request_json", side_effect=[workbook, {}]
        ) as request:
            url = connection.publish_report("test", [row, other], [])
        endpoint, method, _, body = request.call_args.args
        self.assertTrue(endpoint.endswith(":batchUpdate"))
        self.assertEqual(method, "POST")
        changes = body["requests"]
        self.assertEqual([change["addSheet"]["properties"]["title"] for change in changes
                          if "addSheet" in change], list(report.TABS))
        self.assertEqual(sum("addChart" in item for item in changes), 4)
        self.assertTrue(url.endswith("#gid=51001"))
        self.assertNotIn('"sheetId": 3,', __import__("json").dumps(changes))
        cells = report.product_cells(row)
        self.assertEqual(cells[4]["userEnteredValue"], {"numberValue": 25})
        self.assertEqual(cells[7]["userEnteredValue"], {"numberValue": .1})
        self.assertIn("formulaValue", cells[0]["userEnteredValue"])
        self.assertIn('IFERROR(IMAGE(', cells[0]["userEnteredValue"]["formulaValue"])
        self.assertEqual(cells[12]["userEnteredFormat"]["textFormat"]["link"]["uri"], row["product_url"])
        dashboard_grid = next(item["updateCells"] for item in changes
                              if "updateCells" in item and item["updateCells"]["range"]["sheetId"] == 51001)
        for change in changes:
            if "addChart" not in change:
                continue
            chart = change["addChart"]["chart"]["spec"]["basicChart"]
            domain = chart["domains"][0]["domain"]["sourceRange"]["sources"][0]
            series = [item["series"]["sourceRange"]["sources"][0] for item in chart["series"]]
            self.assertEqual(domain["sheetId"], 51001)
            self.assertEqual(domain["endRowIndex"] - domain["startRowIndex"], 3)
            start = domain["startRowIndex"]
            self.assertEqual(dashboard_grid["rows"][start]["values"][0]["userEnteredValue"]["stringValue"], "Product")
            self.assertEqual(dashboard_grid["rows"][start + 1]["values"][0]["userEnteredValue"]["stringValue"], "Desk lamp")
            for source in series:
                self.assertEqual(source["startRowIndex"], start)
                self.assertEqual(source["endRowIndex"], domain["endRowIndex"])
                cell = dashboard_grid["rows"][start + 1]["values"][source["startColumnIndex"]]
                self.assertIn("numberValue", cell["userEnteredValue"])
        self.assertTrue(any("setBasicFilter" in item for item in changes))
        self.assertTrue(any("REGEXMATCH" in str(item) for item in changes if "addConditionalFormatRule" in item))

    def test_repeat_refresh_reuses_tabs_and_replaces_only_managed_charts(self):
        workbook = {"sheets": [
            {"properties": {"title": title, "sheetId": index},
             "developerMetadata": [{"metadataKey": report.OWNER}]}
            for index, title in enumerate(report.TABS)
        ]}
        workbook["sheets"][0]["charts"] = [
            {"chartId": 10, "spec": {"altText": report.OWNER + ": Old chart"}},
            {"chartId": 12, "spec": {"altText": "Unrelated chart"}},
        ]
        requests, _ = report.report_requests(workbook, [product()], [])
        self.assertFalse(any("addSheet" in request for request in requests))
        self.assertEqual([request["deleteEmbeddedObject"]["objectId"] for request in requests
                          if "deleteEmbeddedObject" in request], [10])
        workbook["sheets"][0]["developerMetadata"] = []
        with self.assertRaisesRegex(ValueError, "unrelated"):
            report.report_requests(workbook, [product()], [])

    def test_csv_uses_readable_headers_and_escapes_hostile_text(self):
        row = product(name='Lampe, "édition"', price=13.5, product_description="Two lines\nStill one cell",
                      seller="=1+2")
        saved = next(csv.DictReader(io.StringIO(server.csv_bytes([row]).decode("utf-8-sig"))))
        self.assertEqual(saved["Product name"], row["product_name"])
        self.assertEqual(saved["Product description"], row["product_description"])
        self.assertEqual(saved["Current price"], "13.5")
        self.assertEqual(saved["Seller"], "'=1+2")

    def test_pdf_is_generated_without_external_requests(self):
        rows = [product(name="Lamp"), product(name="Floor lamp", code="EUR", price=22)]
        pdf = generate_pdf(rows, [], demo=True, image_loader=lambda url: None)
        self.assertTrue(pdf.startswith(b"%PDF"))

    def test_trend_chart_reserves_its_drawing_area(self):
        points = [("2026-01-01", 25), ("2026-01-02", 19)]
        for values in (points, [(date, 25) for date, _ in points]):
            with self.subTest(points=values):
                chart = TrendChart(values)
                width, height = chart.wrap(WIDTH, 700)
                self.assertGreaterEqual(width, WIDTH - 12)
                self.assertGreaterEqual(height, 105)
                self.assertLessEqual(width, WIDTH)

    def test_pdf_paginates_charts_without_overlapping_headings(self):
        rows = [product(name=f"Lamp {index}", asin_or_product_id=f"LAMP{index}",
                        original_price=40, rating=4.2, review_count=12,
                        discount_percentage=10) for index in range(4)]
        records = [{"id": str(day), "created": f"2026-01-0{day}",
                    "rows": [dict(row, current_price=30 - day) for row in rows]}
                   for day in (1, 2)]
        history = report.observations(records, {report.identity(row) for row in rows})
        placements = []
        original = Flowable.drawOn

        def record(flowable, canvas, x, y, _sW=0):
            is_chart = isinstance(flowable, (BarChart, TrendChart))
            is_heading = isinstance(flowable, Paragraph) and flowable.style.name == "Section"
            if is_chart or is_heading:
                placements.append((canvas.getPageNumber(), x, y,
                                   flowable.width, flowable.height, is_chart))
            return original(flowable, canvas, x, y, _sW)

        with patch.object(Flowable, "drawOn", new=record):
            pdf = generate_pdf(rows, history, demo=True, image_loader=lambda url: None)
        self.assertTrue(pdf.startswith(b"%PDF"))
        charts = [item for item in placements if item[-1]]
        self.assertEqual(len(charts), 8)
        self.assertGreater(len({item[0] for item in charts}), 1)
        for index, (page, x, y, width, height, _) in enumerate(placements):
            self.assertGreaterEqual(x, 46)
            self.assertGreaterEqual(y, 51)
            self.assertLessEqual(x + width, A4[0] - 46 + .01)
            self.assertLessEqual(y + height, A4[1] - 46 + .01)
            for other in placements[index + 1:]:
                if page == other[0]:
                    self.assertTrue(y + height <= other[2] + .01 or
                                    other[2] + other[4] <= y + .01,
                                    "Chart or heading overlaps another layout block")
