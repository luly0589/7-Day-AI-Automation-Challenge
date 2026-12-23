"""Local-only HTTP API and static dashboard. Run with python -m webapp.server."""
import csv
import io
import json
import logging
import os
import threading
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from . import store
from .config import setting
from .currency import normalize_currency
from .extraction import extract
from .integrations import GoogleConnection, PartialExportError, notion_databases, notion_export
from .product import extract_products
from .report import PRODUCT_COLUMNS, identity, observations
from .security import public_url

LOG = logging.getLogger("dashboard")
GOOGLE = GoogleConnection()
STATIC = Path(__file__).parent / "static"
REPORT_LOCK = threading.Lock()
ALLOWED_FORMATS = {"markdown", "html", "rawHtml", "links", "images", "branding", "product"}


def process(job_id, options):
    """Execute one job; external exports are never retried after an uncertain write."""
    try:
        store.update(job_id, status="extracting", message="Extracting page content")
        if options.get("mode") == "product":
            if options["demo"]:
                raise ValueError("Product demo data is not available; turn off demo mode for product extraction.")
            rows, raw = extract_products(options["urls"])
        else:
            rows, raw = extract(options["url"], options["formats"], options["prompt"], options["demo"])
        if not rows or all(not any(value not in (None, "") for value in row.values()) for row in rows):
            raise ValueError("The source returned no usable content; nothing was exported.")
        store.update(job_id, status="preview", message="Preparing structured results", rows_json=json.dumps(rows), raw_json=json.dumps(raw))
        if options.get("mode") == "product":
            if options["destination"] == "none":
                store.update(job_id, status="complete", message="Product preview complete. Missing values are shown as —.")
            else:
                store.update(job_id, status="ready", message="Review the products before generating your report.")
            return
        destination = options["destination"]
        if destination != "none" and not options["demo"]:
            previous = store.exported(job_id)
            if previous:
                destination_url = previous
            else:
                store.update(job_id, status="exporting", message=f"Sending rows to {destination}")
                if destination == "google":
                    destination_url = GOOGLE.export(options["destination_id"], rows)
                else:
                    destination_url = notion_export(options["destination_id"], rows, options["mapping"])
                store.mark_exported(job_id, destination_url)
        else:
            destination_url = ""
        store.update(job_id, status="complete", message="Sample data ready" if options["demo"] else "Extraction complete", destination_url=destination_url)
        LOG.info("job_complete job_id=%s destination=%s demo=%s", job_id, destination, options["demo"])
    except PartialExportError as error:
        store.update(job_id, status=error.status, message=str(error))
    except (ValueError, RuntimeError, KeyError, TypeError) as error:
        store.update(job_id, status="failed", message=str(error))
        LOG.warning("job_failed job_id=%s error_type=%s", job_id, type(error).__name__)


def export_product_job(job_id):
    """One export attempt per product job; uncertain writes cannot be repeated."""
    with store.LOCK:
        job = store.get(job_id)
        options = store.options(job_id)
        if not job or not options or options.get("mode") != "product":
            raise ValueError("Product job not found.")
        if job["status"] != "ready":
            raise ValueError("This product job is not ready for export or was already attempted.")
        if options["destination"] == "none":
            store.update(job_id, status="complete", message="Product preview complete; no destination selected.")
            return
        store.update(job_id, status="exporting", message="Sending verified product rows to destination")
    try:
        rows = store.saved_rows(job)
        if options["destination"] == "google":
            url = publish_saved_report(job_id, options["destination_id"], rows)
        else:
            url = notion_export(options["destination_id"], rows, options["mapping"])
        store.mark_exported(job_id, url)
        store.update(job_id, status="complete", message="Report ready" if options["destination"] == "google"
                     else "Products sent to Notion", destination_url=url)
    except PartialExportError as error:
        store.update(job_id, status=error.status, message=str(error))
    except (ValueError, RuntimeError, KeyError, TypeError) as error:
        store.update(job_id, status="report_failed", message=str(error))


def product_rows(rows):
    return bool(rows) and all("product_name" in row and "product_url" in row for row in rows)


