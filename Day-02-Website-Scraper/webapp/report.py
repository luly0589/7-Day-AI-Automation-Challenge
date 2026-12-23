"""Build an atomic update for the three tabs owned by E-commerce Intelligence."""
from collections import defaultdict
from math import isfinite
from statistics import mean
from textwrap import wrap
from urllib.parse import urlsplit, urlunsplit
from .currency import normalize_currency

TABS = ("Dashboard", "Product Data", "Price History")
OWNER = "ecommerce_intelligence_v1"
BLACK = {"red": 23 / 255, "green": 23 / 255, "blue": 23 / 255}
SAND = {"red": 216 / 255, "green": 200 / 255, "blue": 174 / 255}
WARM_WHITE = {"red": 247 / 255, "green": 244 / 255, "blue": 238 / 255}
PRODUCT_COLUMNS = (
    ("Product image", "main_image_url"), ("Product name", "product_name"),
    ("Brand", "brand"), ("ASIN / Product ID", "asin_or_product_id"),
    ("Current price", "current_price"), ("Original price", "original_price"),
    ("Currency", "currency"), ("Discount", "discount_percentage"),
    ("Rating", "rating"), ("Review count", "review_count"),
    ("Availability", "availability"), ("Seller", "seller"),
    ("Product link", "product_url"), ("Extraction date", "extraction_date"),
    ("Product description", "product_description"),
)


def web_url(value):
    if not isinstance(value, str) or any(ord(char) < 32 for char in value):
        return None
    try:
        parts = urlsplit(value)
        if parts.scheme in ("http", "https") and parts.hostname and not parts.username and not parts.password:
            return parts
    except ValueError:
        pass
    return None


def identity(row):
    parts = web_url(row.get("product_url"))
    if not parts:
        return None
    product_id = row.get("asin_or_product_id")
    if isinstance(product_id, str) and product_id.strip():
        return f"{parts.hostname}:{product_id.strip().upper()}"
    # Keep variant query parameters when there is no reliable product ID.
    return urlunsplit((parts.scheme, parts.netloc, parts.path, parts.query, ""))


def number(value):
    if type(value) in (int, float) and isfinite(value):
        return value
    return None


def currency(row):
    return normalize_currency(row.get("currency"))


def observations(records, allowed):
    """Keep each observation, but calculate changes only for known currencies and prices."""
    seen = set()
    previous = {}
    output = []
    for record in sorted(records, key=lambda item: (item["created"], item["id"])):
        for row in record["rows"]:
            product_id, code = identity(row), currency(row)
            price = number(row.get("current_price"))
            key = (product_id, code)
            event = (record["id"], key)
            if product_id not in allowed or event in seen:
                continue
            seen.add(event)
            old_price = previous.get(key)
            change = None
            if code and price is not None:
                if old_price is not None:
                    change = round(price - old_price, 8)
                previous[key] = price
            output.append([record["created"], product_id, row.get("product_name"), code, price, change])
    return output


def cell(value, *, pattern=None, link=None, image=None):
    if image:
        escaped = image.replace('"', '""')
        return {"userEnteredValue": {"formulaValue": f'=IFERROR(IMAGE("{escaped}"),"Image unavailable")'}}
    if value is None or value == "":
        return {}
    key = "numberValue" if number(value) is not None else "stringValue"
    result = {"userEnteredValue": {key: value if key == "numberValue" else str(value)}}
    if link:
        result["userEnteredFormat"] = {"textFormat": {"link": {"uri": link}}}
    if pattern and key == "numberValue":
        result["userEnteredFormat"] = {"numberFormat": pattern}
    return result


def money(code):
    return {"type": "NUMBER", "pattern": f'"{code} " #,##0.00' if code else "#,##0.00"}


def product_cells(row):
    output = []
    for _, field in PRODUCT_COLUMNS:
        value = row.get(field)
        if field == "currency":
            value = currency(row)
        if field == "main_image_url":
            output.append(cell(None, image=value if web_url(value) and value.startswith("https://") else None))
        elif field == "product_url":
            output.append(cell("View product", link=value) if web_url(value) else {})
        elif field == "discount_percentage":
            discount = number(value)
            output.append(cell(discount / 100 if discount is not None else None,
                               pattern={"type": "PERCENT", "pattern": "0.0%"}))
        elif field in ("current_price", "original_price"):
            output.append(cell(number(value), pattern=money(currency(row))))
        else:
            output.append(cell(value))
    return output


def grid(sheet, row, end, first=0, last=1):
    return {"sheetId": sheet, "startRowIndex": row, "endRowIndex": end,
            "startColumnIndex": first, "endColumnIndex": last}


