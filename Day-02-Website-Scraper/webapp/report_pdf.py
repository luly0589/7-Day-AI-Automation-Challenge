"""Paginated client reports built from saved product observations."""
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from html import escape
from http.client import HTTPSConnection, HTTPException
from io import BytesIO
from ipaddress import ip_address
from socket import create_connection, getaddrinfo, SOCK_STREAM
import ssl
from unicodedata import normalize
from urllib.parse import urlunsplit

from PIL import Image, ImageOps, UnidentifiedImageError
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.utils import ImageReader
from reportlab.platypus import (Flowable, KeepTogether, LongTable, PageBreak, Paragraph,
                                SimpleDocTemplate, Spacer, Table, TableStyle)

from .report import currency, metrics_for, number, trend_series, web_url

TITLE = "E-commerce Product Analysis"
INK = colors.HexColor("#171717")
MUTED = colors.HexColor("#64615C")
LINE = colors.HexColor("#E3DDD3")
PALE = colors.HexColor("#F7F4EE")
ACCENT = INK
SECONDARY = colors.HexColor("#D8C8AE")
WIDTH = A4[0] - 92
MISSING = "Unavailable"
STYLES = {
    "title": ParagraphStyle("ReportTitle", fontName="Helvetica-Bold", fontSize=30, leading=34, textColor=INK, spaceAfter=16),
    "heading": ParagraphStyle("Section", fontName="Helvetica-Bold", fontSize=14, leading=18, textColor=INK, spaceBefore=18, spaceAfter=10, keepWithNext=True),
    "body": ParagraphStyle("Body", fontName="Helvetica", fontSize=10, leading=15, textColor=INK, spaceAfter=8),
    "small": ParagraphStyle("Small", fontName="Helvetica", fontSize=8, leading=11, textColor=MUTED),
    "table": ParagraphStyle("Table", fontName="Helvetica", fontSize=8.5, leading=12, textColor=INK, alignment=TA_LEFT),
    "kpi_label": ParagraphStyle("KpiLabel", fontName="Helvetica", fontSize=8, leading=11, textColor=MUTED),
    "kpi_value": ParagraphStyle("KpiValue", fontName="Helvetica-Bold", fontSize=19, leading=24, textColor=INK),
}


def paragraph(value, style="body"):
    return Paragraph(escape(normalize("NFKC", str(value))).replace("\n", "<br/>"), STYLES[style])


def formatted(value, pattern=None):
    if value is None or value == "":
        return MISSING
    code = (pattern or {}).get("pattern", "")
    if (pattern or {}).get("type") == "PERCENT":
        return f"{value:.1%}"
    if code.startswith('"'):
        return f"{code.split(chr(34))[1].strip()} {value:,.2f}"
    if code:
        return f"{value:,.2f}"
    return str(value)


def price_label(value, code):
    value = number(value)
    if value is None:
        return MISSING
    return f"{code} {value:,.2f}" if code else f"{value:,.2f} (currency unavailable)"


def product_image(url):
    """Fetch small public HTTPS thumbnails, without credentials or following redirects."""
    parts = web_url(url)
    if not parts or parts.scheme != "https" or len(url) > 2048:
        return None
    try:
        if parts.port not in (None, 443):
            return None
        host = parts.hostname.encode("idna").decode("ascii")
        addresses = {item[4][0] for item in getaddrinfo(host, 443, type=SOCK_STREAM)}
        if not addresses or any(not ip_address(address).is_global for address in addresses):
            return None
        # Pin the validated IP; preserve hostname verification at TLS.
        with create_connection((sorted(addresses, key=lambda address: ":" in address)[0], 443), timeout=4) as sock:
            with ssl.create_default_context().wrap_socket(sock, server_hostname=host) as tls:
                connection = HTTPSConnection(host, timeout=4)
                connection.sock = tls
                connection.request("GET", urlunsplit(("", "", parts.path or "/", parts.query, "")),
                                   headers={"Accept": "image/*", "Connection": "close"})
                with connection.getresponse() as response:
                    if response.status != 200 or not response.getheader("Content-Type", "").lower().startswith("image/"):
                        return None
                    raw = response.read(2_000_001)
        if len(raw) > 2_000_000:
            return None
        with Image.open(BytesIO(raw)) as image:
            if image.width * image.height > 12_000_000:
                return None
            thumbnail = ImageOps.contain(image.convert("RGB"), (240, 240))
            result = BytesIO()
            thumbnail.save(result, "JPEG", quality=85)
            return result.getvalue()
    except (OSError, HTTPException, ValueError, UnidentifiedImageError, Image.DecompressionBombError):
        return None


class Thumbnail(Flowable):
    width = height = 48

    def __init__(self, image):
        super().__init__()
        self.width = self.height = 48
        self.image = image

    def draw(self):
        if self.image:
            self.canv.drawImage(ImageReader(BytesIO(self.image)), 0, 0, width=48, height=48,
                                preserveAspectRatio=True, anchor="c")
        else:
            self.canv.setFillColor(MUTED)
            self.canv.setFont("Helvetica", 8)
            self.canv.drawString(1, 21, "No image")


