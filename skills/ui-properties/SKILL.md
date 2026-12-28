---
name: ui-properties
description: "Write, run or check a Bombadil web UI property for a JavaScript or TypeScript web UI, and check the Chrome session (browser: session) before Bombadil runs in it. The factory builder loads it in step 2 when the task touches the web UI or names a Bombadil spec, the verifier in step 3 when .factory/bombadil.txt exists."
---

# Web UI properties: Bombadil (factory 4.3)

Bombadil (Antithesis, MIT) opens the app in Chrome, does random clicks, typing and navigation,
and checks each exported property in each state. A property is a fact about the page.

## Write a spec

- One spec for each UI area: bombadil/<area>.ts (or <area>.bombadil.ts) next to package.json.
  Never *.spec.ts or *.test.ts (vitest and jest run those). It exports only properties and
  actions, reads the page, and imports no NodeJS module and no app code.
- Names: export const <rule>_<fact> in snake case (Bombadil prints the name in a violation).
- Rule link: "// BR-n property" on the line above the export. factory-rules --properties then
  runs it for BR-n (ID bombadil/cart.ts::br2_count_matches_lines).
- No timers, random values or network calls in a spec.

```ts
import { extract, always } from "@antithesishq/bombadil";
// Default properties (no uncaught exception, no unhandled rejection, no console error, no
// HTTP 4xx or 5xx) and default actions (clicks, typing, navigation).
export * from "@antithesishq/bombadil/browser/defaults";
const banner = extract((s) => { const e = s.document.querySelector("#error"); return e !== null && !e.hasAttribute("hidden"); });
const count = extract((s) => Number(s.document.querySelector("#count")?.textContent ?? "0"));
const lines = extract((s) => s.document.querySelectorAll("#lines li").length);
export const no_error_banner = always(() => !banner.current);
// BR-2 property
export const br2_count_matches_lines = always(() => count.current === lines.current);
```
Other operators: eventually(() => cond).within(5, "seconds"), now(() => a).implies(...).
Then break the fact in your head (for example the banner shows): the property must fail.

## Run it

The user writes .factory/bombadil.txt (agents cannot edit it): url (required), serve, wait, spec,
time (20s), deep-time (2m), args, and for a Chrome session: browser: session, debugger
(http://127.0.0.1:9222), match (the tab URL pattern), profile.
- factory-rules --properties: the tagged properties (one Bombadil run for each spec). A FAIL line
  has the violation and the replay command (--reproduce TRACE). factory-rules --ui: each spec in
  full. factory-gate runs --ui when .factory/bombadil.txt exists.
- Missing Bombadil: factory-rules prints the install command (npm install --save-dev
  @antithesishq/bombadil). Never install it. Never run "bombadil skill setup". Write it in the
  handoff for the user.

## The Chrome session (browser: session)

The user's dev cluster can need their PKI client certificate. Then Bombadil runs in a Chrome that
the user started and authenticated. Bombadil opens its own tab there (test-external
--create-target) and closes it at the end. Before each run:
1. Run factory-rules --ui --preflight. Exit 4 prints "ui: ASK USER" and the Chrome command.
2. Use the chrome-devtools tools: chrome-devtools_list_pages, then chrome-devtools_select_page
   for the tab whose URL matches the "match:" pattern (or the url), then
   chrome-devtools_take_snapshot with the pageId of that tab (the number of its list_pages
   line; take_snapshot needs it).
3. No matching tab, or the snapshot shows a certificate error, a "Privacy error", a sign-in or
   login page, or 401 or 403: STOP. Do not run Bombadil. Write in the handoff:
   "BLOCKED: ASK USER: open <url> in the factory Chrome, choose your certificate, sign in, then
   say 'check again'." Give the Chrome command that --preflight printed.
4. Never choose a certificate, type a credential, click, navigate or run a script in that
   Chrome. The three tools above are the only ones that you have.
5. The check passes: run factory-rules --ui (or --properties). Then tell the user to close the
   factory Chrome: its debugging port gives any local program control of the authenticated
   session.

The verifier: run factory-rules --properties --deep (Bombadil: time 2m) and factory-rules --ui
--deep after the same check. Each FAIL line is a finding (severity high) with its replay command.
An ASK USER result is "Not verified: web UI" in the verdict, never a pass.
