"""Google Sheets OAuth and Notion database adapters."""
import json
import secrets
import time
from urllib.parse import urlencode, quote
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError

from .config import setting
from .currency import normalize_currencies
from .report import PRODUCT_COLUMNS, report_requests

GOOGLE_AUTH = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN = "https://oauth2.googleapis.com/token"
GOOGLE_API = "https://sheets.googleapis.com/v4/spreadsheets"
NOTION_API = "https://api.notion.com/v1"
NOTION_VERSION = "2022-06-28"


class PartialExportError(RuntimeError):
    """Report confirmed writes separately from an uncertain failed write."""

    def __init__(self, completed, total):
        self.status = "partial_export" if completed else "export_uncertain"
        super().__init__(f"Notion export stopped: {completed} of {total} rows confirmed. "
                         "The failed row may also have been saved. Check Notion before retrying; no automatic retry was made.")


def request_json(url, method="GET", token="", body=None, notion=False):
    headers = {"Accept": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    if notion:
        headers["Notion-Version"] = NOTION_VERSION
    if body is not None:
        headers["Content-Type"] = "application/json"
    payload = None if body is None else json.dumps(body).encode("utf-8")
    try:
        with urlopen(Request(url, data=payload, headers=headers, method=method), timeout=20) as response:
            return json.load(response)
    except HTTPError as error:
        raise RuntimeError(f"{('Notion' if notion else 'Google')} API returned HTTP {error.code}. Check access and destination settings.") from error
    except (URLError, TimeoutError) as error:
        raise RuntimeError("Destination service is unavailable. Try again later.") from error


class GoogleConnection:
    """Keep OAuth tokens in this local server process only."""
    def __init__(self):
        self.state = None
        self.token = None
        self.expires = 0
        self.refresh = None

    def authorization_url(self):
        client = setting("GOOGLE_CLIENT_ID")
        if not client:
            raise ValueError("Set GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET in .env first.")
        self.state = secrets.token_urlsafe(32)
        query = {"client_id": client, "redirect_uri": "http://127.0.0.1:8765/api/google/callback", "response_type": "code", "scope": "https://www.googleapis.com/auth/spreadsheets", "access_type": "offline", "prompt": "consent", "state": self.state}
        return GOOGLE_AUTH + "?" + urlencode(query)

    def complete(self, code, state):
        if not self.state or not secrets.compare_digest(state, self.state):
            raise ValueError("Google connection state did not match. Start again.")
        self.state = None
        body = urlencode({"code": code, "client_id": setting("GOOGLE_CLIENT_ID"), "client_secret": setting("GOOGLE_CLIENT_SECRET"), "redirect_uri": "http://127.0.0.1:8765/api/google/callback", "grant_type": "authorization_code"}).encode()
        self._exchange(body)

    def _exchange(self, body):
        try:
            with urlopen(Request(GOOGLE_TOKEN, data=body, method="POST"), timeout=20) as response:
                data = json.load(response)
        except (HTTPError, URLError, TimeoutError) as error:
            raise RuntimeError("Google authorization failed. Check OAuth setup and try again.") from error
        self.token = data["access_token"]
        self.refresh = data.get("refresh_token", self.refresh)
        self.expires = time.time() + data.get("expires_in", 3600) - 60

    def access_token(self):
        if self.token and time.time() < self.expires:
            return self.token
        if not self.refresh:
            raise ValueError("Connect Google Sheets before exporting.")
        body = urlencode({"refresh_token": self.refresh, "client_id": setting("GOOGLE_CLIENT_ID"), "client_secret": setting("GOOGLE_CLIENT_SECRET"), "grant_type": "refresh_token"}).encode()
        self._exchange(body)
        return self.token

    def spreadsheets(self):
        # Sheets API does not list files; use the selected spreadsheet ID or create one.
        return []

    def create_sheet(self, title):
        result = request_json(GOOGLE_API, "POST", self.access_token(), {"properties": {"title": title}})
        return {"id": result["spreadsheetId"], "title": result["properties"]["title"], "url": result["spreadsheetUrl"]}

    def sheet(self, sheet_id):
        result = request_json(f"{GOOGLE_API}/{sheet_id}?fields=spreadsheetId,spreadsheetUrl,properties.title,sheets.properties.title", token=self.access_token())
        return {"id": result["spreadsheetId"], "title": result["properties"]["title"], "url": result["spreadsheetUrl"], "tab": result["sheets"][0]["properties"]["title"]}

    def export(self, sheet_id, rows, product=False, history=None):
        if product:
            return self.publish_report(sheet_id, rows, history or [])
        if not rows:
            raise ValueError("There are no rows to export.")
        sheet = self.sheet(sheet_id)
        columns = list(dict.fromkeys(key for row in rows for key in row))
        values = [[json.dumps(row.get(key), ensure_ascii=False) if isinstance(row.get(key), (dict, list))
                   else "" if row.get(key) is None else str(row.get(key)) for key in columns] for row in rows]
        tab = sheet["tab"].replace("'", "''")
        values.insert(0, columns)
        url = f"{GOOGLE_API}/{sheet_id}/values/" + quote(f"'{tab}'!A1:append", safe="!:'") + "?valueInputOption=RAW&insertDataOption=INSERT_ROWS"
        request_json(url, "POST", self.access_token(), {"values": values})
        return sheet["url"]

    def publish_report(self, sheet_id, rows, history):
        if not rows:
            raise ValueError("There are no products to report.")
        if not sheet_id or any(char not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-" for char in sheet_id):
            raise ValueError("Select a valid spreadsheet before generating the report.")
        endpoint = f"{GOOGLE_API}/{sheet_id}"
        token = self.access_token()
        fields = "spreadsheetUrl,sheets(properties,developerMetadata,charts(chartId,spec(altText)),conditionalFormats)"
        workbook = request_json(endpoint + "?" + urlencode({"fields": fields}), token=token)
        requests, dashboard_id = report_requests(workbook, rows, history)
        request_json(endpoint + ":batchUpdate", "POST", token, {"requests": requests})
        return workbook["spreadsheetUrl"].split("#", 1)[0] + f"#gid={dashboard_id}"


def notion_databases():
    token = setting("NOTION_TOKEN")
    if not token:
        raise ValueError("Set NOTION_TOKEN in .env and share a database with the integration.")
    result = request_json(NOTION_API + "/search", "POST", token, {"filter": {"property": "object", "value": "database"}}, notion=True)
    return [{"id": item["id"], "title": "".join(part["plain_text"] for part in item.get("title", [])), "url": item["url"]} for item in result.get("results", [])]


def notion_export(database_id, rows, mapping):
    if rows and "product_name" in rows[0]:
        rows = normalize_currencies(rows)
    token = setting("NOTION_TOKEN")
    database = request_json(f"{NOTION_API}/databases/{database_id}", token=token, notion=True)
    properties = database["properties"]
    title_name = next((name for name, spec in properties.items() if spec["type"] == "title"), None)
    if not title_name:
        raise ValueError("The Notion database needs a title property.")
    mapping = dict(mapping)
    if rows and "product_name" in rows[0]:
        by_label = {label.casefold(): field for label, field in PRODUCT_COLUMNS}
        by_label.update({"asin": "asin_or_product_id", "product url": "product_url"})
        for name in properties:
            if (field := by_label.get(name.casefold())):
                mapping.setdefault(name, field)
        mapping.setdefault(title_name, "product_name")
    for index, row in enumerate(rows):
        title = row.get(mapping.get(title_name, "")) or f"Extraction {index + 1}"
        props = {title_name: {"title": [{"text": {"content": str(title)[:2000]}}]}}
        for name, field in mapping.items():
            if name == title_name or name not in properties or field not in row:
                continue
            if row[field] is None or row[field] == "":
                continue
            value = str(row[field])[:2000]
            kind = properties[name]["type"]
            if kind == "rich_text":
                props[name] = {"rich_text": [{"text": {"content": value}}]}
            elif kind == "url" and value.startswith(("http://", "https://")):
                props[name] = {"url": value}
            elif kind == "number":
                try:
                    props[name] = {"number": float(value)}
                except ValueError:
                    pass
        try:
            request_json(NOTION_API + "/pages", "POST", token, {"parent": {"database_id": database_id}, "properties": props}, notion=True)
        except (RuntimeError, ValueError, OSError) as error:
            raise PartialExportError(index, len(rows)) from error
    return database["url"]