class BarChart(Flowable):
    def __init__(self, rows, legend):
        super().__init__()
        self.rows, self.legend = rows, legend
        self.width = WIDTH - 12
        self.height = 35 + len(rows) * (33 if len(legend) == 2 else 20)
        self.spaceAfter = 12

    def draw(self):
        canvas = self.canv
        scale = max((abs(value) for _, values in self.rows for value in values if value is not None), default=0) or 1
        canvas.setFont("Helvetica", 8)
        for index, label in enumerate(self.legend):
            canvas.setFillColor((ACCENT, SECONDARY)[index])
            canvas.rect(index * 155, self.height - 11, 8, 8, fill=1, stroke=0)
            canvas.setFillColor(INK)
            canvas.drawString(index * 155 + 13, self.height - 10, label)
        y = self.height - 32
        for label, values in self.rows:
            canvas.setFillColor(INK)
            canvas.drawString(0, y, label)
            for index, value in enumerate(values):
                if value is not None and value >= 0:
                    width = value / scale * (self.width - 140)
                    canvas.setFillColor((ACCENT, SECONDARY)[index])
                    canvas.rect(34, y - 1, width, 7, fill=1, stroke=0)
                    canvas.setFillColor(INK)
                    canvas.drawString(40 + width, y, f"{value:,.2f}".rstrip("0").rstrip("."))
                else:
                    canvas.setFillColor(MUTED)
                    canvas.drawString(35, y, MISSING if value is None else f"{value:,.2f}")
                y -= 13
            y -= 7


class TrendChart(Flowable):
    """Reserve the complete drawing area so Platypus can paginate trends safely."""

    def __init__(self, points):
        super().__init__()
        # Flowable initializes instance dimensions to zero, overriding class attributes.
        self.width = WIDTH - 12
        self.height = 120
        self.spaceAfter = 12
        self.points = points

    def draw(self):
        canvas = self.canv
        low, high = min(value for _, value in self.points), max(value for _, value in self.points)
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(MUTED)
        canvas.drawString(0, 96, f"{high:,.2f}")
        if low != high:
            canvas.drawString(0, 30, f"{low:,.2f}")
        left, right = 75, self.width - 30
        canvas.drawString(left, 9, self.points[0][0][:10])
        canvas.drawRightString(right, 9, self.points[-1][0][:10])
        canvas.setStrokeColor(LINE)
        canvas.setLineWidth(.5)
        canvas.line(left, 27, right, 27)
        coords = [(left + index * (right - left) / (len(self.points) - 1),
                   63 if high == low else 30 + (value - low) / (high - low) * 66)
                  for index, (_, value) in enumerate(self.points)]
        canvas.setStrokeColor(ACCENT)
        canvas.setFillColor(ACCENT)
        canvas.setLineWidth(1.5)
        for begin, end in zip(coords, coords[1:]):
            canvas.line(*begin, *end)
        for x, y in coords:
            canvas.circle(x, y, 2, fill=1, stroke=0)


def comparison(rows, thumbnails):
    headers = ["Image", "Product", "Current / original", "Rating / reviews", "Discount"]
    values = [[paragraph(header, "table") for header in headers]]
    for index, (row, thumbnail) in enumerate(zip(rows, thumbnails), start=1):
        label = f"P{index:02} | {row.get('product_name') or MISSING}"
        details = " / ".join(str(row[key]) for key in ("brand", "asin_or_product_id") if row.get(key))
        product = paragraph(label + (f"\n{details}" if details else ""), "table")
        code = currency(row)
        prices = "\n".join(price_label(row.get(key), code) for key in ("current_price", "original_price"))
        ratings = "\n".join([formatted(number(row.get("rating"))), formatted(number(row.get("review_count")))])
        discount = number(row.get("discount_percentage"))
        values.append([Thumbnail(thumbnail), product, paragraph(prices, "table"), paragraph(ratings, "table"),
                       paragraph(f"{discount:g}%" if discount is not None else MISSING, "table")])
    table = LongTable(values, colWidths=[62, WIDTH - 313, 104, 67, 68], repeatRows=1, hAlign="LEFT", splitInRow=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), SECONDARY),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, PALE]),
        ("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 10),
        ("LINEBELOW", (0, 0), (-1, 0), .6, SECONDARY),
        ("LINEBELOW", (0, 1), (-1, -1), .4, LINE),
    ]))
    return table


