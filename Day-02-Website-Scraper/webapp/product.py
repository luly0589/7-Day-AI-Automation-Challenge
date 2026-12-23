"""Strict, source-grounded e-commerce product extraction."""
from datetime import datetime, timezone
import re
from html import unescape
from math import isfinite
from unicodedata import normalize

from .currency import AMBIGUOUS_SYMBOLS, currency_from_markdown, normalize_currency
from .rating import html_rating

from scraper import (TRANSIENT_HTTP, TransientScrapeError, load_api_key,
                     scrape_page, with_scrape_retries)




def normalized_text(value):
    """Normalize HTML entities, Unicode compatibility characters and whitespace."""
    text = normalize("NFKC", unescape(value))
    return " ".join("".join(char for char in text if char.isprintable() or char.isspace()).split())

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
    if not isinstance(result, dict):
        raise ValueError("The extraction response must be an object; nothing was exported.")
    data = result.get("data")
    if not isinstance(data, dict):
        raise ValueError("The extraction response contains no page data.")
    metadata = data.get("metadata") or {}
    if not isinstance(metadata, dict):
        raise ValueError("The source metadata was invalid; nothing was exported.")
    status = metadata.get("statusCode")
    if isinstance(status, str) and status.isdigit():
        status = int(status)
    if isinstance(status, int) and status >= 400:
        error_type = TransientScrapeError if status in TRANSIENT_HTTP else ValueError
        raise error_type(f"The source page returned HTTP {status}; no product was exported.")
    if result.get("error") or metadata.get("error"):
        raise ValueError("Firecrawl reported an extraction error; no product was exported.")
    visible = " ".join(str(data.get(key) or "")[:4000] for key in ("markdown", "html", "rawHtml"))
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
    if not isinstance(name, str) or not normalized_text(name):
        raise ValueError("No verifiable product name was extracted; nothing was exported.")
    row = {}
    for field in FIELDS[:-2]:
        value = product.get(field)
        if value == "" or value is None:
            value = None
        elif field in NUMERIC:
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ValueError(f"Structured product field {field} was not numeric; nothing was exported.")
            if value < 0 or value > 1e308 or not isfinite(value):
                raise ValueError(f"Product field {field} must be finite and non-negative; nothing was exported.")
            if field == "rating" and value > 5 or field == "discount_percentage" and value > 100:
                raise ValueError(f"Product field {field} is out of range; nothing was exported.")
            if field == "review_count":
                if value != int(value):
                    raise ValueError("Product review_count must be a whole number; nothing was exported.")
                value = int(value)
        elif not isinstance(value, str):
            raise ValueError(f"Structured product field {field} had an invalid type; nothing was exported.")
        else:
            value = normalized_text(value) or None
            if field == "currency" and value is not None:
                code = normalize_currency(value)
                if code is None and value not in AMBIGUOUS_SYMBOLS:
                    raise ValueError("Product currency must be a recognized three-letter code; nothing was exported.")
                value = code
        row[field] = value
    if row["rating"] is None:
        row["rating"] = html_rating(data.get("rawHtml") or data.get("html") or "")
    if row["currency"] is None:
        row["currency"] = currency_from_markdown(data.get("markdown"), row["product_name"], row["current_price"])
    row["product_url"] = url
    row["extraction_date"] = datetime.now(timezone.utc).date().isoformat()
    return row


def extract_products(urls):
    rows, raw = [], []
    key = load_api_key()
    for url in urls:
        def extract_one():
            response = scrape_page(url, key, formats=["markdown", "rawHtml"], prompt=PROMPT, schema=SCHEMA)
            return product_from_result(response, url), response

        try:
            row, response = with_scrape_retries(extract_one)
        except (ValueError, RuntimeError) as error:
            raise ValueError(f"Product {len(rows) + 1} of {len(urls)} failed. No products in this batch were exported. {error}") from error
        rows.append(row)
        raw.append(response)
    return rows, raw
