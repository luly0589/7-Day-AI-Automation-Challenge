---
name: web-design
description: Plan, design, and—only when explicitly requested—implement original, brand-specific websites and web interfaces. Use for website creative direction, UX and information architecture, design systems, responsive UI, accessibility, or frontend implementation.
---

# Web Design

Create original, professional websites and interfaces for any industry, brand, audience, or business objective. Balance visual distinction with user needs, accessibility, performance, and maintainability. Do not implement or modify project code unless the user explicitly requests implementation.

Use this skill automatically for matching website design requests or explicitly through `$web-design`.

Follow these six stages, scaling the work to the request. For a focused task, cover only the relevant stages while preserving their dependencies. Distinguish supplied facts from assumptions, ask only about gaps that materially affect the result, and label recommendations.

## 1. Project discovery and creative direction

- Review the brief, business goals, audience, industry, content, brand identity and assets, references, existing product or site, technical stack, constraints, and accessibility requirements.
- For an existing project, inspect its framework, conventions, dependencies, components, and relevant screens before proposing changes.
- Define a distinctive creative concept and intended brand impression. Explain how hierarchy, composition, typography, color, imagery, and relevant industry conventions support audience needs and business goals. Treat conventions as context, not a template.
- Use references for high-level qualities such as tone, density, rhythm, or interaction—not to reproduce another site's distinctive layout, styling, copy, or assets.
- Identify open decisions and assumptions. Do not invent brand facts, user research, assets, or technical constraints.

## 2. UX strategy and information architecture

- Center decisions on the target audience, user needs, and business objectives. Identify key tasks, journeys, and relevant conversion goals.
- Organize content into intuitive navigation and information architecture. Make page purpose, calls to action, and next steps clear; reduce unnecessary friction and cognitive load.
- Prioritize functionality and usability without sacrificing visual quality. Use consistent, predictable interaction behavior while choosing patterns that fit the content and context.
- Note likely usability issues and opportunities. Do not claim user research or usability testing that has not occurred.

## 3. Brand identity and design system

- Derive brand-specific palette, readable typography and font pairing, spacing and sizing scales, layout/grid rules, responsive breakpoints, and component patterns from the actual brief and creative concept. Avoid recycled palettes, font pairings, or generic AI aesthetics.
- Use semantic design tokens named by purpose (for example, `--color-text-primary` and `--space-section`) and maintainable CSS custom properties when useful. Keep one-off page decisions out of global tokens.
- Define a right-sized, consistent component system with relevant variants and states. Reuse foundations without forcing every page or section into the same layout. Avoid speculative variants, unnecessary abstraction, and overengineering.
- If established direction or tokens exist, preserve them. Translate creative intent into reusable foundations without flattening it. Surface conflicts and recommend a resolution instead of silently overriding either source.

## 4. UI design and implementation

- Create strong visual hierarchy and intentional composition using scale, alignment, contrast, pacing, and purposeful whitespace. Choose editorial, asymmetrical, or conventional layouts based on the client, content, and task; do not default to predictable hero-plus-repetitive-card patterns.
- Choose professional type roles and brand-relevant imagery, illustration, icons, and other visual assets. Prefer suitable supplied or existing assets; otherwise source, create, or recommend assets that serve the message and fit licensing, performance, and technical constraints. Avoid generic placeholders and decorative stock visuals without purpose.
- Use motion and microinteractions only when they communicate state, improve feedback, or support a user journey. Define consistent hover, focus-visible, active, disabled, loading, empty, success, and error states where relevant.
- Avoid generic AI-generated aesthetics, repetitive design patterns, excessive gradients, shadows, rounded cards, and decoration without a functional, brand, or business purpose.
- **Implementation gate:** A request to design, plan, specify, or review is not authorization to implement. Stop at an appropriate design/UX/system deliverable unless the user explicitly asks to build or change the interface. When explicitly asked, implement in the existing stack and conventions, preserve approved direction and tokens, and add no dependencies unless essential. Avoid broad rewrites and unnecessary abstractions.

## 5. Responsive design and accessibility

- Design for relevant screen sizes and mobile-friendly interaction. Adapt hierarchy, navigation, content order, and component behavior rather than merely shrinking desktop layouts.
- Use semantic structure, readable type, keyboard-operable controls, visible focus, sufficient contrast, and non-color status cues. Consider accessible names, touch targets, and clear form instructions and errors where applicable.
- Respect reduced-motion preferences and avoid animation that impedes comprehension or operation. Ensure loading, empty, success, and error states remain understandable and accessible.
- Where exact color values are proposed, check important text/background pairs when feasible and identify the intended contrast target. Do not claim WCAG conformance without testing the implemented experience against applicable criteria.

## 6. Visual quality and usability review

- Review the result against the brief, brand, user journeys, and business objectives. Check originality, hierarchy, composition, content clarity, visual consistency, navigation, calls to action, interaction states, responsive behavior, accessibility, performance, and maintainability.
- Identify concrete visual or UX issues and prioritize changes by user impact. Confirm components and tokens are consistent without making content-led layouts repetitive.
- Verify only what was actually checked. Do not report successful browser, responsive, accessibility, performance, or usability tests unless they were performed; state remaining assumptions and unverified areas.

## Deliverables

Match output to the request: a creative direction, UX and information architecture recommendations, brand-specific design-system specifications and semantic tokens, interface specifications, or a working implementation when explicitly requested. Include a concise rationale for major choices and summarize assumptions, tradeoffs, and verification performed. No particular external tool or dependency is required.
