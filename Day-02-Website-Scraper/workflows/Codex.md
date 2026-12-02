# Project workflow

## Purpose and objectives

Build a reusable tool to extract publicly accessible webpage content using Firecrawl, including text, images, links, metadata, and optional structured data.

## Architecture and folder structure

```text
.
├── scraper.py                 # CLI, validation, and Firecrawl API request
├── README.md                  # Setup and usage
├── FIRECRAWL_CHEAT_SHEET.md  # Firecrawl reference
├── .env.example               # Configuration template without a real key
├── examples/
│   └── company_schema.json    # Example structured extraction schema
├── tests/
│   └── test_scraper.py        # Request and error-handling tests
├── output/                    # Generated locally; ignored by Git
└── workflows/
    └── Codex.md               # This project record
```

`.env` may hold a local key and is excluded from Git. Generated `output/` files are also ignored.

## Tools and dependencies

- Python standard library; no third-party Python packages.
- Firecrawl v2 Scrape REST API: `https://api.firecrawl.dev/v2/scrape`.
- `FIRECRAWL_API_KEY` is optional for documented keyless API access; account and usage limits apply.

## Workflow instructions

1. Configure `FIRECRAWL_API_KEY` in the environment or local `.env` if needed.
2. Run `python scraper.py URL -o output/result.json`.
3. Inspect `firecrawl.data` in the output. Use `--formats`, `--prompt`, or `--schema` to adapt the request; run `--help` for options.
4. Record verified design changes and actual bug fixes in this file. Never include credentials.
5. Run `python -B -m unittest discover -s tests -v` to check request construction and error handling.

## Technical decisions

- Use one Firecrawl Scrape request per invocation; this keeps the first version small and predictable.
- Use the REST API and Python standard library to avoid SDK version and package setup requirements.
- Default to Markdown, links, and image URLs, and retain the entire API response including metadata. Image files are not downloaded.
- Structured extraction is opt-in through Firecrawl's JSON format, with a prompt and/or JSON Schema.
- Output includes the requested URL and UTC retrieval time. Firecrawl decides which content and metadata it can extract.

## Validation

- On December 2, 2026, Python 3.14.7 ran three focused tests successfully and displayed the CLI help.
- A live scrape of `https://www.uppitai.com/` succeeded and returned 6,366 Markdown characters, 10 links, 13 image URLs, and metadata. Results may change as the site changes.
- Schema-guided extraction is supported by the documented request format and covered by a mocked request test; it has not been verified with a live extraction.
- On December 2, 2026, the connected Firecrawl MCP server scraped DailyRemote's United States results page 1. The resulting `output/dailyremote_us_page1.csv` contains 30 listings plus one header line; missing source fields were left blank. This CSV was produced from the MCP response, not by the CLI.
- On December 2, 2026, the existing page 1 data was combined with MCP scrapes of DailyRemote United States results pages 2–7. `output/dailyremote_us_200.csv` has 200 listings and one header, with unique job URLs. A Google Sheet titled `DailyRemote Job Listings` was imported from the CSV; its 200 data rows were compared with the source data, the header was frozen, and a filter was applied. The original Python code was not modified.

## Bug Fix Log

No verified bugs or fixes have been recorded yet.
