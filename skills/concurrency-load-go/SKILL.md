---
name: concurrency-load-go
description: "Go concurrency property guidance using goroutines, sync.WaitGroup, and go test -race. Use together with concurrency-load in Go repositories."
---

# Concurrency properties: Go (goroutines + race detector)

- Launch concurrent goroutines behind a start channel (close(start)) and wait with sync.WaitGroup
  plus a timeout channel.
- Run with go test -race ./... so the Go race detector flags data races deterministically.
