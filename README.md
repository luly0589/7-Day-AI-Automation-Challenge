# Newsletter automation

Create a researched newsletter from a topic, generate an illustration with Cloudflare Workers AI, preview an HTML email, and send the reviewed edition with Gmail.

## Setup

1. Install Python 3.10.7 or later and run `python -m pip install -r requirements.txt` in this folder.
2. Set `GEMINI_API_KEY`, `CLOUDFLARE_ACCOUNT_ID`, and `CLOUDFLARE_API_TOKEN` in the existing `.env` file. Optionally set `GEMINI_MODEL`; its default is `gemini-3.5-flash-lite`. The Cloudflare token needs permission to use Workers AI.
3. In Google Cloud, enable the Gmail API, configure OAuth consent, create a **desktop app** OAuth client and save the downloaded file as `credentials.json` in this folder. Add your account as an OAuth test user if required. See [Google's quickstart](https://developers.google.com/workspace/gmail/api/quickstart/python).
4. The first send opens Google's authorization flow and saves a local `token.json` with Gmail's send scope.

Keep credentials private. The `.gitignore` excludes the local secret and token files.

Search uses the free `ddgs` library with the DuckDuckGo backend. If that fails or returns no usable results, it falls back to the free English Wikipedia search API. Wikipedia coverage may be limited for breaking news or specialized topics; review the retrieved sources. Gemini 3.5 Flash-Lite text generation is listed on Google's free API tier, subject to project access and quota; free-tier content may be used to improve Google's products. Check your tier and [current pricing](https://ai.google.dev/gemini-api/docs/pricing) before use. The script cannot verify your account's billing tier; paid accounts or model overrides may incur charges. Cloudflare usage may also incur charges.

## Prepare and send

```powershell
python tools/newsletter.py prepare "Your topic" --audience "Your readers" --language English
```

Open the printed `preview.html` path, inspect the generated image, check the claims and sources, and review the plain-text copy. Each run produces a separate folder under `.tmp/`, including `search_results.json` and the Gemini response in `research.json`. Citation numbers are checked against retrieved URLs, but search snippets and citations do not prove that a source supports a claim. Open and verify the sources before sending.

After review, send that specific edition (replace the path and address):

```powershell
python tools/newsletter.py send ".tmp/edition-YYYYMMDD-HHMMSS" --to reader@example.com
```

Repeat `--to` to address multiple recipients; recipients will be visible to each other. The email includes a plain-text alternative and an inline image. A successful response means Gmail accepted the message; it does not guarantee final delivery. If a send fails or times out, check Gmail's Sent folder before retrying to avoid duplicates.

Preparation calls services that may incur charges. Images are generated with `@cf/black-forest-labs/flux-1-schnell`. If image generation fails or times out, the researched edition remains in its folder. API output can contain errors: verify claims and infographic accuracy before sending. This project does not manage subscriptions, unsubscribe requests, or a mailing list.
