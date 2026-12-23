# Website Scraper with Firecrawl

## Project Preview

### Application dashboard

Product cards, a compact detailed table, and export controls for a saved two-product extraction. The spreadsheet ID is redacted.

![Application dashboard with extracted products and export controls](docs/screenshots/application-dashboard.png)

### Google Sheets dashboard

Branded KPI cards, price comparisons, and historical charts for the two-product report.

![Google Sheets dashboard with price KPIs and native charts](docs/screenshots/google-sheets-dashboard.png)

### PDF report

The saved five-product extraction exported as a branded PDF, with price KPIs, product images, and a side-by-side comparison in GBP.

![PDF report showing five extracted books, price KPIs, and a product comparison](docs/screenshots/pdf-report.png)

## Web dashboard

### E-commerce product preset

Choose **E-commerce product**, enter up to 10 public product URLs (one per line), and start extraction. This preset asks Firecrawl for structured JSON using a fixed product schema. It records product name, product ID/ASIN, brand, prices, currency, discount, rating, review count, availability, seller, description, image URL, source URL, and extraction date. Missing source fields remain blank; the dashboard displays a dash. A product name must be verifiable, and a missing JSON result, HTTP error, CAPTCHA, or access-restriction page fails the job without a destination write.

Review the product cards before exporting. Expand **Detailed product table** for all fields, or choose **Download CSV**. Missing values are labeled unavailable in the dashboard and left blank in the report. Product mode makes one Firecrawl request per URL and does not bypass website access restrictions.

Open a saved product run from **Extraction history**, including runs originally saved as **Preview only**. Connect Google and select a spreadsheet, then choose **Open in Google Sheets** in **EXPORT YOUR REPORT**. The formatted report opens in a new tab after export. If authentication or a spreadsheet selection is needed, use the existing Google controls. Export errors appear beside the button; a fallback link is available if the browser blocks the new tab. PDF and CSV downloads remain below the primary button. A report has three tabs:

- **Dashboard:** Six KPIs and native Sheets charts for available prices, discounts, ratings and reviews. Review counts are not sales. Price KPIs are unavailable when the results contain multiple currencies or priced products without a known currency; price charts are grouped by currency.
- **Product Data:** One product per row, with images where Google can load them, clickable product links, wrapped descriptions, typed numeric values, filters, frozen headers and highlighting for discounts and availability.
- **Price History:** Dated observations from the local product extraction history, grouped by seller site and product ID (or source URL when no ID is present). Changes compare observations in the same currency. Trend charts need at least two saved observations at different times. Legacy general webpage records stay in local history but are not treated as structured products.

Use a spreadsheet whose **Dashboard**, **Product Data**, and **Price History** tab names are unused, or reuse a report already managed by this app. The app replaces its report contents and refreshes its charts in one batch; unrelated tabs are not changed. Keep manual notes on a separate tab. The current run supplies the Dashboard and Product Data; Price History also includes observations for products previously reported to that workbook. Keep the local history database to preserve those observations across runs.

The native report opens on the **Dashboard** tab. An existing tab with raw column names is not converted in place; it may be a legacy export or an imported CSV. CSV is a secondary, data-only download with readable headers, UTF-8 encoding, and no charts. Single-product reports use listing metrics and only show a price comparison if both prices are available. Comparison charts are omitted when fewer than two products have the relevant metric.

**Download PDF Report** generates a paginated client report from the same saved product run, without Google OAuth or a fresh Firecrawl request. The PDF includes sources and coverage notes. Public HTTPS thumbnails are embedded when available; blocked, oversized, unsupported, or slow images may be omitted. No demo data is included in real reports.

The previously saved Amazon request returned Firecrawl success and source-page HTTP 200 with HTML/Markdown, but no `data.json`, because it was run in the general mode without a product schema. The generic fallback produced `markdown` and `url` columns. This evidence does not establish that Amazon blocked that request or that the new product mode will successfully extract every Amazon listing. Amazon access may vary by page, region, and account; if a listing is restricted, use an authorized product-data source available to your business instead of bypassing restrictions. Real Amazon and Google account exports have not been verified by the automated tests.

