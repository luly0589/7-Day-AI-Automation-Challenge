---
name: skill-builder
description: Create, improve, or audit Codex skills and their supporting resources.
---

# Skill Builder

Help the user build, improve, or audit a Codex skill. First inspect any existing skill and relevant project instructions. Clarify only important missing requirements; use details already provided. Respect the user's chosen location, scope, and permissions.

## Build or improve

1. Identify the goal, realistic triggers, inputs, outputs, dependencies, and constraints. Check whether an existing skill can be improved instead.
2. Write a focused `SKILL.md` with YAML frontmatter containing `name` and `description`. Describe what the skill does and when to use it.
3. Give actionable instructions and link supporting files when they are useful. Keep detailed conditional guidance in a reference, and load it only when relevant.
4. Check the name, frontmatter, links, and instructions. Test meaningful behavior when appropriate and report what was actually verified.

## Audit

Review discovery, naming, frontmatter, instructions, supporting links, scope, and user authorization. Distinguish confirmed problems from suggestions. Make changes only within the requested scope.

For Codex-specific structure, invocation, and troubleshooting, read [reference.md](reference.md).
