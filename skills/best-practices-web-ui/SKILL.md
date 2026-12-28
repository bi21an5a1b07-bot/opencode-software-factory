---
name: best-practices-web-ui
description: "Web user interface best practices, accessibility patterns, and anti-patterns. Use when you write, verify, or review web UI code."
---

# Best practices: Web user interface

## Idiomatic best practices
- Write semantic HTML that states meaning, not only appearance.
- Use landmarks (`header`, `nav`, `main`, `footer`) and headings in rank order to show structure.
- Use lists for lists, tables with header cells for tabular data, and `figure` with `img` for figures.
- Give every form control a `label`. Group related controls with `fieldset` and `legend`.
- Use native `button` for actions and `a` with `href` for navigation.
- Meet WCAG 2.2 at level AA for new work.
- Make every interactive element usable with the keyboard alone.
- Keep the focus indicator visible, and do not let other content hide the focused element.
- Make pointer targets large enough to meet the minimum target size.
- Do not convey structure, state, or errors by color, size, or position alone.
- Provide captions or text alternatives for media and images.

## Appropriate structural patterns
- Build the page as HTML first, then add script as an enhancement.
- Load scripts as modules with `<script type="module">`.
- Compose the interface from components that each own their markup, and keep one source of truth for shared state.
- Prefer native elements to custom widgets. Add ARIA attributes only when no native element gives the semantics.
- For composite widgets (tabs, menus, radio groups, grids), use one tab stop and move inside with the arrow keys.
- Keep `aria-selected` separate from focus.

## Pattern anti-patterns to avoid
- No `div` or `span` with click handlers where a `button` or `a` works.
- No ARIA role that overrides native semantics without a need, such as `<h2 role="tab">`.
- No `aria-hidden="true"` or `role="presentation"` on a focusable element.
- No `tabindex` values above 0 to reorder the tab sequence.
- No selection that follows focus when each change loads new data.
- No structure shown only by styling, without headings, lists, labels, or table markup.
