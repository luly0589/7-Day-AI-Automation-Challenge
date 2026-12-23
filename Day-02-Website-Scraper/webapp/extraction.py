"""Adapt the existing scraper response into previewable table rows."""
import json

from scraper import scrape_page, load_api_key, with_scrape_retries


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
    key = load_api_key()
    result = with_scrape_retries(lambda: scrape_page(url, key, formats=formats, prompt=prompt or None))
    return rows_from_result(result), result
