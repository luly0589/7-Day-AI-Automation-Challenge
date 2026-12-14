"""Adapt the existing scraper response into previewable table rows."""
import json
import time
from urllib.error import HTTPError

from scraper import scrape_page, load_api_key


SAMPLE = [{"company": "Northstar Studio", "service": "Brand strategy", "location": "Boston"},
          {"company": "Harbor Works", "service": "Product design", "location": "Seattle"}]


def rows_from_result(result):
    data = result["data"]
    structured = data.get("json")
    if isinstance(structured, list):
        return [item if isinstance(item, dict) else {"value": item} for item in structured]
    if isinstance(structured, dict):
        for value in structured.values():
            if isinstance(value, list) and value and all(isinstance(item, dict) for item in value):
                return value
        return [structured]
    content = {key: data[key] for key in ("markdown", "html", "rawHtml", "links", "images") if data.get(key)}
    if not content:
        raise ValueError("Firecrawl returned no usable content or structured data; nothing was exported.")
    content["url"] = (data.get("metadata") or {}).get("sourceURL", "")
    return [content]


def extract(url, formats, prompt, demo=False):
    if demo:
        return SAMPLE, {"sample": True, "data": {"json": SAMPLE}}
    for attempt in range(3):
        try:
            result = scrape_page(url, load_api_key(), formats=formats, prompt=prompt or None)
            return rows_from_result(result), result
        except RuntimeError as error:
            cause = error.__cause__
            retryable = isinstance(cause, (TimeoutError, OSError)) or isinstance(cause, HTTPError) and cause.code in (429, 502, 503, 504)
            if not retryable or attempt == 2:
                raise
            time.sleep(0.5 * (2 ** attempt))
