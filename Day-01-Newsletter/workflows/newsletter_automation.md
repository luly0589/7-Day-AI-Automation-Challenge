# Newsletter automation

## Objective

Turn a topic into a researched newsletter with an infographic, HTML and plain-text versions, and send the reviewed edition through Gmail.

## Inputs

- **Required:** Topic and, when sending, at least one recipient email address.
- **Optional:** Audience and language. The tool defaults to curious general readers and English.
- Ask for a missing topic or recipient; do not assume a recipient.

## Prerequisites

- Follow the setup in [README.md](../README.md), including installing the dependencies.
- Store `GEMINI_API_KEY`, `CLOUDFLARE_ACCOUNT_ID`, and `CLOUDFLARE_API_TOKEN` in the local `.env` file. Optionally set `GEMINI_MODEL`; the default is `gemini-3.5-flash-lite`. Never put secrets in the workflow, generated files, or chat.
- For Gmail, enable the Gmail API and configure a desktop OAuth client as described in the README. Keep `credentials.json` and `token.json` local.
- Check Gemini model access and free-tier quotas in Google AI Studio without enabling billing. Cloudflare Workers AI requests may incur charges.

## Tool

Use [newsletter.py](../tools/newsletter.py). Its `prepare` command searches with DuckDuckGo via `ddgs`, writes the edition with Gemini, creates an image with Cloudflare Workers AI using `@cf/black-forest-labs/flux-1-schnell`, and produces the email files. Its `send` command sends an existing edition through Gmail.

## Procedure

1. Collect the topic and any audience or language preferences. Apply the tool defaults when preferences are omitted.
2. Prepare an edition from the project root:

   ```powershell
   python tools/newsletter.py prepare "Your topic" --audience "Your readers" --language English
   ```

3. Open the printed `preview.html` path. Review the subject, content, image, sources, and plain-text copy. Check important claims against the linked sources, verify dates and context, and correct unsupported claims before delivery. Generated images can contain inaccuracies.
4. Confirm the intended recipients and obtain approval for the reviewed edition before sending. Then use the edition folder printed by the prepare command:

   ```powershell
   python tools/newsletter.py send ".tmp/edition-YYYYMMDD-HHMMSS" --to reader@example.com
   ```

   Repeat `--to` for multiple recipients. These recipients are visible to one another. On the first send, complete the Google authorization flow.
5. Report whether Gmail accepted the message and include the returned message ID. Acceptance does not guarantee final delivery.

## Outputs

Each preparation creates a directory under `.tmp/` containing the research response, structured edition, infographic, HTML preview, email HTML, and plain-text email. These files are intermediate and may be removed when no longer needed. The final email is delivered through Gmail.

## Handling problems

- **Missing topic, credentials, or recipient:** stop at the affected step and identify what is missing. Never ask the user to paste secret values into chat.
- **Research failure or weak sources:** retain the available response in the edition directory. Do not invent missing facts or citations.
- **Image failure or timeout:** retain the researched edition. Ask the user before retrying a paid API call, as required by [Codex.md](../Codex.md).
- **Authorization failure:** follow the Gmail setup instructions in the README and preserve the prepared edition.
- **Send failure or uncertain response:** do not claim delivery. Check Gmail's Sent folder before retrying to avoid duplicate messages.

## Completion

The edition is complete when the reviewed newsletter has been sent to the intended recipients and Gmail's response has been reported. If the user only requests a preview, stop after review and do not send.
