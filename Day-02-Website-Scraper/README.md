# Website Scraper with Firecrawl

A beginner-friendly command-line tool that sends a public page URL to Firecrawl and saves the result as JSON. By default it requests Markdown, links, and image URLs; Firecrawl also returns metadata. Image files themselves are not downloaded.

## Setup

1. Install Python 3.9 or newer.
2. Optionally set `FIRECRAWL_API_KEY` in your environment, or copy `.env.example` to `.env` and add your key. An existing environment variable takes precedence. Firecrawl documents keyless access with lower limits; a key may be needed for your use case.
3. No third-party Python packages are required.

If `python` is not on your PATH, substitute the full path to your Python executable in the commands below.

## Run in PowerShell

```powershell
python scraper.py https://www.uppitai.com/ --output output/uppitai.json
```

Omit `--output` to print JSON to the terminal. Request specific formats or focused content:

```powershell
python scraper.py https://example.com --formats markdown html links images --main-content -o output/page.json
```

For structured extraction, provide a prompt, a JSON Schema, or both:

```powershell
python scraper.py https://example.com --prompt "Extract the company name and services" --schema examples/company_schema.json -o output/company.json
```

See `python scraper.py --help` for all options. The JSON output contains the requested URL, retrieval time, and complete Firecrawl response under `firecrawl`; the extracted content is typically in `firecrawl.data`. Outputs depend on the page and Firecrawl's response. A screenshot format returns Firecrawl's screenshot reference, not a downloaded image.

This tool scrapes one page per invocation. It does not crawl a site or discover every page. Check the site's access rules and applicable terms, and review Firecrawl credit usage before larger jobs.

## References

- [Firecrawl cheat sheet](FIRECRAWL_CHEAT_SHEET.md)
- [Firecrawl Scrape documentation](https://docs.firecrawl.dev/features/scrape)
- [Project workflow and decisions](workflows/Codex.md)
