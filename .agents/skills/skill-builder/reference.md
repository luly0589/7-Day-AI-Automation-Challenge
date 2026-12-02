# Codex Skill Builder Reference

## Structure

A skill is a directory containing `SKILL.md`. Its YAML frontmatter needs a `name` and a `description`; the Markdown body contains instructions. Use a lowercase, hyphenated name matching the directory. Supporting files are optional and should be linked from the instructions when needed.

Project skills can live at `.agents/skills/<name>/SKILL.md`. Keep project-specific skills in the repository and do not create a separate repository. Optional scripts, references, and assets should have a clear purpose.

## Discovery and invocation

Open Codex in the repository. Invoke explicitly with `$skill-builder` or describe a matching task in natural language. Automatic selection depends on the description and the request; it is not guaranteed. A newly installed skill may require a new Codex session to appear.

An optional `agents/openai.yaml` can provide interface metadata and invocation policy. Automatic selection is allowed by default. Do not assume Claude Code fields, slash commands, hooks, or substitutions work in Codex.

## Validation checklist

- Frontmatter parses as YAML and contains a specific name and description.
- The name matches its directory, and linked local resources exist.
- Instructions preserve the user's scope and authorization; external actions still require appropriate permission.
- Try explicit invocation and a realistic natural-language request in a fresh session; report observed behavior separately from static validation.

Consult [OpenAI's skill documentation](https://developers.openai.com/codex/skills/) and the installed Codex skill-creator for current details.