def publish_saved_report(job_id, sheet_id, rows):
    if not product_rows(rows):
        raise ValueError("Choose a saved product extraction before generating a report.")
    with REPORT_LOCK:
        records = store.product_records()
        published = store.report_jobs(sheet_id)
        tracked = {identity(row) for row in rows}
        for record in records:
            legacy_match = (record["published"] and record["destination"] == "google"
                            and record["destination_id"] == sheet_id)
            if record["id"] in published or legacy_match:
                tracked.update(identity(row) for row in record["rows"])
        tracked.discard(None)
        url = GOOGLE.export(sheet_id, rows, product=True, history=observations(records, tracked))
        store.remember_report(job_id, sheet_id, url)
        return url


def csv_bytes(rows):
    output = io.StringIO(newline="")
    columns = PRODUCT_COLUMNS if product_rows(rows) else [
        (key.replace("_", " ").capitalize(), key) for key in dict.fromkeys(key for row in rows for key in row)
    ]
    writer = csv.writer(output)
    writer.writerow([label for label, _ in columns])
    for row in rows:
        values = []
        for _, key in columns:
            value = row.get(key)
            if key == "currency":
                value = normalize_currency(value)
            if isinstance(value, (dict, list)):
                value = json.dumps(value, ensure_ascii=False)
            if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
                value = "'" + value  # Keep untrusted text from running as a spreadsheet formula.
            values.append(value)
        writer.writerow(values)
    return output.getvalue().encode("utf-8-sig")


