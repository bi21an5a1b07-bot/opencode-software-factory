---
name: concurrency-load-python
description: "Python concurrency property guidance using Hypothesis and threading.Barrier. Use together with concurrency-load in Python repositories."
---

# Concurrency properties: Python (Hypothesis)

- Hypothesis (MPL-2.0): draw all data before the threads start (never call st.data() in a thread).
- Start the threads with a threading.Barrier. Join each thread with a timeout.
- The result must be the same for each run of one example, else Hypothesis reports Flaky (a failure).
- Threads find a race by chance: give each example enough work to collide.
