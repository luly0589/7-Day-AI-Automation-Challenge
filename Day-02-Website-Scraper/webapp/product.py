"""Strict, source-grounded e-commerce product extraction."""
from datetime import datetime, timezone
import re

from scraper import load_api_key, scrape_page

FIELDS = ("product_name", "asin_or_product_id", "brand", "current_price", "original_price", "currency", "discount_percentage", "rating", "review_count", "availability", "seller", "product_description", "main_image_url", "product_url", "extraction_date")
NUMERIC = {"current_price", "original_price", "discount_percentage", "rating", "review_count"}
SCHEMA = {"type": "object", "additionalProperties": False, "properties": {
    "product_name": {"type": ["string", "null"]}, "asin_or_product_id": {"type": ["string", "null"]},
    "brand": {"type": ["string", "null"]}, "current_price": {"type": ["number", "null"]},
    "original_price": {"type": ["number", "null"]}, "currency": {"type": ["string", "null"]},
    "discount_percentage": {"type": ["number", "null"]}, "rating": {"type": ["number", "null"]},
    "review_count": {"type": ["integer", "null"]}, "availability": {"type": ["string", "null"]},
    "seller": {"type": ["string", "null"]}, "product_description": {"type": ["string", "null"]},
    "main_image_url": {"type": ["string", "null"]},
}, "required": list(FIELDS[:-2])}
PROMPT = "Extract factual details for the single product on this page. Return only the schema fields. Use null for information not clearly present on the page. Do not infer prices, ratings, reviews, seller, or availability. Prices must be numbers without currency symbols; discount_percentage is a numeric percent only if explicitly shown."
BLOCK_PATTERN = re.compile(r"captcha|robot check|verify you are human|automated access|access denied|enter the characters you see", re.I)


def product_from_result(result, url):
    data = result.get("data")
    if not isinstance(data, dict):
        raise ValueError("The extraction response contains no page data.")
    metadata = data.get("metadata") or {}
    status = metadata.get("statusCode")
    if isinstance(status, str) and status.isdigit():
        status = int(status)
    if isinstance(status, int) and status >= 400:
        raise ValueError(f"The source page returned HTTP {status}; no product was exported.")
    if result.get("error") or metadata.get("error"):
        raise ValueError("Firecrawl reported an extraction error; no product was exported.")
    visible = " ".join(str(data.get(key) or "")[:4000] for key in ("markdown", "html"))
    if BLOCK_PATTERN.search(visible):
        raise ValueError("The page appears to show an access restriction or CAPTCHA; no product was exported.")
    if not visible.strip():
        raise ValueError("The source page returned no visible content; no product was exported.")
    product = data.get("json")
    if isinstance(product, dict) and isinstance(product.get("product"), dict):
        product = product["product"]
    if not isinstance(product, dict):
        raise ValueError("Firecrawl returned no structured product JSON. Review site access and try another source.")
    name = product.get("product_name")
    if not isinstance(name, str) or not name.strip():
        raise ValueError("No verifiable product name was extracted; nothing was exported.")
    row = {}
    for field in FIELDS[:-2]:
        value = product.get(field)
        if value == "" or value is None:
            value = None
        elif field in NUMERIC:
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ValueError(f"Structured product field {field} was not numeric; nothing was exported.")
        elif not isinstance(value, str):
            raise ValueError(f"Structured product field {field} had an invalid type; nothing was exported.")
        row[field] = value
    row["product_url"] = url
    row["extraction_date"] = datetime.now(timezone.utc).date().isoformat()
    return row


def extract_products(urls):
    rows, raw = [], []
    for url in urls:
        response = scrape_page(url, load_api_key(), formats=["markdown"], prompt=PROMPT, schema=SCHEMA)
        rows.append(product_from_result(response, url))
        raw.append(response)
    return rows, raw
