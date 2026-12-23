"""Scrape a public webpage using the Firecrawl v2 API."""

# 1. Standard-library imports
import argparse
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen


# 2. Configuration and input validation
API_URL = "https://api.firecrawl.dev/v2/scrape"
DEFAULT_FORMATS = ["markdown", "links", "images"]
AVAILABLE_FORMATS = ["markdown", "html", "rawHtml", "links", "images", "screenshot", "branding", "product"]
PROJECT_DIR = Path(__file__).resolve().parent
TRANSIENT_HTTP = {408, 429, 500, 502, 503, 504}


class TransientScrapeError(RuntimeError):
    """A source-page failure that may succeed on a bounded retry."""


def retryable(error):
    """Classify HTTP before OSError: HTTPError inherits from URLError/OSError."""
    cause = error.__cause__
    if isinstance(cause, HTTPError):
        return cause.code in TRANSIENT_HTTP
    return isinstance(error, TransientScrapeError) or isinstance(cause, (TimeoutError, OSError))


def with_scrape_retries(operation):
    """Attempt an extraction at most three times; never retry destination writes."""
    for attempt in range(3):
        try:
            return operation()
        except RuntimeError as error:
            if not retryable(error) or attempt == 2:
                raise
            time.sleep(0.5 * 2 ** attempt)


def load_api_key():
    """Read the key from the environment or the project's .env file."""
    key = os.environ.get("FIRECRAWL_API_KEY", "").strip()
    if key:
        return key
    env_file = PROJECT_DIR / ".env"
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8-sig").splitlines():
            name, separator, value = line.partition("=")
            if separator and name.strip() == "FIRECRAWL_API_KEY":
                return value.strip().strip('"\'')
    return ""


def validate_url(url):
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname or parts.username or parts.password:
        raise ValueError("Provide a valid http or https URL without credentials.")
    return url


def load_schema(path):
    if path is None:
        return None
    with open(path, encoding="utf-8") as schema_file:
        schema = json.load(schema_file)
    if not isinstance(schema, dict):
        raise ValueError("The JSON schema must be an object.")
    return schema


# 3. Firecrawl request
def scrape_page(url, api_key, formats=None, prompt=None, schema=None, only_main_content=False):
    """Return the complete Firecrawl response for a single page."""
    validate_url(url)
    requested_formats: list[str | dict[str, object]] = list(
        DEFAULT_FORMATS if formats is None else formats
    )
    if prompt or schema is not None:
        structured = {"type": "json"}
        if prompt:
            structured["prompt"] = prompt
        if schema is not None:
            structured["schema"] = schema
        requested_formats.append(structured)
    payload = {"url": url, "formats": requested_formats, "onlyMainContent": only_main_content}
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = "Bearer " + api_key
    request = Request(API_URL, data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST")
    try:
        with urlopen(request, timeout=180) as response:
            result = json.load(response)
    except HTTPError as error:
        # Avoid printing remote error bodies, which may contain sensitive input.
        raise RuntimeError(f"Firecrawl returned HTTP {error.code}. Check your request, API key, and account limits.") from error
    except (URLError, TimeoutError, OSError) as error:
        raise RuntimeError("Could not reach Firecrawl. Check your network connection and try again.") from error
    except (json.JSONDecodeError, UnicodeDecodeError) as error:
        raise RuntimeError("Firecrawl returned an invalid JSON response.") from error
    if not isinstance(result, dict) or result.get("success") is not True or not isinstance(result.get("data"), dict):
        raise RuntimeError("Firecrawl did not return a successful scrape result.")
    return result


# 4. Command-line interface and output
def main(argv=None):
    parser = argparse.ArgumentParser(description="Extract public webpage content with Firecrawl.")
    parser.add_argument("url", help="The http or https page URL to scrape")
    parser.add_argument("--formats", nargs="+", choices=AVAILABLE_FORMATS, default=None,
                        help="Output formats (default: markdown links images)")
    parser.add_argument("--prompt", help="Instructions for optional structured JSON extraction")
    parser.add_argument("--schema", type=Path, help="Path to a JSON Schema for structured extraction")
    parser.add_argument("--main-content", action="store_true", help="Ask Firecrawl to focus on main content")
    parser.add_argument("--output", "-o", type=Path, help="Save JSON to this file instead of stdout")
    args = parser.parse_args(argv)
    try:
        schema = load_schema(args.schema)
        result = scrape_page(args.url, load_api_key(), args.formats, args.prompt, schema, args.main_content)
        output = {"requested_url": args.url, "retrieved_at_utc": datetime.now(timezone.utc).isoformat(),
                  "firecrawl": result}
        serialized = json.dumps(output, ensure_ascii=False, indent=2) + "\n"
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(serialized, encoding="utf-8")
            print(f"Saved scrape result to {args.output}")
        else:
            print(serialized, end="")
        return 0
    except (ValueError, OSError, RuntimeError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