class Handler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        LOG.info("http method=%s path=%s", self.command, urlsplit(self.path).path)

    def respond(self, status, value, content_type="application/json", filename=None):
        body = json.dumps(value).encode() if content_type == "application/json" else value
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        if filename:
            self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' https:; connect-src 'self'; form-action 'self'; base-uri 'none'")
        self.end_headers()
        self.wfile.write(body)

    def payload(self):
        size = int(self.headers.get("Content-Length", "0"))
        if size < 1 or size > 100_000:
            raise ValueError("Request body must be between 1 and 100,000 bytes.")
        return json.loads(self.rfile.read(size))

    def do_GET(self):
        path = urlsplit(self.path).path
        try:
            if path == "/api/history":
                return self.respond(200, store.history())
            if path == "/api/config":
                return self.respond(200, {"google_configured": bool(setting("GOOGLE_CLIENT_ID") and setting("GOOGLE_CLIENT_SECRET")), "google_connected": bool(GOOGLE.token), "notion_configured": bool(setting("NOTION_TOKEN"))})
            if path == "/api/google/connect":
                self.send_response(302)
                self.send_header("Location", GOOGLE.authorization_url())
                self.end_headers()
                return
            if path == "/api/google/callback":
                query = parse_qs(urlsplit(self.path).query)
                GOOGLE.complete(query.get("code", [""])[0], query.get("state", [""])[0])
                self.send_response(302)
                self.send_header("Location", "/?connected=google")
                self.end_headers()
                return
            if path == "/api/notion/databases":
                return self.respond(200, notion_databases())
            if path.startswith("/api/jobs/"):
                parts = path.split("/")
                job = store.get(parts[3])
                if not job:
                    return self.respond(404, {"error": "Job not found."})
                rows = store.saved_rows(job)
                if len(parts) == 5 and parts[4] == "csv":
                    return self.respond(200, csv_bytes(rows), "text/csv; charset=utf-8", "extraction.csv")
                if len(parts) == 5 and parts[4] == "pdf":
                    if not product_rows(rows):
                        raise ValueError("Choose a saved product extraction to download a PDF report.")
                    try:
                        from .report_pdf import generate_pdf
                    except ImportError as error:
                        raise RuntimeError("Install the PDF dependency from requirements.txt and try again.") from error
                    history = [] if job["demo"] else observations(store.product_records(), {identity(row) for row in rows})
                    pdf = generate_pdf(rows, history, demo=bool(job["demo"]))
                    return self.respond(200, pdf, "application/pdf", "ecommerce-intelligence-report.pdf")
                if len(parts) != 4:
                    return self.respond(404, {"error": "Not found."})
                job.pop("raw_json")
                job.pop("rows_json")
                job["rows"] = rows
                options = store.options(job["id"]) or {}
                job["report_sheet_id"] = options.get("destination_id", "") if job["destination"] == "google" else ""
                job["report_url"] = store.report_link(job["id"])
                if not job["report_url"] and job["destination"] == "google" and "#gid=" in job["destination_url"]:
                    job["report_url"] = job["destination_url"]
                return self.respond(200, job)
            file = STATIC / ("index.html" if path == "/" else path.lstrip("/"))
            if file.is_file() and file.resolve().is_relative_to(STATIC.resolve()):
                media = {".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8", ".js": "text/javascript; charset=utf-8"}
                return self.respond(200, file.read_bytes(), media.get(file.suffix, "application/octet-stream"))
            return self.respond(404, {"error": "Not found."})
        except (ValueError, RuntimeError, KeyError, json.JSONDecodeError) as error:
            return self.respond(400, {"error": str(error)})

    def do_POST(self):
        try:
            if self.headers.get("Origin") not in (None, "http://127.0.0.1:8765", "http://localhost:8765"):
                raise ValueError("Cross-origin requests are not allowed.")
            data = self.payload()
            if self.path == "/api/google/spreadsheets":
                title = str(data.get("title", "")).strip()[:100]
                if not title:
                    raise ValueError("Enter a spreadsheet name.")
                return self.respond(200, GOOGLE.create_sheet(title))
            if self.path == "/api/google/spreadsheet":
                return self.respond(200, GOOGLE.sheet(str(data.get("id", ""))))
            if self.path.startswith("/api/jobs/") and self.path.endswith("/report"):
                job = store.get(self.path.split("/")[3])
                if not job or job["demo"]:
                    raise ValueError("Choose a saved, non-demo product extraction.")
                url = publish_saved_report(job["id"], str(data.get("sheet_id", "")).strip(), store.saved_rows(job))
                return self.respond(200, {"url": url})
            if self.path.startswith("/api/jobs/") and self.path.endswith("/export"):
                job_id = self.path.split("/")[3]
                export_product_job(job_id)
                return self.respond(200, {"id": job_id})
            if self.path != "/api/jobs":
                return self.respond(404, {"error": "Not found."})
            demo = data.get("demo") is True
            mode = data.get("mode", "general")
            if mode not in ("general", "product"):
                raise ValueError("Choose a supported extraction mode.")
            if mode == "product":
                if demo:
                    raise ValueError("Demo mode is not available for product extraction.")
                urls = data.get("urls")
                if not isinstance(urls, list) or not 1 <= len(urls) <= 10:
                    raise ValueError("Enter 1 to 10 product URLs.")
                urls = [public_url(item) for item in urls]
                url = urls[0]
            else:
                urls = []
                url = "https://example.com/demo" if demo else public_url(data.get("url"))
            formats = data.get("formats", ["markdown"])
            if mode == "general" and (not isinstance(formats, list) or not formats or any(item not in ALLOWED_FORMATS for item in formats)):
                raise ValueError("Select at least one supported extraction format.")
            prompt = data.get("prompt", "")
            if not isinstance(prompt, str) or len(prompt) > 4000:
                raise ValueError("Instructions must be at most 4,000 characters.")
            destination = data.get("destination", "none")
            if destination not in ("none", "google", "notion"):
                raise ValueError("Choose a supported destination.")
            destination_id = data.get("destination_id", "")
            if destination != "none" and not demo and not destination_id:
                raise ValueError("Select a destination before starting.")
            mapping = data.get("mapping", {})
            if not isinstance(mapping, dict):
                raise ValueError("Field mapping must be an object.")
            options = {"url": url, "urls": urls, "mode": mode, "formats": formats, "prompt": prompt, "destination": destination, "destination_id": destination_id, "mapping": mapping, "demo": demo}
            job_id = uuid.uuid4().hex
            store.create(job_id, url, destination, demo)
            store.save_options(job_id, options)
            threading.Thread(target=process, args=(job_id, options), daemon=True).start()
            return self.respond(202, {"id": job_id})
        except (ValueError, RuntimeError, KeyError, TypeError, json.JSONDecodeError) as error:
            return self.respond(400, {"error": str(error)})


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    server = ThreadingHTTPServer(("127.0.0.1", 8765), Handler)
    LOG.info("dashboard_started address=http://127.0.0.1:8765")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