def chart(sheet, title, start, count, series, placement, kind="COLUMN"):
    def source(column):
        return {"sourceRange": {"sources": [grid(sheet, start, start + count, column, column + 1)]}}

    return {"addChart": {"chart": {
        "spec": {"title": title, "altText": OWNER + ": " + title,
            "fontName": "Arial", "backgroundColor": WARM_WHITE,
            "titleTextFormat": {"fontFamily": "Arial", "fontSize": 12,
                                "bold": True, "foregroundColor": BLACK},
            "basicChart": {
            "chartType": kind, "legendPosition": "BOTTOM_LEGEND", "headerCount": 1,
            "domains": [{"domain": source(0)}],
            "series": [{"series": source(column), "targetAxis": "LEFT_AXIS",
                        "color": BLACK if index % 2 == 0 else SAND}
                       for index, column in enumerate(series)],
        }},
        "position": {"overlayPosition": {
            "anchorCell": {"sheetId": sheet, "rowIndex": 10 + placement // 2 * 17,
                           "columnIndex": placement % 2 * 3},
            "widthPixels": 465, "heightPixels": 310,
        }},
    }}}


def metrics_for(rows):
    ratings = [value for row in rows if (value := number(row.get("rating"))) is not None]
    discounts = [value for row in rows if (value := number(row.get("discount_percentage"))) is not None]
    prices = [number(row.get("current_price")) for row in rows]
    price_scope = {currency(row) for row, price in zip(rows, prices) if price is not None}
    comparable = [price for price in prices if price is not None] if len(price_scope) == 1 and None not in price_scope else []
    code = next(iter(price_scope)) if comparable else None
    return [
        ("Products analyzed", len(rows), None),
        ("Average price", mean(comparable) if comparable else None, money(code)),
        ("Lowest price", min(comparable) if comparable else None, money(code)),
        ("Highest price", max(comparable) if comparable else None, money(code)),
        ("Average rating", round(mean(ratings), 2) if ratings else None, None),
        ("Average discount", mean(discounts) / 100 if discounts else None, {"type": "PERCENT", "pattern": "0.0%"}),
    ]


def trend_series(history):
    trends = defaultdict(dict)
    names = {}
    for timestamp, product_id, name, code, price, _ in history:
        if code and number(price) is not None:
            trends[(product_id, code)][timestamp] = price
            names[(product_id, code)] = name or product_id
    return [(names[key], key[1], sorted(points.items()))
            for key, points in sorted(trends.items()) if len(points) >= 2]


