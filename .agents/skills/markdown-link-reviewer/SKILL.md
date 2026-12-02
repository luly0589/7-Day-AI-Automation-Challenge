---
name: markdown-link-reviewer
description: Review Markdown files or pasted Markdown for broken, malformed, or suspicious links and report actionable findings.
---

# Markdown Link Reviewer

Review Markdown links and explain actionable issues. Accept Markdown file paths, folders, or pasted Markdown content.

## Review process

1. Identify inline links, reference links and definitions, image links, and local file paths in scope.
2. Check Markdown link syntax and resolve relative paths from the containing Markdown file's location.
3. Classify findings as **broken**, **malformed**, **suspicious**, or **valid**. Do not call an external URL broken unless its status was actually checked. If network access is unavailable or a check is inconclusive, mark it **unverified**.
4. Report each issue with its file and line (when available), link text or target, reason, and a suggested correction. Summarize valid or unverified links when helpful.
5. Keep the review read-only by default. Edit source files only when the user explicitly requests edits.

If no file, folder, or content is provided, ask the user what to review. Do not create files as part of a review.
