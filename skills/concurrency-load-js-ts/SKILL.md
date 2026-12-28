---
name: concurrency-load-js-ts
description: "JavaScript and TypeScript concurrency property guidance using fast-check fc.scheduler(). Use together with concurrency-load in JS/TS repositories."
---

# Concurrency properties: JavaScript and TypeScript (fast-check)

- fast-check (MIT) fc.scheduler().
- Wrap each async step in s.schedule(...) or s.scheduleFunction(...); then await s.waitIdle().
- A failure prints the order of the steps, and a seed replays it.
- Do not use waitOne or count (deprecated in 4.2.0).
