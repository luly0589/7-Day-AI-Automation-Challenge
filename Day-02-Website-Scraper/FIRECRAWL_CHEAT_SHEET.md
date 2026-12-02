# Firecrawl tool cheat sheet

Checked against the [official Firecrawl MCP tool guide](https://docs.firecrawl.dev/mcp-server/tools) on December 2, 2026. Tool names below refer to the **MCP server**; SDK and REST API method names may differ. Your MCP client shows the current input schema for each available tool.

## Pick a tool quickly

| Your task | Use | What it gives you |
| --- | --- | --- |
| You know one page URL | `firecrawl_scrape` | That page's content, metadata, or requested structured output. |
| You know several exact URLs | Batch Scrape via the [SDK/API](https://docs.firecrawl.dev/features/scrape#batch-scrape) | Content from a fixed list of pages. This is a feature, not a separate tool in the current MCP guide. |
| You need to find pages on one site | `firecrawl_map` | URLs; it does not fetch all page contents. |
| You need content from a site or section | `firecrawl_crawl` | Pages discovered and scraped as a crawl job. |
| You have a topic, not a URL | `firecrawl_search` | Relevant web, news, or image results, depending on the request. |
| You need data from a document or file | `firecrawl_parse` | Parsed PDF, Office, spreadsheet, or HTML content. |
| You need clicks or form interaction | `firecrawl_interact` | A live browser session for dynamic pages. |
| You need a multi-source answer and do not know the pages | `firecrawl_agent` | An asynchronous research job. |
| You need recurring change checks | `firecrawl_monitor_*` | Monitors, diffs, and notifications. |

## Core tools

| Tool | When to use it | Key distinction or follow-up |
| --- | --- | --- |
| [`firecrawl_scrape`](https://docs.firecrawl.dev/features/scrape) | Read one known URL. Use Markdown for readable content, JSON format for structured fields, or `formats: ["file"]` when you need the original document file. | One URL per call. Use `firecrawl_map` to discover unknown URLs first. |
| [`firecrawl_search`](https://docs.firecrawl.dev/features/search) | Find relevant pages from a query, such as `Uppit AI courses` or `site:uppitai.com contact`. | Search finds sources; scrape a selected result if you need its full content. Authenticated hosted search may also surface Alexandria data tools. |
| [`firecrawl_map`](https://docs.firecrawl.dev/features/map) | Inventory URLs on a known site and choose which pages matter. | Returns links, not full page content. |
| [`firecrawl_crawl`](https://docs.firecrawl.dev/features/crawl) | Traverse and extract many linked pages in a site or section. Set limits and path filters to control scope. | Starts a job and normally polls until it finishes. |
| `firecrawl_check_crawl_status` | Resume or inspect a crawl that timed out or was started elsewhere. | Pass the crawl ID returned by the crawl job. |
| [`firecrawl_parse`](https://docs.firecrawl.dev/features/parse) | Read a PDF, document, spreadsheet, or HTML file. For a public document URL, scraping its URL may be simpler. | Hosted MCP cannot directly access a local file; follow its upload handoff. |
| [`firecrawl_interact`](https://docs.firecrawl.dev/features/interact) | Navigate a live page, click, fill fields, or extract content that requires interaction. | Start with a URL or reuse a Scrape `scrapeId`. |
| `firecrawl_interact_stop` | Finish an Interact workflow. | Releases the browser session; pass its `scrapeId`. |
| [`firecrawl_agent`](https://docs.firecrawl.dev/features/agent) | Ask Firecrawl to research across multiple sources when the exact pages are unknown. | Returns an asynchronous job ID. |
| `firecrawl_agent_status` | Retrieve the result or progress of an Agent job. | Poll with the Agent job ID until complete or failed. |
| [`firecrawl_monitor_*`](https://docs.firecrawl.dev/features/monitoring) | Create, list, update, run, or inspect recurring page or site monitors. | Use for ongoing changes, not a one-time scrape. Delete only a monitor you intend to remove. |

## Specialized MCP tools

These are useful when the task needs a particular data source rather than ordinary page scraping. Availability depends on your connection, plan, and team policy.

| Tool | When to use it |
| --- | --- |
| [`alexandria_library_search`](https://docs.firecrawl.dev/features/alexandria) | Discover provider capabilities and read their contracts before using paid structured data. |
| `alexandria_library_read` | Run a selected Alexandria provider capability to obtain typed records. Check its listed price first. |
| `firecrawl_save_skill` | Create or update a team skill in the Alexandria library. |
| `people_company_search` | Find people or companies by filters such as role, employer, industry, or location. |
| `people_company_enrich` | Enrich known people or companies from names, domains, or profile URLs; request contact fields only when needed. |
| `jobs_search` | Search job postings, a company's open roles, or check known posting URLs. |
| `firecrawl_research_search_papers` | Find scientific papers by topic. |
| `firecrawl_research_inspect_paper` | Inspect a paper before deciding what to read in depth. |
| `firecrawl_research_read_paper` | Read passages inside a selected paper. |
| `firecrawl_research_related_papers` | Follow related papers or citations. |
| `firecrawl_research_lookup_protein` | Look up a protein's location or function with cited evidence. |
| `firecrawl_developer_search` | Answer programming questions from primary developer sources such as issues, merged PRs, READMEs, and docs. |
| `firecrawl_gov_search` | Find statutes, regulations, court opinions, and other government publications. |
| `firecrawl_credit_usage` | Check remaining credits and usage by period, endpoint, or API key. |
| `firecrawl_search_feedback` | Rate search result quality. |
| `firecrawl_feedback` | Report endpoint-level quality feedback. |

## Example: scrape uppitai.com

1. Call `firecrawl_map` on `https://www.uppitai.com/` to discover site URLs.
2. Call `firecrawl_scrape` for the homepage and `/contact` if those are the only pages you need.
3. Use `firecrawl_crawl` if you want content from the whole site; set a page limit and inspect the returned URLs.
4. Use `firecrawl_search` only if you need pages beyond the known site, or cannot find a page by mapping.
5. Save the fields you need with their source URLs and retrieval date. Review the site's terms and robots rules before reuse or publication.

## Availability and naming notes

- Keyless hosted MCP offers `firecrawl_search`, `firecrawl_scrape`, and `firecrawl_parse`. Sign-in or an API key can expose the full tool surface, subject to plan and policy.
- The former **Extract MCP tool is deprecated**. For known pages, use Scrape and pull fields from its content; for unknown sources, use Agent.
- `firecrawl_scrape` with `formats: ["file"]` returns an original PDF or Office file on the hosted server. Use the default Markdown output when you only need to read it.
- `firecrawl_map` discovers URLs, `firecrawl_crawl` fetches a linked collection, and Batch Scrape fetches a list of URLs you already have.

Source: [Firecrawl MCP tools](https://docs.firecrawl.dev/mcp-server/tools). Feature details: [Scrape](https://docs.firecrawl.dev/features/scrape), [Search](https://docs.firecrawl.dev/features/search), [Map](https://docs.firecrawl.dev/features/map), [Crawl](https://docs.firecrawl.dev/features/crawl), [Agent](https://docs.firecrawl.dev/features/agent).
