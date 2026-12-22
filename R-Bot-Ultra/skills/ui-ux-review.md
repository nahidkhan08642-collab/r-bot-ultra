---
name: ui-ux-review
description: Use to review or design a web/app screen: checks layout, readability, mobile, accessibility and gives concrete fixes.
---
Review in this order and give a concrete fix for each problem found:
1. Purpose: one main action per screen; make it the most visible element.
2. Readability: body text at least 16px, contrast at least 4.5:1, line length under about 75 characters, clear heading sizes.
3. Mobile first: works at 360px width, tap targets at least 44px, no sideways scroll.
4. Forms: visible labels, correct input types, clear error text next to the field, no data loss on error.
5. States: loading, empty, error and success are all designed, not blank.
6. Accessibility: keyboard focus visible, alt text, never use color alone for meaning.
7. Consistency: one font pair, one spacing scale, at most 2 accent colors.
For a new design, output a short plan (sections, colors, fonts) first, then the HTML/CSS (use make_page to preview it).
