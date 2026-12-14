"""Local workflow checks; no external service calls."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from webapp import extraction, integrations, product, security, server, store


class WebAppTests(unittest.TestCase):
    def test_private_urls_blocked(self):
        with self.assertRaises(ValueError):
            security.public_url("http://127.0.0.1/admin")

    def test_demo_skips_firecrawl(self):
        with patch("webapp.extraction.scrape_page") as scrape:
            rows, result = extraction.extract("https://example.com", ["markdown"], "", demo=True)
        scrape.assert_not_called()
        self.assertTrue(result["sample"])
        self.assertEqual(len(rows), 2)

    def test_structured_rows(self):
        result = {"data": {"json": {"companies": [{"name": "A"}, {"name": "B"}]}}}
        self.assertEqual(extraction.rows_from_result(result), [{"name": "A"}, {"name": "B"}])

    def test_demo_job_workflow_without_export(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(store, "DATA_DIR", Path(folder)), patch.object(server.GOOGLE, "export") as export:
            store.create("job1", "https://example.com/demo", "google", True)
            server.process("job1", {"url": "https://example.com/demo", "formats": ["markdown"], "prompt": "", "destination": "google", "destination_id": "sheet", "mapping": {}, "demo": True})
            job = store.get("job1")
            self.assertEqual(job["status"], "complete")
            self.assertEqual(len(json.loads(job["rows_json"])), 2)
            export.assert_not_called()

    def test_google_export_builds_rows_once(self):
        connection = integrations.GoogleConnection()
        with patch.object(connection, "sheet", return_value={"id": "sheet123", "title": "Test", "url": "https://docs.google.com/spreadsheets/d/sheet123/edit", "tab": "Sheet1"}), patch.object(connection, "access_token", return_value="token"), patch("webapp.integrations.request_json", return_value={}) as send:
            url = connection.export("sheet123", [{"name": "A", "city": "Boston"}])
        self.assertIn("sheet123", url)
        self.assertEqual(send.call_args.args[3]["values"], [["name", "city"], ["A", "Boston"]])

    def test_notion_export_maps_properties(self):
        database = {"url": "https://notion.so/db", "properties": {"Name": {"type": "title"}, "Service": {"type": "rich_text"}}}
        with patch("webapp.integrations.setting", return_value="token"), patch("webapp.integrations.request_json", side_effect=[database, {}]) as send:
            url = integrations.notion_export("db123", [{"company": "A", "service": "Design"}], {"Name": "company", "Service": "service"})
        self.assertEqual(url, "https://notion.so/db")
        self.assertEqual(send.call_args.args[3]["properties"]["Service"]["rich_text"][0]["text"]["content"], "Design")

    def test_product_notion_export_maps_readable_properties(self):
        database = {"url": "https://notion.so/db", "properties": {
            "Name": {"type": "title"}, "Brand": {"type": "rich_text"},
            "Current price": {"type": "number"}, "Product link": {"type": "url"},
        }}
        row = {"product_name": "Desk lamp", "brand": "Acme", "current_price": 19.5,
               "product_url": "https://example.com/lamp"}
        with patch("webapp.integrations.setting", return_value="token"), patch(
            "webapp.integrations.request_json", side_effect=[database, {}]
        ) as send:
            integrations.notion_export("db123", [row], {})
        properties = send.call_args.args[3]["properties"]
        self.assertEqual(properties["Name"]["title"][0]["text"]["content"], "Desk lamp")
        self.assertEqual(properties["Brand"]["rich_text"][0]["text"]["content"], "Acme")
        self.assertEqual(properties["Current price"]["number"], 19.5)
        self.assertEqual(properties["Product link"]["url"], row["product_url"])

    def test_product_schema_and_missing_values(self):
        response = {"success": True, "data": {"metadata": {"statusCode": 200}, "markdown": "Desk lamp details", "json": {"product_name": "Desk lamp", "current_price": 19.5, "rating": 4.2}}}
        with patch("webapp.product.scrape_page", return_value=response) as scrape, patch("webapp.product.load_api_key", return_value="test"):
            rows, _ = product.extract_products(["https://example.com/lamp"])
        self.assertEqual(scrape.call_args.kwargs["schema"], product.SCHEMA)
        self.assertEqual(rows[0]["current_price"], 19.5)
        self.assertIsNone(rows[0]["brand"])
        self.assertEqual(rows[0]["product_url"], "https://example.com/lamp")

    def test_product_rejects_block_and_missing_json(self):
        with self.assertRaisesRegex(ValueError, "CAPTCHA"):
            product.product_from_result({"data": {"metadata": {"statusCode": 200}, "markdown": "Robot Check CAPTCHA"}}, "https://example.com")
        with self.assertRaisesRegex(ValueError, "structured product JSON"):
            product.product_from_result({"data": {"metadata": {"statusCode": 200}, "markdown": "ordinary page"}}, "https://example.com")

    def test_product_google_export_keeps_numeric_cells(self):
        connection = integrations.GoogleConnection()
        row = {key: None for key in product.FIELDS}
        row.update(product_name="Desk lamp", current_price=19.5, rating=4.2)
        with patch.object(connection, "access_token", return_value="token"), patch(
            "webapp.integrations.request_json",
            side_effect=[{"spreadsheetUrl": "https://docs.google.com/spreadsheets/d/sheet123/edit"}, {}],
        ) as send:
            connection.export("sheet123", [row], product=True)
        self.assertTrue(send.call_args.args[0].endswith(":batchUpdate"))
        rows = next(item["updateCells"]["rows"] for item in send.call_args.args[3]["requests"]
                    if "updateCells" in item and item["updateCells"]["range"]["sheetId"] == 51002)
        headers = [value["userEnteredValue"]["stringValue"] for value in rows[0]["values"]]
        values = rows[1]["values"]
        self.assertEqual(values[headers.index("Current price")]["userEnteredValue"], {"numberValue": 19.5})
        self.assertEqual(values[headers.index("Rating")]["userEnteredValue"], {"numberValue": 4.2})
        self.assertEqual(values[headers.index("Brand")], {})

    def test_saved_preview_can_publish_without_reextracting(self):
        url = "https://example.com/lamp"
        rows = [{"product_name": "Lamp", "product_url": url, "currency": "USD", "current_price": 19.5}]
        with tempfile.TemporaryDirectory() as folder, patch.object(store, "DATA_DIR", Path(folder)), patch.object(
            server.GOOGLE, "export", return_value="https://docs.google.com/spreadsheets/d/test/edit#gid=51001"
        ) as export:
            store.create("saved", url, "none", False)
            store.save_options("saved", {"mode": "product", "destination": "none"})
            store.update("saved", status="complete", rows_json=json.dumps(rows))
            link = server.publish_saved_report("saved", "test", rows)
            self.assertEqual(store.report_link("saved"), link)
            self.assertEqual(store.get("saved")["destination"], "none")
            self.assertEqual(export.call_args.kwargs["history"][0][4], 19.5)

    def test_product_requires_review_and_exports_once(self):
        row = {key: None for key in product.FIELDS}
        row["product_name"] = "Desk lamp"
        options = {"mode": "product", "urls": ["https://example.com/lamp"], "url": "https://example.com/lamp", "formats": [], "prompt": "", "destination": "google", "destination_id": "sheet123", "mapping": {}, "demo": False}
        with tempfile.TemporaryDirectory() as folder, patch.object(store, "DATA_DIR", Path(folder)), patch("webapp.server.extract_products", return_value=([row], [{}])), patch.object(server.GOOGLE, "export", return_value="https://docs.google.com/sheet") as export:
            store.create("product1", options["url"], "google", False)
            store.save_options("product1", options)
            server.process("product1", options)
            self.assertEqual(store.get("product1")["status"], "ready")
            export.assert_not_called()
            server.export_product_job("product1")
            self.assertEqual(store.get("product1")["status"], "complete")
            with self.assertRaises(ValueError):
                server.export_product_job("product1")
            export.assert_called_once()


if __name__ == "__main__":
    unittest.main()