Product extraction normalizes text and currency codes, rejects non-finite or negative prices, validates ratings from 0 to 5 and discounts from 0 to 100, and requires non-negative whole review counts. Missing values remain missing. Transient extraction failures receive at most three attempts with 0.5- and 1-second delays. Permanent HTTP and validation failures are not retried. A failed product batch exports nothing. Notion failures report confirmed row counts and distinguish partial exports from uncertain writes; destination writes are never automatically retried.

Unambiguous currency symbols are normalized (`£` to `GBP`, `€` to `EUR`) across previews and reports, including saved runs, without rewriting original observations. Ambiguous symbols such as `$` remain unknown. Product requests include raw HTML so a missing structured rating can be recovered from a single explicit rating attribute or semantic rating class. Conflicting ratings or unsupported scales remain unavailable. Older Markdown-only snapshots cannot recover ratings without another extraction.

The local dashboard uses Python's standard-library HTTP server and vanilla HTML/CSS/JavaScript, with ReportLab for PDF generation. The original `scraper.py` CLI below remains available without third-party dependencies.

Install reporting dependencies once, then start the dashboard from this folder in PowerShell:

```powershell
& '.\.venv\Scripts\python.exe' -m pip install -r requirements.txt
& '.\.venv\Scripts\python.exe' -m webapp.server
```

Open **http://127.0.0.1:8765/**. The server binds only to your computer. Stop it with Ctrl+C. If your virtual environment is unavailable, install Python 3.9+ and recreate it with `python -m venv .venv` using an accessible installation.

Enter a public URL, optionally provide extraction instructions, select output formats and a destination, then start. The status updates while processing. Review the result and download CSV. The history is stored locally in `output/dashboard.sqlite3`. Demo mode uses explicitly labeled sample business data and makes no Firecrawl or destination API calls.

### Google Sheets setup

1. In Google Cloud, enable the Google Sheets API and configure an OAuth consent screen. Create a **Desktop app** OAuth client with redirect URI `http://127.0.0.1:8765/api/google/callback` (use a Web application client if the console requires a registered redirect URI).
2. Add `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` to the existing local `.env` file. Do not commit this file.
3. Start the dashboard and select Google Sheets. Click **Connect Google account** and consent to spreadsheet access.
4. Paste an existing spreadsheet ID and click **Select**, or enter a title and click **Create**. The ID is the portion of a spreadsheet URL between `/d/` and `/edit`.
5. Open a saved product run or review a new extraction, then click **Generate Google Sheets Report**. General webpage extractions still append to the first tab and are not business reports. Google OAuth tokens remain in server memory and are lost when the server stops; reconnect next time.

The Sheets API cannot enumerate existing Drive files without an additional Drive scope, so existing spreadsheets are selected by ID. Only spreadsheets the connected account can access will work.

### Notion setup

1. Create a Notion internal integration and put its token in `NOTION_TOKEN` in the local `.env` file.
2. Share the target database with the integration in Notion. Give it a title property and any desired text, URL, or number properties.
3. Select Notion, load authorized databases, choose one, and enter a JSON mapping from Notion property names to extraction field names, e.g. `{"Name":"company","Service":"service"}`.
4. Start an extraction. Each extracted row creates a database page; **Open destination** opens the database.

For structured rows, provide extraction instructions. The Firecrawl JSON result is used when available; otherwise the Markdown content is shown as one row. Destination writes are not automatically retried, to avoid duplicate rows after uncertain responses. A partially completed Notion export may need manual review before another run.

### Safety and validation

Public URL checks block private, loopback, and reserved IPs. Credentials stay on the backend. External requests have timeouts; Firecrawl extraction retries transient failures up to three times. Export requests are not retried. This is a single-user local application, not a hosted multi-user service. Review destination access and Firecrawl usage before real runs.

Run all tests with `& '.\.venv\Scripts\python.exe' -B -m unittest discover -s tests -v`. Tests mock or avoid external APIs.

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