def dashboard(rows, history, sheet):
    cards = metrics_for(rows)
    dates = sorted({str(row["extraction_date"]) for row in rows if row.get("extraction_date")})
    date_label = ", ".join(dates) if len(dates) < 3 else f"{dates[0]} to {dates[-1]}"
    values = [[cell("E-commerce Competitive Intelligence Report")],
              [cell(f"Extraction date (UTC): {date_label or 'Unavailable'}")],
              [cell(label) for label, _, _ in cards],
              [cell(value if value is not None else "Unavailable", pattern=pattern) for _, value, pattern in cards],
              [cell("Price KPIs require one known currency. Review counts are not sales."
                    if len(rows) > 1 else "Single-product report. Review counts are not sales.")]]
    datasets = []
    groups = defaultdict(list)
    for row in rows:
        if currency(row):
            groups[currency(row)].append(row)
    for code, group in sorted(groups.items()):
        prices = [[row.get("product_name"), number(row.get("current_price")), number(row.get("original_price"))] for row in group]
        available = [row for row in prices if any(value is not None for value in row[1:])]
        if len(available) > 1 or any(all(value is not None for value in row[1:]) for row in available):
            datasets.append((f"Current vs original price ({code})", ["Product", "Current price", "Original price"],
                             available, "COLUMN"))
    for title, field in (("Discount comparison (%)", "discount_percentage"),
                         ("Product ratings comparison", "rating"), ("Review count comparison", "review_count")):
        available = [[row.get("product_name"), value] for row in rows
                     if (value := number(row.get(field))) is not None]
        if len(available) > 1:
            datasets.append((title, ["Product", title.split(" comparison")[0]], available, "COLUMN"))
    for name, code, points in trend_series(history):
        datasets.append((f"Price trend: {name} ({code})", ["Observed at (UTC)", "Price"], points, "LINE"))
    populated = [dataset for dataset in datasets if dataset[2]]
    values.extend([[] for _ in range(13 + ((len(populated) + 1) // 2) * 17)])
    charts = []
    for title, headers, dataset, kind in populated:
        index = len(charts)
        charts.append(chart(sheet, title, len(values), len(dataset) + 1, range(1, len(headers)), index, kind))
        values.append([cell(header) for header in headers])
        values.extend([cell(value) for value in row] for row in dataset)
        values.append([])
    return values, charts


def report_requests(workbook, rows, history):
    """Refuse collisions with unrelated tabs; refresh managed charts and cells only."""
    sheets = {sheet["properties"]["title"].casefold(): sheet for sheet in workbook.get("sheets", [])}
    reserved = {sheet["properties"]["sheetId"] for sheet in sheets.values()}
    requests = []
    ids = {}
    for title in TABS:
        if title.casefold() in sheets:
            sheet = sheets[title.casefold()]
            if not any(item.get("metadataKey") == OWNER for item in sheet.get("developerMetadata", [])):
                raise ValueError(f'The spreadsheet already has an unrelated "{title}" tab. Select another spreadsheet.')
            ids[title] = sheet["properties"]["sheetId"]
        else:
            sheet_id = next(candidate for candidate in range(51001, 52000) if candidate not in reserved)
            ids[title] = sheet_id
            reserved.add(sheet_id)
            requests.extend([
                {"addSheet": {"properties": {"sheetId": sheet_id, "title": title}}},
                {"createDeveloperMetadata": {"developerMetadata": {
                    "metadataKey": OWNER, "visibility": "DOCUMENT", "location": {"sheetId": sheet_id},
                }}},
            ])

    metrics, charts = dashboard(rows, history, ids["Dashboard"])
    history_values = [[cell(value, pattern=money(row[3]) if index in (4, 5) else None)
                       for index, value in enumerate(row)] for row in history]
    datasets = {
        "Dashboard": metrics,
        "Product Data": [[cell(label) for label, _ in PRODUCT_COLUMNS], *map(product_cells, rows)],
        "Price History": [[cell(label) for label in ("Observed at (UTC)", "Product ID", "Product name",
                                                    "Currency", "Current price", "Price change")], *history_values],
    }
    widths = {"Dashboard": [160] * 12, "Product Data": [110, 275, 145, 150, 125, 125, 95, 100, 90, 115, 145, 165, 125, 125, 420],
              "Price History": [230, 280, 250, 105, 140, 140]}
    for title, values in datasets.items():
        sheet_id = ids[title]
        old = sheets.get(title.casefold(), {})
        for embedded in old.get("charts", []):
            if embedded.get("spec", {}).get("altText", "").startswith(OWNER + ": "):
                requests.append({"deleteEmbeddedObject": {"objectId": embedded["chartId"]}})
        for rule_index in reversed(range(len(old.get("conditionalFormats", [])))):
            requests.append({"deleteConditionalFormatRule": {"sheetId": sheet_id, "index": rule_index}})
        columns = len(widths[title])
        row_count = max(100, len(values), old.get("properties", {}).get("gridProperties", {}).get("rowCount", 0))
        column_count = max(columns, old.get("properties", {}).get("gridProperties", {}).get("columnCount", 0))
        requests.append({"updateSheetProperties": {"properties": {"sheetId": sheet_id,
            "tabColorStyle": {"rgbColor": BLACK if title == "Dashboard" else SAND},
            "gridProperties": {
            "rowCount": row_count, "columnCount": column_count, "frozenRowCount": int(title != "Dashboard"),
            "hideGridlines": True,
        }}, "fields": "tabColorStyle,gridProperties(rowCount,columnCount,frozenRowCount,hideGridlines)"}})
        requests.append({"updateCells": {"range": grid(sheet_id, 0, row_count, 0, columns),
                                         "rows": [{"values": value} for value in values],
                                         "fields": "userEnteredValue,userEnteredFormat"}})
        requests.append({"repeatCell": {"range": grid(sheet_id, 0, len(values), 0, columns),
            "cell": {"userEnteredFormat": {
                "backgroundColor": WARM_WHITE, "verticalAlignment": "MIDDLE",
                "textFormat": {"fontFamily": "Arial", "fontSize": 10, "foregroundColor": BLACK},
            }},
            "fields": "userEnteredFormat(backgroundColor,verticalAlignment,textFormat.fontFamily,textFormat.fontSize,textFormat.foregroundColor)"}})
        for column, width in enumerate(widths[title]):
            requests.append(dimension(sheet_id, "COLUMNS", column, column + 1, width))
        for index in ((0, 2, 3) if title == "Dashboard" else (0,)):
            size = 16 if title == "Dashboard" and index in (0, 3) else 10
            background = (SAND if index == 3 else WARM_WHITE) if title == "Dashboard" else BLACK
            foreground = BLACK if title == "Dashboard" else WARM_WHITE
            requests.append({"repeatCell": {"range": grid(sheet_id, index, index + 1, 0, 6 if title == "Dashboard" else columns),
                "cell": {"userEnteredFormat": {"backgroundColor": background,
                         "horizontalAlignment": "CENTER" if index != 0 or title != "Dashboard" else "LEFT",
                         "textFormat": {"bold": True, "fontSize": size,
                                        "foregroundColor": foreground}}},
                "fields": "userEnteredFormat(backgroundColor,horizontalAlignment,textFormat.bold,textFormat.fontSize,textFormat.foregroundColor)"}})
        if title == "Dashboard":
            banner = grid(sheet_id, 0, 2, 0, 6)
            requests.append({"unmergeCells": {"range": banner}})
            requests.append({"mergeCells": {"range": banner, "mergeType": "MERGE_ROWS"}})
            note = grid(sheet_id, 4, 5, 0, 6)
            requests.extend([{"unmergeCells": {"range": note}},
                             {"mergeCells": {"range": note, "mergeType": "MERGE_ROWS"}}])
            requests.append({"updateBorders": {"range": grid(sheet_id, 2, 4, 0, 6),
                "innerVertical": {"style": "SOLID_MEDIUM", "color": WARM_WHITE}}})
            for index, height in ((0, 42), (1, 28), (2, 30), (3, 48), (4, 30)):
                requests.append(dimension(sheet_id, "ROWS", index, index + 1, height))
        else:
            requests.append(dimension(sheet_id, "ROWS", 0, 1, 36))
            requests.append({"setBasicFilter": {"filter": {"range": grid(sheet_id, 0, len(values), 0, columns)}}})
            if len(values) > 1:
                numeric_start, numeric_end = (4, 10) if title == "Product Data" else (4, 6)
                requests.append({"repeatCell": {"range": grid(sheet_id, 1, len(values), numeric_start, numeric_end),
                    "cell": {"userEnteredFormat": {"horizontalAlignment": "RIGHT"}},
                    "fields": "userEnteredFormat.horizontalAlignment"}})
                if title == "Price History":
                    requests.append(dimension(sheet_id, "ROWS", 1, len(values), 30))
                if title == "Product Data":
                    for index, row in enumerate(rows, start=1):
                        description = str(row.get("product_description") or "")
                        lines = sum(max(1, len(wrap(part, width=53))) for part in description.splitlines())
                        requests.append(dimension(sheet_id, "ROWS", index, index + 1, min(600, max(88, lines * 17 + 20))))
                    requests.append({"repeatCell": {
                        "range": grid(sheet_id, 1, len(values), 1, columns),
                        "cell": {"userEnteredFormat": {"wrapStrategy": "WRAP", "verticalAlignment": "TOP"}},
                        "fields": "userEnteredFormat(wrapStrategy,verticalAlignment)",
                    }})
                highlight = 7 if title == "Product Data" else 5
                requests.append(condition(sheet_id, len(values), highlight, highlight + 1, "NUMBER_GREATER", "0",
                                          SAND, 0))
                if title == "Product Data":
                    for index, formula, color in (
                        (1, '=REGEXMATCH(LOWER($K2),"out of stock|unavailable|sold out")', SAND),
                        (2, '=REGEXMATCH(LOWER($K2),"^(in stock|available)( |$)")', WARM_WHITE),
                    ):
                        requests.append(condition(sheet_id, len(values), 10, 11, "CUSTOM_FORMULA", formula, color, index))
                requests.append(condition(sheet_id, len(values), 0, columns, "CUSTOM_FORMULA", "=ISEVEN(ROW())",
                                          WARM_WHITE, 3 if title == "Product Data" else 1))
    return requests + charts, ids["Dashboard"]


def condition(sheet, count, start, end, kind, operand, color, index):
    return {"addConditionalFormatRule": {"index": index, "rule": {
        "ranges": [grid(sheet, 1, count, start, end)],
        "booleanRule": {"condition": {"type": kind, "values": [{"userEnteredValue": operand}]},
                        "format": {"backgroundColor": color}},
    }}}


def dimension(sheet, axis, start, end, pixels):
    return {"updateDimensionProperties": {
        "range": {"sheetId": sheet, "dimension": axis, "startIndex": start, "endIndex": end},
        "properties": {"pixelSize": pixels}, "fields": "pixelSize",
    }}