def analyses(rows, history):
    result = []
    price_groups = defaultdict(list)
    for index, row in enumerate(rows, start=1):
        code = currency(row)
        prices = [number(row.get(key)) for key in ("current_price", "original_price")]
        if code and any(value is not None for value in prices):
            price_groups[code].append((f"P{index:02}", prices))
    for code, items in sorted(price_groups.items()):
        if len(items) > 1 or all(value is not None for value in items[0][1]):
            result.append(KeepTogether([paragraph(f"Current and original prices | {code}", "heading"),
                                        BarChart(items, ["Current price", "Original price"])]))
    for title, field, legend in (("Product ratings", "rating", "Rating"),
                                 ("Review counts", "review_count", "Reviews"),
                                 ("Discount analysis", "discount_percentage", "Discount (%)")):
        items = [(f"P{index:02}", [value]) for index, row in enumerate(rows, start=1)
                 if (value := number(row.get(field))) is not None]
        if len(items) > 1:
            result.append(KeepTogether([paragraph(title, "heading"), BarChart(items, [legend])]))
    trends = trend_series(history)
    if trends and result and len(rows) > 1:
        result.extend([PageBreak(), paragraph("Price history", "heading")])
    for name, code, points in trends:
        result.append(KeepTogether([paragraph(f"Price history | {name} ({code})", "heading"),
                                    TrendChart(points)]))
    return result


def generate_pdf(rows, history, *, demo=False, image_loader=product_image):
    if not rows:
        raise ValueError("No saved products are available for a PDF report.")
    with ThreadPoolExecutor(max_workers=5) as pool:
        thumbnails = list(pool.map(image_loader, [row.get("main_image_url") for row in rows]))
    output = BytesIO()
    document = SimpleDocTemplate(output, pagesize=A4, leftMargin=46, rightMargin=46,
                                 topMargin=46, bottomMargin=51, title=TITLE)
    date = datetime.now(timezone.utc).strftime("%d %B %Y")
    intro = ("This report covers one product. Metrics describe that listing and do not imply competitor performance."
             if len(rows) == 1 else f"This report compares {len(rows)} saved product listings. Price charts group products by currency.")
    story = [paragraph(f"{'DEMO DATA | ' if demo else ''}GENERATED {date.upper()} (UTC)", "small"),
             Spacer(1, 12), paragraph(TITLE, "title"), paragraph("Executive summary", "heading"),
             paragraph(intro)]
    kpis = [[paragraph(label, "kpi_label"), Spacer(1, 5),
             paragraph(formatted(value, pattern), "kpi_value")]
            for label, value, pattern in metrics_for(rows)]
    metrics = Table([kpis[:3], kpis[3:]], colWidths=[WIDTH / 3] * 3, hAlign="LEFT")
    metrics.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), PALE),
                                 ("BOX", (0, 0), (-1, -1), .5, LINE),
                                 ("INNERGRID", (0, 0), (-1, -1), .5, LINE),
                                 ("VALIGN", (0, 0), (-1, -1), "TOP"),
                                 ("LEFTPADDING", (0, 0), (-1, -1), 12),
                                 ("RIGHTPADDING", (0, 0), (-1, -1), 12),
                                 ("TOPPADDING", (0, 0), (-1, -1), 12),
                                 ("BOTTOMPADDING", (0, 0), (-1, -1), 12)]))
    story.extend([metrics, paragraph("Product profile" if len(rows) == 1 else "Product comparison", "heading"),
                  comparison(rows, thumbnails)])
    chart_sections = analyses(rows, history)
    if chart_sections and len(rows) > 1:
        story.extend([PageBreak(), paragraph("Market comparisons", "heading")])
    story.extend(chart_sections)
    if not trend_series(history):
        story.append(paragraph("Historical trends are not shown: no product has two priced observations in the same currency."))
    story.append(paragraph("Data sources and limitations", "heading"))
    story.append(paragraph("Source: saved product listings. Prices and availability are snapshots and may change. "
                           "Missing fields are excluded from calculations. Price KPIs require one known currency. "
                           "Review counts are not sales estimates. Trend charts show observations in order, not evenly timed measurements."))
    for index, row in enumerate(rows, start=1):
        url = row.get("product_url")
        label = f"P{index:02} | {row.get('extraction_date') or 'Extraction date unavailable'}"
        link = f' - <link href="{escape(url, quote=True)}" color="#171717">Open source listing</link>' if web_url(url) else " - Source link unavailable"
        story.append(Paragraph(escape(label) + link, STYLES["small"]))

    def page_frame(canvas, doc):
        canvas.saveState()
        canvas.setFillColor(PALE)
        canvas.rect(0, 0, A4[0], A4[1], fill=1, stroke=0)
        canvas.setStrokeColor(LINE)
        canvas.line(46, 38, A4[0] - 46, 38)
        canvas.setFillColor(MUTED)
        canvas.setFont("Helvetica", 8)
        canvas.drawString(46, 24, "DEMO DATA | E-commerce intelligence" if demo else "E-commerce intelligence")
        canvas.drawRightString(A4[0] - 46, 24, f"Page {doc.page}")
        canvas.restoreState()

    document.build(story, onFirstPage=page_frame, onLaterPages=page_frame)
    return output.getvalue()
